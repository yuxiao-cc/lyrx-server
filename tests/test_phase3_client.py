"""
Phase 3 unit tests for L2 Pure Library Facade (LyrxClient), Two-Tier Cache,
Concurrent Search/Selection, and Singleflight Deduplication.
"""

import asyncio

import httpx
import pytest

from lyrx import LyrxClient, LyrxSettings, TieredLocalCache
from lyrx.cache import make_track_cache_key
from lyrx.core.models import LyricLine, LyricsData, MatchInfo
from tests.fixtures.samples import SAMPLE_YRC_TEXT


def test_tiered_local_cache_persists_across_restarts(tmp_path):
    db_file = str(tmp_path / "cache.db")
    key = make_track_cache_key("演员", "薛之谦", 261000, ["Netease"])
    match = MatchInfo(
        title="演员",
        artists=["薛之谦"],
        album="绅士",
        duration=261000,
        source="Netease",
        source_id="32507038",
        match_score=1.0,
    )
    lyrics = LyricsData(main=[LyricLine(start_time=1000, duration=2000, plain_text="简单点")])

    cache1 = TieredLocalCache(max_size=100, ttl=3600, db_path=db_file)
    cache1.set(key, (match, lyrics, False))
    assert cache1.size() == 1
    cache1.close()

    # Simulate process restart: new L1 (empty) reads from L2 SQLite and promotes to L1
    cache2 = TieredLocalCache(max_size=100, ttl=3600, db_path=db_file)
    assert cache2.l1.size() == 0
    hit = cache2.get(key)
    assert hit is not None
    assert hit[0].source_id == "32507038"
    assert hit[1] is not None and hit[1].main[0].plain_text == "简单点"
    assert cache2.l1.size() == 1
    cache2.close()


def test_cache_key_distinguishes_prefer_sources():
    k1 = make_track_cache_key("晴天", "周杰伦", 269000, ["QQMusic"])
    k2 = make_track_cache_key("晴天", "周杰伦", 269000, ["Kugou"])
    assert k1 != k2


@pytest.mark.asyncio
async def test_client_concurrent_selection_and_singleflight(tmp_path):
    call_counts = {"netease_search": 0, "netease_lyric": 0}

    async def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "musicu.fcg" in url:
            return httpx.Response(200, json={"code": 0, "req_1": {"code": 2001}})
        if "cloudsearch" in url:
            call_counts["netease_search"] += 1
            await asyncio.sleep(0.05)
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "result": {
                        "songs": [
                            {
                                "id": 32507038,
                                "name": "演员",
                                "ar": [{"name": "薛之谦"}],
                                "al": {"name": "绅士"},
                                "dt": 261000,
                            }
                        ]
                    },
                },
            )
        if "song/lyric/v1" in url:
            call_counts["netease_lyric"] += 1
            return httpx.Response(200, json={"code": 200, "yrc": {"lyric": SAMPLE_YRC_TEXT}})
        return httpx.Response(404)

    settings = LyrxSettings(
        cache_db_path=str(tmp_path / "sf.db"),
        default_source_priority=("QQMusic", "Netease"),
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        async with LyrxClient(settings, http_client=http_client) as client:
            r1, r2, r3 = await asyncio.gather(
                client.get_lyrics("演员", "薛之谦", duration_ms=261000),
                client.get_lyrics("演员", "薛之谦", duration_ms=261000),
                client.get_lyrics("演员", "薛之谦", duration_ms=261000),
            )
            assert r1.ok and r1.message == "matched"
            assert r2.ok and r3.ok
            assert r1.match is not None and r1.match.source == "Netease"
            assert call_counts["netease_search"] == 1
            assert call_counts["netease_lyric"] == 1

            r4 = await client.get_lyrics("演员", "薛之谦", duration_ms=261000)
            assert r4.ok and r4.message == "cached"
            assert call_counts["netease_search"] == 1
            assert call_counts["netease_lyric"] == 1


@pytest.mark.asyncio
async def test_client_get_lyrics_by_id_direct(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if "song/lyric/v1" in str(request.url):
            return httpx.Response(200, json={"code": 200, "yrc": {"lyric": SAMPLE_YRC_TEXT}})
        return httpx.Response(404)

    settings = LyrxSettings(cache_db_path=str(tmp_path / "id.db"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        async with LyrxClient(settings, http_client=http_client) as client:
            res = await client.get_lyrics_by_id("Netease", "32507038", title="演员", artist="薛之谦")
            assert res.ok and res.message == "matched"
            assert res.lyrics is not None and len(res.lyrics.main) == 2

            res2 = await client.get_lyrics_by_id("Netease", "32507038", title="演员", artist="薛之谦")
            assert res2.ok and res2.message == "cached"
