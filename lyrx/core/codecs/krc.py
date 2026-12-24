"""
Kugou KRC Codec (Decrypter + Word-by-Word Parser).

Decryption:
1. Base64 decode
2. Skip 4-byte header ('krc1')
3. XOR with 16-byte cycling key
4. Zlib decompress
5. Strip leading UTF-8 BOM if present
"""

import base64
import json
import logging
import re
import zlib
from typing import List, Optional

from ..models import LyricLine, LyricsData, LyricSyllable

logger = logging.getLogger(__name__)

KRC_DECRYPT_KEY = bytes([
    0x40, 0x47, 0x61, 0x77, 0x5E, 0x32, 0x74, 0x47,
    0x51, 0x36, 0x31, 0x2D, 0xCE, 0xD2, 0x6E, 0x69,
])

_TIME_RE = re.compile(r"^\[(\d+),(\d+)\]")
_WORD_RE = re.compile(r"<(\d+),(\d+),\d+>([^<]*)")
_LANGUAGE_RE = re.compile(r"\[language:(.*?)\]")


def decrypt_krc(encrypted_b64: str) -> Optional[str]:
    """Decrypt base64-encoded Kugou KRC payload."""
    if not encrypted_b64:
        return None

    try:
        raw = base64.b64decode(encrypted_b64)
        if len(raw) <= 4:
            return None

        payload = raw[4:]
        key_len = len(KRC_DECRYPT_KEY)
        xored = bytes(payload[i] ^ KRC_DECRYPT_KEY[i % key_len] for i in range(len(payload)))
        decompressed = zlib.decompress(xored)
        if not decompressed:
            return None

        text = decompressed.decode("utf-8", errors="replace")
        if text.startswith("\ufeff"):
            text = text[1:]
        return text
    except Exception as e:
        logger.debug("KRC decryption failed: %s", e)
        return None


def _parse_krc_line(line_text: str) -> Optional[LyricLine]:
    time_match = _TIME_RE.match(line_text)
    if not time_match:
        return None

    start_time = int(time_match.group(1))
    line_duration = int(time_match.group(2))

    syllables: List[LyricSyllable] = []
    plain_parts: List[str] = []

    for word_match in _WORD_RE.finditer(line_text):
        offset = int(word_match.group(1))
        duration = int(word_match.group(2))
        text = word_match.group(3)
        if text:
            syllables.append(
                LyricSyllable(
                    start_time=start_time + offset,
                    duration=duration,
                    text=text,
                )
            )
            plain_parts.append(text)

    if not syllables:
        return None

    return LyricLine(
        start_time=start_time,
        duration=line_duration,
        plain_text="".join(plain_parts),
        syllables=syllables,
    )


def parse_krc(krc_text: str) -> LyricsData:
    """Parse KRC text including [language:...] phonetics and timestamped translations."""
    result = LyricsData()
    if not krc_text:
        return result

    for raw_line in re.split(r"\r\n|\n|\r", krc_text):
        line = raw_line.strip()
        if line.startswith("[") and len(line) > 4 and line[1].isdigit():
            parsed = _parse_krc_line(line)
            if parsed and parsed.syllables:
                result.main.append(parsed)

    if not result.main:
        return result

    # Normalize line durations first so translation & romaji inherit exact timing
    for i in range(len(result.main) - 1):
        if result.main[i].duration <= 0:
            result.main[i].duration = max(0, result.main[i + 1].start_time - result.main[i].start_time)

    last_line = result.main[-1]
    if last_line.duration <= 0:
        if last_line.syllables:
            last_syl = last_line.syllables[-1]
            est = (last_syl.start_time + last_syl.duration) - last_line.start_time
            last_line.duration = max(3000, est)
        else:
            last_line.duration = 5000

    # Parse [language:...] for phonetics (type=0) and translations (type=1)
    lang_match = _LANGUAGE_RE.search(krc_text)
    if lang_match:
        try:
            lang_obj = json.loads(base64.b64decode(lang_match.group(1)))
            for item in lang_obj.get("content", []):
                lyric_type = item.get("type", -1)
                lyric_content = item.get("lyricContent", [])

                if lyric_type == 1:
                    for line_idx, line_arr in enumerate(lyric_content):
                        if line_idx >= len(result.main):
                            break
                        if not line_arr:
                            continue
                        text = line_arr[0] if isinstance(line_arr, list) else str(line_arr)
                        text = text.strip()
                        if text:
                            main_line = result.main[line_idx]
                            result.translation.append(
                                LyricLine(
                                    start_time=main_line.start_time,
                                    duration=main_line.duration,
                                    plain_text=text,
                                )
                            )
                elif lyric_type == 0:
                    for line_idx, syl_arr in enumerate(lyric_content):
                        if line_idx >= len(result.main):
                            break
                        full_parts: List[str] = []
                        for syl_idx, phonetic in enumerate(syl_arr):
                            if syl_idx < len(result.main[line_idx].syllables):
                                result.main[line_idx].syllables[syl_idx].phonetic_text = phonetic
                            full_parts.append(phonetic)
                        result.main[line_idx].phonetic_text = "".join(full_parts)
        except Exception as e:
            logger.debug("Failed to parse KRC language tag: %s", e)

    for main_line in result.main:
        if main_line.phonetic_text:
            result.romaji.append(
                LyricLine(
                    start_time=main_line.start_time,
                    duration=main_line.duration,
                    plain_text=main_line.phonetic_text,
                )
            )

    return result
