"""
Phase 2 unit tests for L1 Providers (lyrx.providers).
Uses httpx.MockTransport to test protocol payloads, unified source_id,
fetch_lyrics_by_id, and explicit ProviderUpstreamError without touching the network.
"""

import json
import httpx
import pytest

from lyrx.exceptions import ProviderUpstreamError
from lyrx.providers import (
    KugouProvider,
    LrclibProvider,
    NeteaseProvider,
    QQMusicProvider,
)
from tests.fixtures.samples import (
    SAMPLE_QRC_MAIN,
    SAMPLE_YRC_TEXT,
    make_krc_encrypted_b64,
    make_krc_text,
    make_qrc_xml,
    make_qrc_zlib_hex,
)


@pytest.mark.asyncio
async def test_qq_provider_sends_comm_block_and_raises_on_code_2001():
    captured_payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_payloads.append(body)
        return httpx.Response(200, json={"code": 0, "req_1": {"code": 2001, "data": {}}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = QQMusicProvider(client)
        with pytest.raises(ProviderUpstreamError) as exc_info:
            await provider.search_keyword("周杰伦 晴天")

    assert exc_info.value.source == "QQMusic"
    assert exc_info.value.upstream_code == 2001
    assert "comm" in captured_payloads[0]
    assert captured_payloads[0]["comm"]["ct"] == 23
    assert captured_payloads[0]["req_1"]["param"]["grp"] == 1


@pytest.mark.asyncio
async def test_qq_provider_fetch_lyrics_by_id_handles_789c_qrc():
    xml_hex = make_qrc_zlib_hex(make_qrc_xml(SAMPLE_QRC_MAIN))

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=f"<lyric><content><![CDATA[{xml_hex}]]></content></lyric>",
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = QQMusicProvider(client)
        lyrics, is_inst = await provider.fetch_lyrics_by_id("97773")

    assert is_inst is False
    assert lyrics is not None
    assert len(lyrics.main) == 2
    assert lyrics.main[0].plain_text == "故事的小黄花"


@pytest.mark.asyncio
async def test_kugou_provider_unifies_hash_into_source_id_and_fetches_by_id():
    enc_krc = make_krc_encrypted_b64(make_krc_text())

    def handler(request: httpx.Request) -> httpx.Response:
        if "search/song" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "status": 1,
                    "data": {
                        "info": [
                            {
                                "songname": "Lemon",
                                "singername": "米津玄師",
                                "album_name": "Lemon",
                                "duration": 255,
                                "hash": "ABCDEF123456",
                            }
                        ]
                    },
                },
            )
        if "lyrics.kugou.com/search" in str(request.url):
            assert request.url.params.get("hash") == "ABCDEF123456"
            return httpx.Response(
                200,
                json={"status": 200, "candidates": [{"id": "777", "accesskey": "KEY1"}]},
            )
        if "lyrics.kugou.com/download" in str(request.url):
            return httpx.Response(200, json={"status": 200, "content": enc_krc})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = KugouProvider(client)
        results = await provider.search_keyword("米津玄師 Lemon")
        assert len(results) == 1
        assert results[0].source_id == "ABCDEF123456"
        assert results[0].custom_data["hash"] == "ABCDEF123456"

        lyrics, is_inst = await provider.fetch_lyrics_by_id("ABCDEF123456", title="Lemon", duration_ms=255000)
        assert is_inst is False
        assert lyrics is not None
        assert len(lyrics.main) == 2
        assert lyrics.translation[0].start_time == 1000


@pytest.mark.asyncio
async def test_netease_provider_raises_on_api_error_and_parses_yrc():
    def err_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 406, "message": "rate limited"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(err_handler)) as client:
        provider = NeteaseProvider(client)
        with pytest.raises(ProviderUpstreamError) as exc_info:
            await provider.search_keyword("演员")
    assert exc_info.value.upstream_code == 406

    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 200, "yrc": {"lyric": SAMPLE_YRC_TEXT}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as client:
        provider = NeteaseProvider(client)
        lyrics, is_inst = await provider.fetch_lyrics_by_id("32507038")
    assert is_inst is False
    assert lyrics is not None
    assert len(lyrics.main) == 2


@pytest.mark.asyncio
async def test_lrclib_provider_handles_404_gracefully_and_500_as_error():
    def handler(request: httpx.Request) -> httpx.Response:
        if "/get/404" in str(request.url):
            return httpx.Response(404)
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = LrclibProvider(client)
        lyrics, is_inst = await provider.fetch_lyrics_by_id("404")
        assert lyrics is None and is_inst is False

        with pytest.raises(ProviderUpstreamError) as exc_info:
            await provider.fetch_lyrics_by_id("500")
        assert exc_info.value.status_code == 503


@pytest.mark.asyncio
async def test_kugou_search_queries_title_first_and_falls_back_when_artist_missing():
    from lyrx.core.models import TrackMetadata

    seen_keywords = []

    def handler(request: httpx.Request) -> httpx.Response:
        kw = request.url.params.get("keyword", "")
        seen_keywords.append(kw)
        if kw == "Shape of You":
            return httpx.Response(
                200,
                json={
                    "status": 1,
                    "data": {
                        "info": [
                            {
                                "songname": "Shape of You",
                                "singername": "Ed Sheeran",
                                "album_name": "÷",
                                "duration": 233,
                                "hash": "B6A303",
                            }
                        ]
                    },
                },
            )
        return httpx.Response(200, json={"status": 1, "data": {"info": []}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = KugouProvider(client)
        results = await provider.search(
            TrackMetadata(title="Shape of You", artist="Ed Sheeran", duration=233712)
        )

    assert seen_keywords == ["Shape of You"]
    assert len(results) == 1
    assert results[0].source_id == "B6A303"
