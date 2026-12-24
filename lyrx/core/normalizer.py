"""
Unified Post-Decryption Normalizer.

Responsibilities:
1. Accurate post-decryption instrumental detection (replaces buggy pre-decryption
   0x78 0x9c header checks and scattered provider heuristics).
2. Timestamp-based track alignment for main / translation / romaji tracks.
"""

import re
from typing import List, Optional, Tuple

from .models import LyricLine, LyricMode, LyricsData

_INSTRUMENTAL_PATTERNS = (
    re.compile(r"纯音乐[，,\s]*请[您]?(?:欣赏|聆听)", re.IGNORECASE),
    re.compile(r"此歌曲为没有填词的纯音乐", re.IGNORECASE),
    re.compile(r"^纯音乐\b", re.IGNORECASE),
    re.compile(r"^instrumental\b", re.IGNORECASE),
    re.compile(r"无歌词.*纯音乐", re.IGNORECASE),
)


def is_instrumental_lyrics(lyrics: Optional[LyricsData], raw_text: str = "") -> bool:
    """
    Determine whether decrypted/parsed lyrics represent an instrumental track.

    Only inspects human-readable decoded content, never raw compression headers.
    """
    if lyrics and lyrics.main:
        # Multi-line lyrics (>3 substantive lines) are real songs unless every line is an instrumental marker
        if len(lyrics.main) <= 3:
            for line in lyrics.main:
                text = line.plain_text.strip()
                if any(pat.search(text) for pat in _INSTRUMENTAL_PATTERNS):
                    return True
        else:
            first_text = lyrics.main[0].plain_text.strip()
            if first_text.startswith("纯音乐，请欣赏") or first_text.startswith("此歌曲为没有填词的纯音乐"):
                return True
        return False

    if raw_text:
        stripped = raw_text.strip()
        if len(stripped) <= 200 and any(pat.search(stripped) for pat in _INSTRUMENTAL_PATTERNS):
            return True

    return False


def _snap_track_to_main(
    main_lines: List[LyricLine],
    secondary_lines: List[LyricLine],
    tolerance_ms: int,
) -> List[LyricLine]:
    if not main_lines or not secondary_lines:
        return secondary_lines

    # Check if secondary track carries meaningful timestamps
    has_timestamps = any(line.start_time > 0 for line in secondary_lines)
    if not has_timestamps:
        # Fallback: align by index when secondary track has no timestamps at all
        aligned: List[LyricLine] = []
        for idx, sec in enumerate(secondary_lines):
            if idx < len(main_lines):
                aligned.append(
                    sec.model_copy(
                        update={
                            "start_time": main_lines[idx].start_time,
                            "duration": main_lines[idx].duration,
                        }
                    )
                )
            else:
                aligned.append(sec)
        return aligned

    # Snap each secondary line to its nearest main line within tolerance_ms
    snapped: List[LyricLine] = []
    for sec in secondary_lines:
        best_main: Optional[LyricLine] = None
        best_diff = tolerance_ms + 1
        for main_line in main_lines:
            diff = abs(sec.start_time - main_line.start_time)
            if diff <= tolerance_ms and diff < best_diff:
                best_diff = diff
                best_main = main_line
        if best_main is not None:
            snapped.append(
                sec.model_copy(
                    update={
                        "start_time": best_main.start_time,
                        "duration": best_main.duration,
                    }
                )
            )
        else:
            snapped.append(sec)

    snapped.sort(key=lambda ln: ln.start_time)
    return snapped


def align_tracks(lyrics: LyricsData, tolerance_ms: int = 500) -> LyricsData:
    """
    Normalize sorting, non-negative durations, and timestamp alignment across
    main, translation, and romaji tracks.
    """
    main_lines = sorted(lyrics.main, key=lambda ln: ln.start_time)
    for i in range(len(main_lines) - 1):
        if main_lines[i].duration <= 0:
            main_lines[i].duration = max(0, main_lines[i + 1].start_time - main_lines[i].start_time)
    if main_lines and main_lines[-1].duration <= 0:
        main_lines[-1].duration = 5000

    trans_lines = _snap_track_to_main(main_lines, list(lyrics.translation), tolerance_ms)
    romaji_lines = _snap_track_to_main(main_lines, list(lyrics.romaji), tolerance_ms)

    return LyricsData(main=main_lines, translation=trans_lines, romaji=romaji_lines)


def zip_aligned_tracks(
    lyrics: LyricsData,
    tolerance_ms: int = 500,
) -> List[Tuple[LyricLine, Optional[LyricLine], Optional[LyricLine]]]:
    """
    Pair each main lyric line with its timestamp-matched translation and romaji line.
    Avoids array-index drift when main lyrics include intro credits missing from translations.
    """
    normalized = align_tracks(lyrics, tolerance_ms=tolerance_ms)
    trans_by_ts = {ln.start_time: ln for ln in normalized.translation}
    romaji_by_ts = {ln.start_time: ln for ln in normalized.romaji}

    paired: List[Tuple[LyricLine, Optional[LyricLine], Optional[LyricLine]]] = []
    for main_line in normalized.main:
        paired.append(
            (
                main_line,
                trans_by_ts.get(main_line.start_time),
                romaji_by_ts.get(main_line.start_time),
            )
        )
    return paired


def project_lyrics_view(
    lyrics: Optional[LyricsData],
    *,
    mode: LyricMode = "word",
    include_translation: bool = True,
    include_romaji: bool = True,
) -> Optional[LyricsData]:
    """
    Project cached full-track LyricsData according to caller switches without
    mutating the underlying cached models.
    """
    if lyrics is None:
        return None

    strip_words = mode == "line"
    strip_phonetics = not include_romaji

    if not strip_words and not strip_phonetics:
        projected_main = list(lyrics.main)
    else:
        projected_main = []
        for line in lyrics.main:
            if strip_words:
                projected_main.append(
                    line.model_copy(
                        update={
                            "syllables": [],
                            "phonetic_text": None if strip_phonetics else line.phonetic_text,
                        }
                    )
                )
            else:
                new_syls = [
                    syl.model_copy(update={"phonetic_text": None}) for syl in line.syllables
                ]
                projected_main.append(
                    line.model_copy(
                        update={
                            "syllables": new_syls,
                            "phonetic_text": None,
                        }
                    )
                )

    return LyricsData(
        main=projected_main,
        translation=list(lyrics.translation) if include_translation else [],
        romaji=list(lyrics.romaji) if include_romaji else [],
    )
