"""
Offline tests for post-baseline optimizations:
1. QQMusic plaintext <contentts> translation decoding alongside hex QRC <content>/<contentroma>
2. Request switches: mode ('word' | 'line'), include_translation, include_romaji
3. Track-completeness selection (pseudo-word-by-word line-only candidate does not preempt true word-by-word)
4. Latency telemetry (latency_ms & provider_latencies_ms) on /api/v1/lyrics and /api/v1/search
5. Matcher version-tag symmetric penalties (3D环绕版, JP Version, Live vs Studio) and multi-artist aliases
"""

import httpx
import pytest
from fastapi.testclient import TestClient

from lyrx import LyrxClient, LyrxSettings
from lyrx.core.matcher import calculate_score, extract_version_tags
from lyrx.core.models import SearchResult, TrackMetadata
from lyrx.providers.qq import QQMusicProvider
from lyrx_server import create_app
from tests.fixtures.samples import (
    SAMPLE_QRC_MAIN,
    SAMPLE_QRC_ROMAJI,
    make_krc_encrypted_b64,
    make_krc_text,
    make_qrc_xml,
    make_qrc_zlib_hex,
)


# ---------------------------------------------------------------------------
# 1. QQMusic Plaintext <contentts> Translation Fix
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_qq_provider_decodes_plaintext_contentts_translation():
    main_hex = make_qrc_zlib_hex(make_qrc_xml(SAMPLE_QRC_MAIN))
    roma_hex = make_qrc_zlib_hex(make_qrc_xml(SAMPLE_QRC_ROMAJI))
    plaintext_trans = (
        "[ti:晴天]\n"
        "[ar:周杰伦]\n"
        "[00:28.50]The little yellow flower of the story\n"
        "[00:32.10]Ever since the year it was born\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        xml_resp = (
            "<lyric>"
            f"<content><![CDATA[{main_hex}]]></content>"
            f"<contentts><![CDATA[{plaintext_trans}]]></contentts>"
            f"<contentroma><![CDATA[{roma_hex}]]></contentroma>"
            "</lyric>"
        )
        return httpx.Response(200, text=xml_resp)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        qq = QQMusicProvider(client)
        lyrics, is_inst = await qq.fetch_lyrics_by_id("97773")

    assert is_inst is False
    assert lyrics is not None
    assert len(lyrics.main) == 2
    assert len(lyrics.translation) == 2
    assert lyrics.translation[0].plain_text == "The little yellow flower of the story"
    assert lyrics.translation[0].start_time == 28500
    assert len(lyrics.romaji) == 2


# ---------------------------------------------------------------------------
# 2. Matcher Version-Tag Symmetric Penalties & Multi-Artist Normalization
# ---------------------------------------------------------------------------

def test_matcher_penalizes_3d_surround_and_jp_version_misfires():
    # 1) 光輝歲月 vs 光辉岁月 (3D环绕版)
    guanghui = TrackMetadata(title="光輝歲月", artist="Beyond", duration=299000)
    studio = SearchResult(title="光辉岁月", artists=["Beyond"], duration=295000)
    fx_3d = SearchResult(title="光辉岁月 (3D环绕版)", artists=["Beyond"], duration=299000)

    s_studio = calculate_score(guanghui, studio)
    s_3d = calculate_score(guanghui, fx_3d)
    assert s_studio >= 0.85
    assert s_3d < 0.60
    assert s_studio > s_3d

    # 2) Love Scenario vs LOVE SCENARIO (JP Version)
    love = TrackMetadata(title="Love Scenario", artist="iKON", duration=209000)
    kr_orig = SearchResult(title="LOVE SCENARIO", artists=["iKON"], duration=209500)
    jp_ver = SearchResult(title="LOVE SCENARIO (JP Version)", artists=["iKON"], duration=209000)

    assert calculate_score(love, kr_orig) >= 0.95
    assert calculate_score(love, jp_ver) < 0.60

    # 3) 稻香 (Live) vs studio 稻香
    live_req = TrackMetadata(title="稻香 (Live)", artist="周杰伦", duration=223000)
    live_cand = SearchResult(title="稻香 (Live)", artists=["周杰伦"], duration=223000)
    studio_cand = SearchResult(title="稻香", artists=["周杰伦"], duration=223000)

    assert "live" in extract_version_tags("稻香 (Live)")
    assert calculate_score(live_req, live_cand) == 1.0
    assert calculate_score(live_req, studio_cand) < 0.60

    # 4) Harmless edition tags like (Explicit) or (偶像) are NOT penalized
    stay_req = TrackMetadata(title="Stay", artist="The Kid LAROI, Justin Bieber", duration=141806)
    stay_explicit = SearchResult(
        title="STAY (Explicit)",
        artists=["The Kid LAROI & Justin Bieber"],
        duration=141800,
    )
    assert calculate_score(stay_req, stay_explicit) >= 0.95


def test_matcher_handles_bilingual_artist_aliases_and_combined_prefix():
    stay_req = TrackMetadata(title="Stay", artist="The Kid LAROI, Justin Bieber", duration=141806)
    lrclib_cand = SearchResult(
        title="The Kid Laroi & Justin Bieber - Stay",
        artists=["The Kid Laroi & Justin Bieber"],
        duration=142000,
    )
    assert calculate_score(stay_req, lrclib_cand) >= 0.95

    jay_req = TrackMetadata(title="晴天", artist="Jay Chou", duration=269000)
    jay_cand = SearchResult(title="晴天", artists=["周杰伦 (Jay Chou)"], duration=269000)
    assert calculate_score(jay_req, jay_cand) >= 0.95


def test_qrc_xml_unescaped_double_quotes_do_not_truncate_lyrics():
    from lyrx.core.codecs.qrc import extract_qrc_xml_content, parse_qrc

    raw_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<QrcInfos><LyricInfo LyricCount="1">'
        '<Lyric_1 LyricType="1" LyricContent="'
        '[0,1000]봄(0,500)날(500,500)\n'
        '[1000,1500]词(1000,300)：(1300,200)"hitman" bang(1500,1000)\n'
        '[3000,2000]보(3000,500)고(3500,500) 싶(4000,500)다(4500,500)\n'
        '"/>'
        "</LyricInfo></QrcInfos>"
    )
    extracted = extract_qrc_xml_content(raw_xml)
    parsed = parse_qrc(extracted)
    assert len(parsed.main) == 3
    assert parsed.main[2].plain_text == "보고 싶다"


def test_matcher_named_twin_ver_compound_gem_artist_and_latin_diacritics():
    # 1) Cupid (Twin Ver.) matches 'Cupid - Twin Ver.' and rejects plain Korean 'Cupid'
    twin_req = TrackMetadata(
        title="Cupid (Twin Ver.)",
        artist="FIFTY FIFTY",
        album="The Beginning: Cupid",
        duration=174253,
    )
    qq_twin = SearchResult(
        title="Cupid - Twin Ver.",
        artists=["FIFTY FIFTY"],
        album="The Beginning",
        duration=174000,
    )
    kr_plain = SearchResult(
        title="Cupid",
        artists=["FIFTY FIFTY"],
        album="The Beginning: Cupid",
        duration=174253,
    )
    assert "ver:twin" in extract_version_tags("Cupid (Twin Ver.)")
    assert "ver:twin" in extract_version_tags("Cupid - Twin Ver.")
    assert calculate_score(twin_req, qq_twin) >= 0.88
    assert calculate_score(twin_req, kr_plain) < 0.60

    # 2) Compound bilingual stage name: '邓紫棋' matches 'G.E.M.邓紫棋'
    gem_req = TrackMetadata(title="泡沫 (Live)", artist="邓紫棋", duration=297000)
    gem_cand = SearchResult(title="泡沫 (Live)", artists=["G.E.M.邓紫棋"], duration=273000)
    assert calculate_score(gem_req, gem_cand) >= 0.65

    # 3) Latin diacritic folding: 'Senorita' == 'Señorita' without breaking Japanese Kana dakuten ('が' != 'か')
    sen_req = TrackMetadata(title="Senorita", artist="Shawn Mendes, Camila Cabello", duration=190960)
    sen_cand = SearchResult(title="Señorita", artists=["Shawn Mendes", "Camila Cabello"], duration=191000)
    assert calculate_score(sen_req, sen_cand) == 1.0

    kana_req = TrackMetadata(title="かがみ", artist="Test", duration=100000)
    kana_diff = SearchResult(title="かかみ", artists=["Test"], duration=100000)
    assert calculate_score(kana_req, kana_diff) < 1.0


def test_matcher_single_source_wild_cover_guard_and_all_bracket_title():
    # 1) Unmarked cover with unrelated artist ('方珍妮') must fall below 0.60 even if title+duration match
    req_3d = TrackMetadata(title="3D", artist="Jung Kook, Jack Harlow", duration=201812)
    wild_cover = SearchResult(
        title="3D 【Jung Kook&Jack Harlow】",
        artists=["方珍妮", "肉米脆皮酥"],
        duration=201800,
    )
    assert calculate_score(req_3d, wild_cover) < 0.60

    # Japanese Shinjitai '久石譲' vs Simplified '久石让' is NOT penalized as unrelated
    req_hisaishi = TrackMetadata(title="Summer", artist="久石譲", duration=386000)
    cn_hisaishi = SearchResult(title="Summer", artists=["久石让"], duration=386000)
    assert calculate_score(req_hisaishi, cn_hisaishi) >= 0.80

    # 2) All-bracket song title '(sic)' retains 'sic' core when compared against '(sic) (Explicit)'
    req_sic = TrackMetadata(title="(sic)", artist="Slipknot", duration=200000)
    explicit_sic = SearchResult(title="(sic) (Explicit)", artists=["Slipknot"], duration=200000)
    assert calculate_score(req_sic, explicit_sic) >= 0.94


def test_keyword_search_splits_artist_and_title_to_reach_100_percent():
    from lyrx.core.matcher import score_keyword_result

    jay = SearchResult(title="晴天", artists=["周杰伦"], duration=269000)
    other = SearchResult(title="晴天", artists=["其他歌手"], duration=269000)
    ed = SearchResult(title="Shape of You", artists=["Ed Sheeran"], duration=233000)

    assert score_keyword_result("周杰伦 晴天", jay) == 1.0
    assert score_keyword_result("晴天 周杰伦", jay) == 1.0
    assert score_keyword_result("周杰伦晴天", jay) == 1.0
    assert score_keyword_result("周杰伦 晴天", other) < 0.50
    assert score_keyword_result("Ed Sheeran Shape of You", ed) == 1.0
    assert score_keyword_result("晴天", jay) == 1.0


# ---------------------------------------------------------------------------
# 3. Track-Completeness Upgrade, View Projection Switches & Latency Fields
# ---------------------------------------------------------------------------

def test_word_mode_not_preempted_by_line_only_netease_and_switches_work(tmp_path):
    enc_krc = make_krc_encrypted_b64(make_krc_text())

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        # Netease is #1 in priority and returns score=1.00, BEFORE Kugou (#2),
        # but Netease only returns line-by-line LRC (no YRC)!
        if "cloudsearch" in url:
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "result": {
                        "songs": [
                            {
                                "id": 555,
                                "name": "Lemon",
                                "ar": [{"name": "米津玄師"}],
                                "al": {"name": "Lemon"},
                                "dt": 255000,
                                "tns": ["柠檬"],
                            }
                        ]
                    },
                },
            )
        if "song/lyric/v1" in url:
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "lrc": {"lyric": "[00:01.00]夢ならばさ\n[00:04.00]どれほど\n"},
                    "tlyric": {"lyric": "[00:01.00]如果这一切都是梦境\n[00:04.00]该有多好呢\n"},
                },
            )
        # Kugou is #2 in priority and returns full word-by-word KRC + translation + romaji
        if "mobilecdn.kugou.com" in url:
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
                                "hash": "KUGOUHASH1",
                            }
                        ]
                    },
                },
            )
        if "lyrics.kugou.com/search" in url:
            return httpx.Response(
                200,
                json={"status": 200, "candidates": [{"id": "88", "accesskey": "AK"}]},
            )
        if "lyrics.kugou.com/download" in url:
            return httpx.Response(200, json={"status": 200, "content": enc_krc})
        return httpx.Response(404)

    settings = LyrxSettings(
        cache_db_path=str(tmp_path / "opt.db"),
        default_source_priority=("Netease", "Kugou"),
    )
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    lyrx_client = LyrxClient(settings, http_client=http_client)
    app = create_app(settings, client=lyrx_client)

    with TestClient(app) as client:
        # 1) Default word mode: must NOT settle for Netease's line-only LRC; upgrades to Kugou's word-by-word!
        r_word = client.post(
            "/api/v1/lyrics",
            json={"title": "Lemon", "artist": "米津玄師", "duration_ms": 255000, "mode": "word"},
        )
        assert r_word.status_code == 200
        bw = r_word.json()
        assert bw["ok"] is True
        assert bw["match"]["source"] == "Kugou"
        assert len(bw["lyrics"]["main"][0]["syllables"]) == 5
        assert len(bw["lyrics"]["translation"]) == 2
        assert len(bw["lyrics"]["romaji"]) == 2
        assert bw["latency_ms"] >= 0.0
        assert "Netease" in bw["provider_latencies_ms"]
        assert "Kugou" in bw["provider_latencies_ms"]

        # 2) Subsequent line mode + include_translation=False + include_romaji=False reuses cache and trims view!
        r_line = client.post(
            "/api/v1/lyrics",
            json={
                "title": "Lemon",
                "artist": "米津玄師",
                "duration_ms": 255000,
                "mode": "line",
                "include_translation": False,
                "include_romaji": False,
            },
        )
        bl = r_line.json()
        assert bl["ok"] is True
        assert bl["message"] == "cached"
        assert bl["provider_latencies_ms"] == {}
        assert bl["lyrics"]["main"][0]["syllables"] == []
        assert bl["lyrics"]["main"][0]["phonetic_text"] is None
        assert bl["lyrics"]["translation"] == []
        assert bl["lyrics"]["romaji"] == []

        # 3) Re-querying full word mode from cache verifies cached payload was NEVER mutated!
        r_word_cached = client.post(
            "/api/v1/lyrics",
            json={"title": "Lemon", "artist": "米津玄師", "duration_ms": 255000, "mode": "word"},
        )
        bwc = r_word_cached.json()
        assert bwc["message"] == "cached"
        assert len(bwc["lyrics"]["main"][0]["syllables"]) == 5
        assert len(bwc["lyrics"]["translation"]) == 2
        assert len(bwc["lyrics"]["romaji"]) == 2

        # 4) /api/v1/search also exposes latency_ms and provider_latencies_ms
        r_search = client.post(
            "/api/v1/search",
            json={"keyword": "Lemon", "sources": ["Netease", "Kugou"]},
        )
        bs = r_search.json()
        assert bs["ok"] is True
        assert bs["latency_ms"] >= 0.0
        assert set(bs["provider_latencies_ms"].keys()) == {"Netease", "Kugou"}
