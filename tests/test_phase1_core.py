"""
Phase 1 unit tests for L0 Pure Domain Core (lyrx.core).
100% offline: verifies codecs, normalizer, matcher, and zero-I/O boundary.
"""

import ast
from pathlib import Path

from lyrx.core.codecs import (
    aes_ecb_decrypt,
    aes_ecb_encrypt,
    decrypt_krc,
    decrypt_qrc,
    eapi_encrypt,
    extract_qrc_cdata,
    extract_qrc_xml_content,
    parse_krc,
    parse_lrc,
    parse_qrc,
    parse_yrc,
    triple_des_decrypt,
    triple_des_encrypt,
)
from lyrx.core.matcher import calculate_score, strip_artist_prefix
from lyrx.core.models import LyricLine, LyricsData, SearchResult, TrackMetadata
from lyrx.core.normalizer import align_tracks, is_instrumental_lyrics, zip_aligned_tracks
from tests.fixtures.samples import (
    QRC_QQ_KEY,
    SAMPLE_LRC_MULTI_TS,
    SAMPLE_QRC_INSTRUMENTAL,
    SAMPLE_QRC_MAIN,
    SAMPLE_QRC_ROMAJI,
    SAMPLE_QRC_TRANS,
    SAMPLE_YRC_TEXT,
    make_krc_encrypted_b64,
    make_krc_text,
    make_qrc_3des_hex,
    make_qrc_xml,
    make_qrc_zlib_hex,
)


# ---------------------------------------------------------------------------
# 1. Architectural Boundary Guard (L0 must have ZERO I/O or web imports)
# ---------------------------------------------------------------------------

def test_l0_core_has_zero_forbidden_imports():
    forbidden = {"httpx", "fastapi", "uvicorn", "redis", "starlette", "requests", "urllib"}
    core_dir = Path(__file__).resolve().parent.parent / "lyrx" / "core"
    py_files = list(core_dir.rglob("*.py"))
    assert len(py_files) >= 8

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root not in forbidden, f"Forbidden import {root} in {py_file}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                assert root not in forbidden, f"Forbidden import {root} in {py_file}"


# ---------------------------------------------------------------------------
# 2. Crypto & QRC Codec (including 78 9c non-instrumental bugfix)
# ---------------------------------------------------------------------------

def test_3des_round_trip():
    plaintext = b"0123456789abcdef"
    ct = triple_des_encrypt(plaintext, QRC_QQ_KEY)
    assert ct != plaintext
    assert triple_des_decrypt(ct, QRC_QQ_KEY) == plaintext


def test_aes_and_eapi_encrypt():
    key = b"e82ckenh8dichen8"
    ct = aes_ecb_encrypt(b"hello-lyrx", key)
    assert aes_ecb_decrypt(ct, key) == b"hello-lyrx"

    body = eapi_encrypt("/api/song/lyric/v1", {"id": "12345"})
    assert body.startswith(b"params=")
    assert len(body) > 20


def test_qrc_new_789c_format_is_not_falsely_flagged_instrumental():
    xml = make_qrc_xml(SAMPLE_QRC_MAIN)
    hex_payload = make_qrc_zlib_hex(xml)
    assert hex_payload.startswith("789C")

    decrypted = decrypt_qrc(hex_payload)
    assert decrypted is not None
    extracted = extract_qrc_xml_content(decrypted)
    lyrics = parse_qrc(extracted, SAMPLE_QRC_TRANS, SAMPLE_QRC_ROMAJI)

    assert len(lyrics.main) == 2
    assert len(lyrics.main[0].syllables) == 6
    assert lyrics.main[0].plain_text == "故事的小黄花"
    assert len(lyrics.translation) == 2
    assert len(lyrics.romaji) == 2
    assert is_instrumental_lyrics(lyrics, extracted) is False


def test_qrc_legacy_3des_format_decrypt_and_cdata_extract():
    xml = make_qrc_xml(SAMPLE_QRC_MAIN)
    hex_payload = make_qrc_3des_hex(xml, triple_des_encrypt)
    assert not hex_payload.startswith("789C")

    fake_resp = f"<lyric><content><![CDATA[{hex_payload}]]></content></lyric>"
    main_hex, trans_hex, roma_hex = extract_qrc_cdata(fake_resp)
    assert main_hex == hex_payload
    assert trans_hex == ""
    assert roma_hex == ""

    decrypted = decrypt_qrc(main_hex)
    assert decrypted is not None
    lyrics = parse_qrc(extract_qrc_xml_content(decrypted))
    assert len(lyrics.main) == 2
    assert lyrics.main[0].plain_text == "故事的小黄花"


def test_qrc_true_instrumental_detected_post_decryption():
    xml = make_qrc_xml(SAMPLE_QRC_INSTRUMENTAL)
    hex_payload = make_qrc_zlib_hex(xml)
    decrypted = decrypt_qrc(hex_payload)
    assert decrypted is not None
    extracted = extract_qrc_xml_content(decrypted)
    lyrics = parse_qrc(extracted)
    assert is_instrumental_lyrics(lyrics, extracted) is True


# ---------------------------------------------------------------------------
# 3. KRC, YRC, and Multi-Timestamp LRC Codecs
# ---------------------------------------------------------------------------

def test_krc_decrypt_and_parse_assigns_translation_timestamps():
    raw_krc = make_krc_text()
    enc_b64 = make_krc_encrypted_b64(raw_krc)

    decrypted = decrypt_krc(enc_b64)
    assert decrypted is not None
    assert "[ti:Lemon]" in decrypted

    lyrics = parse_krc(decrypted)
    assert len(lyrics.main) == 2
    assert lyrics.main[0].plain_text == "夢ならばさ"
    assert len(lyrics.main[0].syllables) == 5
    # Verify KRC translations now inherit real timestamps instead of 0
    assert len(lyrics.translation) == 2
    assert lyrics.translation[0].start_time == 1000
    assert lyrics.translation[0].plain_text == "如果这一切都是梦境"
    assert lyrics.translation[1].start_time == 4000
    assert len(lyrics.romaji) == 2
    assert lyrics.romaji[0].start_time == 1000


def test_yrc_parser_skips_json_header_and_parses_syllables():
    lines = parse_yrc(SAMPLE_YRC_TEXT)
    assert len(lines) == 2
    assert lines[0].start_time == 12000
    assert lines[0].plain_text == "简单点吧"
    assert len(lines[0].syllables) == 4


def test_lrc_parser_handles_multi_timestamp_lines():
    lines = parse_lrc(SAMPLE_LRC_MULTI_TS)
    assert len(lines) == 4
    timestamps = [ln.start_time for ln in lines]
    assert timestamps == [5000, 10500, 15000, 80250]
    assert lines[1].plain_text == "Repeated chorus line"
    assert lines[3].plain_text == "Repeated chorus line"


# ---------------------------------------------------------------------------
# 4. Normalizer Track Alignment
# ---------------------------------------------------------------------------

def test_align_and_zip_tracks_avoids_credit_line_index_drift():
    lyrics = LyricsData(
        main=[
            LyricLine(start_time=0, duration=2000, plain_text="作词 : 米津玄師"),
            LyricLine(start_time=5000, duration=3000, plain_text="夢ならばどれほど"),
            LyricLine(start_time=8000, duration=3000, plain_text="よかったでしょう"),
        ],
        translation=[
            LyricLine(start_time=5120, duration=3000, plain_text="如果这一切都是梦境"),
            LyricLine(start_time=8050, duration=3000, plain_text="该有多好呢"),
        ],
    )
    aligned = align_tracks(lyrics, tolerance_ms=500)
    assert aligned.translation[0].start_time == 5000
    assert aligned.translation[1].start_time == 8000

    paired = zip_aligned_tracks(lyrics, tolerance_ms=500)
    assert paired[0][1] is None  # Credit line gets no mis-aligned translation
    assert paired[1][1] is not None and paired[1][1].plain_text == "如果这一切都是梦境"
    assert paired[2][1] is not None and paired[2][1].plain_text == "该有多好呢"


# ---------------------------------------------------------------------------
# 5. Matcher Scoring (Kugou prefix fix & cover rejection)
# ---------------------------------------------------------------------------

def test_matcher_strips_kugou_artist_prefix_for_english_tracks():
    assert strip_artist_prefix("Ed Sheeran-Shape Of You (Tropical Rmx)", ["Ed Sheeran"]) == "Shape Of You (Tropical Rmx)"

    track = TrackMetadata(title="Shape of You", artist="Ed Sheeran", duration=233712)
    kugou_result = SearchResult(
        source="Kugou",
        title="Ed Sheeran-Shape Of You (Original)",
        artists=["Ed Sheeran"],
        duration=234000,
    )
    score = calculate_score(track, kugou_result)
    assert score >= 0.90


def test_matcher_rejects_cover_when_original_requested():
    track = TrackMetadata(title="晴天", artist="周杰伦", album="叶惠美", duration=269000)
    cover_result = SearchResult(
        source="Netease",
        title="晴天 (原唱 周杰伦)",
        artists=["RyaVocal"],
        duration=269000,
    )
    score = calculate_score(track, cover_result)
    assert score < 0.60
