"""
QQ Music QRC Codec (Decrypter + XML extractor + Word-by-Word Parser).

Decryption supports both:
- New format: hex-encoded pure Zlib stream starting with 0x78 0x9c
- Legacy format: hex-encoded custom 3DES-ECB + Zlib stream

Note: Instrumental detection is deliberately NOT performed on raw 0x78 0x9c
headers; it is handled post-decryption by lyrx.core.normalizer.
"""

import html
import logging
import re
import zlib
from typing import List, Optional, Tuple

from ..models import LyricLine, LyricsData, LyricSyllable
from .des import triple_des_decrypt
from .lrc import parse_lrc

logger = logging.getLogger(__name__)

QQ_KEY = b"!@#)(*$%123ZXC!@!@#)(NHL"

_CONTENT_RE = re.compile(r"<content[^>]*><!\[CDATA\[(.*?)\]\]></content>", re.DOTALL)
_TRANS_RE = re.compile(r"<contentts[^>]*><!\[CDATA\[(.*?)\]\]></contentts>", re.DOTALL)
_ROMA_RE = re.compile(r"<contentroma[^>]*><!\[CDATA\[(.*?)\]\]></contentroma>", re.DOTALL)
_LYRIC_ATTR_RE = re.compile(
    r'<Lyric_1\b[^>]*?\bLyricContent="(.*?)"(?=\s*(?:/>|>|\b[A-Za-z_][A-Za-z0-9_]*="))',
    re.DOTALL,
)

_LINE_TIME_RE = re.compile(r"\[(\d+),(\d+)\]")
_SYLLABLE_RE = re.compile(r"(.*?)\((\d+),(\d+)\)")
_HEX_PAYLOAD_RE = re.compile(r"^(?:[0-9a-fA-F]{2})+$")


def extract_qrc_cdata(response_text: str) -> Tuple[str, str, str]:
    """Extract raw hex payloads from QQ lyric_download.fcg XML response."""
    main_m = _CONTENT_RE.search(response_text)
    trans_m = _TRANS_RE.search(response_text)
    roma_m = _ROMA_RE.search(response_text)
    return (
        main_m.group(1) if main_m else "",
        trans_m.group(1) if trans_m else "",
        roma_m.group(1) if roma_m else "",
    )


def extract_qrc_xml_content(xml_text: str) -> str:
    """Extract and HTML-unescape LyricContent attribute from decrypted QRC XML."""
    if not xml_text:
        return ""
    match = _LYRIC_ATTR_RE.search(xml_text)
    if match:
        return html.unescape(match.group(1))
    return xml_text


def decrypt_qrc(encrypted_hex: str) -> Optional[str]:
    """Decrypt hex-encoded QRC lyrics (supports both pure-Zlib and 3DES+Zlib)."""
    if not encrypted_hex:
        return None

    try:
        raw_data = bytes.fromhex(encrypted_hex.strip())
    except ValueError as e:
        logger.debug("QRC hex decode failed: %s", e)
        return None

    if not raw_data:
        return None

    try:
        if raw_data.startswith(b"\x78\x9c"):
            data_to_decompress = raw_data
        else:
            if len(raw_data) % 8 != 0:
                raw_data = raw_data + bytes(8 - (len(raw_data) % 8))
            data_to_decompress = triple_des_decrypt(raw_data, QQ_KEY)

        unzipped = zlib.decompress(data_to_decompress)
        if not unzipped:
            return None

        if unzipped.startswith(b"\xef\xbb\xbf"):
            unzipped = unzipped[3:]

        return unzipped.decode("utf-8", errors="replace")
    except Exception as e:
        logger.debug("QRC decryption/decompression failed: %s", e)
        return None


def decode_qrc_or_plain_track(raw_cdata: str) -> str:
    """
    Decode a QQ Music CDATA lyric track that may be either:
    - Hex-encoded encrypted QRC (3DES+Zlib or 78 9c Zlib) wrapped in XML, or
    - Plaintext LRC / XML (as returned in <contentts> translation blocks).
    """
    if not raw_cdata:
        return ""

    compact = raw_cdata.strip()
    if not compact:
        return ""

    if compact.startswith("\ufeff"):
        compact = compact[1:].strip()

    # Check if payload is hex-encoded binary (remove incidental whitespace first)
    hex_candidate = re.sub(r"\s+", "", compact)
    if len(hex_candidate) >= 16 and _HEX_PAYLOAD_RE.fullmatch(hex_candidate):
        decrypted = decrypt_qrc(hex_candidate)
        if decrypted:
            return extract_qrc_xml_content(decrypted).strip()
        return ""

    # Plaintext LRC or XML wrapper (e.g. QQ Music <contentts> translation track)
    unescaped = html.unescape(compact)
    return extract_qrc_xml_content(unescaped).strip()


def _parse_qrc_syllable_line(line: str) -> Optional[LyricLine]:
    time_match = _LINE_TIME_RE.match(line)
    line_dur = int(time_match.group(2)) if time_match else 0
    line_without_time = _LINE_TIME_RE.sub("", line).strip()
    if not line_without_time:
        return None

    syllables: List[LyricSyllable] = []
    plain_parts: List[str] = []

    for match in _SYLLABLE_RE.finditer(line_without_time):
        text = match.group(1)
        start_ms = int(match.group(2))
        dur_ms = int(match.group(3))
        syllables.append(LyricSyllable(start_time=start_ms, duration=dur_ms, text=text))
        plain_parts.append(text)

    if not syllables:
        return None

    return LyricLine(
        start_time=syllables[0].start_time,
        duration=line_dur,
        plain_text="".join(plain_parts),
        syllables=syllables,
    )


def _parse_single_qrc(text: str) -> List[LyricLine]:
    if not text:
        return []

    syllable_lines: List[LyricLine] = []
    normal_lines_raw: List[str] = []

    for raw_line in re.split(r"\r\n|\n|\r", text.strip()):
        line = raw_line.strip()
        if not line:
            continue
        parsed_syl = _parse_qrc_syllable_line(line)
        if parsed_syl and parsed_syl.syllables:
            syllable_lines.append(parsed_syl)
        else:
            normal_lines_raw.append(line)

    if syllable_lines:
        result = sorted(syllable_lines, key=lambda ln: ln.start_time)
        for i in range(len(result) - 1):
            if result[i].duration <= 0:
                result[i].duration = max(0, result[i + 1].start_time - result[i].start_time)
        if result and result[-1].duration <= 0:
            result[-1].duration = 5000
        return result

    return parse_lrc("\n".join(normal_lines_raw))


def parse_qrc(main_lrc: str, translation_lrc: str = "", romaji_lrc: str = "") -> LyricsData:
    """Parse QRC/LRC main, translation, and romaji tracks into LyricsData."""
    result = LyricsData()
    result.main = _parse_single_qrc(main_lrc)
    result.translation = _parse_single_qrc(translation_lrc)
    romaji_lines = _parse_single_qrc(romaji_lrc)

    if result.main and result.translation and len(result.main) > len(result.translation):
        if result.main[0].plain_text and "[kana:" in result.main[0].plain_text:
            result.main = result.main[1:]

    if romaji_lines and result.main and romaji_lines[0].syllables:
        all_romaji_syllables: List[LyricSyllable] = []
        for line in romaji_lines:
            all_romaji_syllables.extend(line.syllables)

        if all_romaji_syllables:
            romaji_cursor = 0
            for main_line in result.main:
                for main_syl in main_line.syllables:
                    start_time = main_syl.start_time
                    end_time = main_syl.start_time + max(1, main_syl.duration)
                    merged_parts: List[str] = []
                    for i in range(romaji_cursor, len(all_romaji_syllables)):
                        r_syl = all_romaji_syllables[i]
                        if start_time <= r_syl.start_time < end_time:
                            merged_parts.append(r_syl.text)
                        if r_syl.start_time >= end_time:
                            if i > 0:
                                romaji_cursor = i - 1
                            break
                    if merged_parts:
                        main_syl.phonetic_text = "".join(merged_parts)

            result.romaji = []
            for main_line in result.main:
                phonetic = main_line.phonetic_text or "".join(
                    s.phonetic_text or "" for s in main_line.syllables
                )
                if phonetic:
                    result.romaji.append(
                        LyricLine(
                            start_time=main_line.start_time,
                            duration=main_line.duration,
                            plain_text=phonetic,
                        )
                    )
    elif romaji_lines:
        result.romaji = romaji_lines

    return result
