"""
Track Metadata Matcher (L0).

Multi-dimensional scoring engine for candidate search results:
- Traditional -> Simplified Chinese (zhconv) + Unicode NFKC + punctuation folding
- Bracket/decoration stripping & multi-artist prefix stripping ("Artist - Title")
- Symmetric version-tag verification (Live / Remix / 3D-FX / Acoustic / Language Ver / Cover / Instrumental)
- Multi-artist & bracketed-alias set matching
- Character-level fuzzy similarity fallback (difflib.SequenceMatcher)
"""

import difflib
import re
import unicodedata
from typing import List, Optional, Sequence, Set, Tuple

from .models import SearchResult, TrackMetadata

try:
    import zhconv

    HAS_ZHCONV = True
except ImportError:
    HAS_ZHCONV = False

WEIGHT_NAME = 1.0
WEIGHT_ARTIST = 1.0
WEIGHT_DURATION = 1.0
WEIGHT_ALBUM = 0.4

SCORE_PERFECT = 7
SCORE_VERY_HIGH = 6
SCORE_HIGH = 5
SCORE_MEDIUM = 4
SCORE_LOW = 2
SCORE_NO_MATCH = 0
MAX_SINGLE_SCORE = 7

_BRACKETS_RE = re.compile(r"[\(\[【（](.*?)[\)\]】）]")
_FEAT_RE = re.compile(r"\b(?:feat\.?|ft\.?)\s+.*$", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_APOSTROPHE_RE = re.compile(r"['’`´]")
_PUNCT_RE = re.compile(r"[^\w\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]+", re.UNICODE)
_ARTIST_SPLIT_RE = re.compile(r"[,、/&×]+|\b(?:feat\.?|ft\.?|with)\b", re.IGNORECASE)

# Version tag detectors: symmetric difference between query and candidate triggers penalty
_VERSION_TAG_RULES: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("cover", re.compile(r"(?:原唱|翻唱|\bcover\b)", re.IGNORECASE)),
    (
        "instrumental",
        re.compile(
            r"(?:\binstrumental\b|\boff[\s-]*vocal\b|\bkaraoke\b|伴奏|纯音乐|卡拉ok|消音)",
            re.IGNORECASE,
        ),
    ),
    ("live", re.compile(r"(?:\blive\b|现场版?|演唱会)", re.IGNORECASE)),
    (
        "remix",
        re.compile(
            r"(?:\bremix\b|\brmx\b|\bdj\b|\bbootleg\b|\bmashup\b|\bvip\s*mix\b|dj版)",
            re.IGNORECASE,
        ),
    ),
    (
        "fx",
        re.compile(
            r"(?:\b3d\b|3d环绕|\b8d\b|环绕版?|慢摇|车载|加快版?|降调|升调|sped[\s-]*up|slowed|\breverb\b|\bnightcore\b|bass[\s-]*boost)",
            re.IGNORECASE,
        ),
    ),
    (
        "acoustic",
        re.compile(
            r"(?:\bacoustic(?:\s+version|\s+ver\.?)?\b|\bunplugged\b|不插电|木吉他版|钢琴版|\bpiano\s*ver)",
            re.IGNORECASE,
        ),
    ),
    ("lang_jp", re.compile(r"(?:\bjp\s*ver|\bjapanese\s*ver|日语版|日文版)", re.IGNORECASE)),
    ("lang_kr", re.compile(r"(?:\bkr\s*ver|\bkorean\s*ver|韩语版|韩文版)", re.IGNORECASE)),
    ("lang_en", re.compile(r"(?:\ben\s*ver|\benglish\s*ver|英语版|英文版)", re.IGNORECASE)),
    (
        "lang_cn",
        re.compile(r"(?:\bcn\s*ver|\bchinese\s*ver|\bmandarin\s*ver|国语版|中文版)", re.IGNORECASE),
    ),
    ("lang_hk", re.compile(r"(?:\bcantonese\s*ver|粤语版)", re.IGNORECASE)),
    ("short", re.compile(r"(?:\btv[\s-]*size\b|\bshort\s*ver|铃声版?|片段|试听版|\bdemo\b)", re.IGNORECASE)),
)

_HARD_REJECT_TAGS = {"cover", "instrumental"}

# Generic "<Qualifier> Ver." / "<Qualifier> Version" detector (e.g. "Twin Ver.", "Club Version")
_NAMED_VER_RE = re.compile(r"\b([a-z0-9]{2,15})\s+ver(?:sion|\.)?(?=\b|$)", re.IGNORECASE)
_NAMED_VER_IGNORED = {
    "album",
    "original",
    "studio",
    "single",
    "explicit",
    "clean",
    "remastered",
    "remaster",
    "full",
}
_NAMED_VER_ALREADY_TYPED = {
    "acoustic",
    "piano",
    "jp",
    "japanese",
    "kr",
    "korean",
    "en",
    "english",
    "cn",
    "chinese",
    "mandarin",
    "cantonese",
    "short",
    "tv",
    "live",
    "instrumental",
}
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,}")
_LATIN_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _strip_latin_diacritics(text: str) -> str:
    """Fold accents on Latin letters (ñ->n, É->E) without decomposing Japanese Kana dakuten."""
    out: List[str] = []
    for ch in text:
        code = ord(ch)
        if (0x00C0 <= code <= 0x024F) or (0x1E00 <= code <= 0x1EFF):
            decomposed = unicodedata.normalize("NFKD", ch)
            out.extend(c for c in decomposed if unicodedata.category(c) != "Mn")
        else:
            out.append(ch)
    return "".join(out)


def to_simplified(text: str) -> str:
    """Convert traditional Chinese to simplified Chinese and apply Unicode NFKC."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFKC", text)
    if HAS_ZHCONV:
        return zhconv.convert(norm, "zh-cn")
    return norm


def fold_punctuation(text: str) -> str:
    """Normalize case, simplified script, Latin diacritics, apostrophes, and punctuation spacing."""
    if not text:
        return ""
    s = _strip_latin_diacritics(to_simplified(text)).lower()
    s = _APOSTROPHE_RE.sub("", s)
    s = _PUNCT_RE.sub(" ", s)
    return _WHITESPACE_RE.sub(" ", s).strip()


def extract_version_tags(text: str) -> Set[str]:
    """Extract semantic recording/version tags (Live, Remix, 3D, JP Ver, Twin Ver, Cover, etc.)."""
    if not text:
        return set()
    norm = _strip_latin_diacritics(to_simplified(text)).lower()
    tags: Set[str] = set()
    for tag_name, pattern in _VERSION_TAG_RULES:
        if pattern.search(norm):
            tags.add(tag_name)
    for match in _NAMED_VER_RE.finditer(norm):
        qualifier = match.group(1).lower()
        if qualifier not in _NAMED_VER_IGNORED and qualifier not in _NAMED_VER_ALREADY_TYPED:
            tags.add(f"ver:{qualifier}")
    return tags


def get_core_name(name: str) -> str:
    """Extract normalized core title by stripping brackets, feat., and version suffixes."""
    if not name:
        return ""
    norm = _strip_latin_diacritics(to_simplified(name)).lower()
    result = _BRACKETS_RE.sub(" ", norm)
    result = _FEAT_RE.sub(" ", result)
    result = _NAMED_VER_RE.sub(" ", result)
    for tag_name, pattern in _VERSION_TAG_RULES:
        if tag_name in ("live", "acoustic"):
            result = pattern.sub(" ", result)
    folded = fold_punctuation(result)
    if folded:
        return folded

    # Fallback when the entire song title lives inside parentheses, e.g. "(sic)" or "(sic) (Explicit)"
    bracket_segments = _BRACKETS_RE.findall(norm)
    for seg in bracket_segments:
        candidate = fold_punctuation(seg)
        if candidate and candidate not in _NAMED_VER_IGNORED:
            return candidate
    return ""


def strip_artist_prefix(title: str, artists: Sequence[str]) -> str:
    """
    Strip leading 'Artist - Title' or 'Artist1 & Artist2 - Title' prefix
    commonly returned by Kugou and Lrclib.
    """
    if not title or not artists:
        return title

    norm_title = to_simplified(title).strip()
    lower_title = norm_title.lower()

    candidates: List[str] = []
    clean_artists = [to_simplified(a).strip() for a in artists if a and a.strip()]
    candidates.extend(clean_artists)
    if len(clean_artists) > 1:
        candidates.append(" & ".join(clean_artists))
        candidates.append(", ".join(clean_artists))
        candidates.append("、".join(clean_artists))

    candidates.sort(key=len, reverse=True)

    for artist_str in candidates:
        norm_artist = artist_str.lower()
        if not norm_artist:
            continue
        if lower_title.startswith(norm_artist):
            rest = norm_title[len(norm_artist) :].lstrip()
            if rest and rest[0] in ("-", "–", "—", ":"):
                stripped = rest[1:].strip()
                if stripped:
                    return stripped
    return title


def _expand_artist_aliases(artists: Sequence[str]) -> List[Set[str]]:
    """
    Parse artist strings into normalized alias sets per artist entity.
    Example: ["周杰伦 (Jay Chou)"] -> [{"周杰伦", "jay chou"}]
             ["The Kid LAROI & Justin Bieber"] -> [{"the kid laroi"}, {"justin bieber"}]
    """
    entities: List[Set[str]] = []
    for raw_item in artists:
        if not raw_item or not raw_item.strip():
            continue
        for chunk in _ARTIST_SPLIT_RE.split(raw_item):
            chunk = chunk.strip()
            if not chunk:
                continue
            aliases: Set[str] = set()
            for bracket_content in _BRACKETS_RE.findall(chunk):
                folded_alias = fold_punctuation(bracket_content)
                if folded_alias:
                    aliases.add(folded_alias)
            outside_raw = _BRACKETS_RE.sub(" ", chunk)
            outside = fold_punctuation(outside_raw)
            if outside:
                aliases.add(outside)
                # Split compound bilingual stage names like "G.E.M.邓紫棋" or "A-Lin黄丽玲"
                cjk_parts = _CJK_RUN_RE.findall(outside)
                latin_parts = [tok for tok in _LATIN_TOKEN_RE.findall(outside) if tok.isascii()]
                if cjk_parts and latin_parts:
                    for cjk_name in cjk_parts:
                        aliases.add(cjk_name)
                    latin_joined = " ".join(latin_parts)
                    latin_compact = "".join(latin_parts)
                    if len(latin_compact) >= 2:
                        aliases.add(latin_joined)
                        aliases.add(latin_compact)
            if aliases:
                entities.append(aliases)
    return entities


def calculate_name_score(
    track_name: str,
    result_name: str,
    track_artists: Optional[Sequence[str]] = None,
    result_artists: Optional[Sequence[str]] = None,
    *,
    check_version_tags: bool = True,
) -> Tuple[int, Set[str]]:
    """Calculate title/album match score (0..7) and mismatched version tags."""
    if not track_name or not result_name:
        return SCORE_NO_MATCH, set()

    known_artists = list(track_artists or []) + list(result_artists or [])
    result_unprefixed = strip_artist_prefix(result_name, known_artists)

    diff_tags: Set[str] = set()
    if check_version_tags:
        track_tags = extract_version_tags(track_name)
        result_tags = extract_version_tags(result_unprefixed)
        diff_tags = track_tags ^ result_tags
        if diff_tags & _HARD_REJECT_TAGS:
            return SCORE_NO_MATCH, diff_tags

    raw1 = fold_punctuation(track_name)
    raw2 = fold_punctuation(result_unprefixed)

    base_score = SCORE_NO_MATCH
    if raw1 and raw1 == raw2:
        base_score = SCORE_PERFECT
    else:
        clean1 = get_core_name(track_name)
        clean2 = get_core_name(result_unprefixed)
        if not clean1 or not clean2:
            return SCORE_NO_MATCH, diff_tags

        if clean1 == clean2:
            base_score = SCORE_VERY_HIGH
        elif clean2 in raw1 or (len(clean1) >= 2 and clean1 in clean2):
            base_score = SCORE_HIGH
        else:
            ratio = difflib.SequenceMatcher(
                None, clean1.replace(" ", ""), clean2.replace(" ", "")
            ).ratio()
            if ratio >= 0.88:
                base_score = SCORE_HIGH
            elif ratio >= 0.76:
                base_score = SCORE_MEDIUM

    if diff_tags and base_score > SCORE_LOW:
        base_score = SCORE_LOW

    return base_score, diff_tags


def calculate_artist_score(
    track_artists: Sequence[str],
    track_title: str,
    result_artists: Sequence[str],
) -> int:
    """Calculate artist match score (0..7) supporting multi-artist and bilingual aliases."""
    res_entities = _expand_artist_aliases(result_artists)
    if not res_entities:
        return SCORE_NO_MATCH

    trk_entities = _expand_artist_aliases(track_artists)

    if trk_entities:
        matched_trk = sum(
            1
            for t_aliases in trk_entities
            if any(bool(t_aliases & r_aliases) for r_aliases in res_entities)
        )
        matched_res = sum(
            1
            for r_aliases in res_entities
            if any(bool(r_aliases & t_aliases) for t_aliases in trk_entities)
        )

        if matched_trk == len(trk_entities) and matched_res == len(res_entities):
            return SCORE_PERFECT

        first_res = next(iter(res_entities[0]), "")
        if len(trk_entities) > 5 and ("various" in first_res or "群星" in first_res):
            return SCORE_VERY_HIGH

        if matched_trk == len(trk_entities) and matched_trk >= 1:
            return SCORE_VERY_HIGH if len(trk_entities) > 1 else SCORE_MEDIUM

        if len(trk_entities) == 1:
            t_only = next(iter(trk_entities[0]), "")
            r_first = next(iter(res_entities[0]), "")
            if t_only and r_first and (t_only.startswith(r_first) or r_first.startswith(t_only)):
                return SCORE_HIGH

        if matched_trk >= 1:
            return SCORE_HIGH if matched_trk / len(trk_entities) >= 0.5 else SCORE_LOW

        # Character-level fuzzy fallback for minor transliteration/Shinjitai differences
        # (e.g. '久石譲' vs '久石让', 'Shawn Mendes' vs 'Shawn Mendez')
        best_ratio = 0.0
        shared_cjk_prefix = False
        for t_aliases in trk_entities:
            for t_str in t_aliases:
                t_compact = t_str.replace(" ", "")
                if len(t_compact) < 2:
                    continue
                for r_aliases in res_entities:
                    for r_str in r_aliases:
                        r_compact = r_str.replace(" ", "")
                        if not r_compact:
                            continue
                        ratio = difflib.SequenceMatcher(None, t_compact, r_compact).ratio()
                        if ratio > best_ratio:
                            best_ratio = ratio
                        if (
                            len(t_compact) >= 3
                            and len(r_compact) >= 3
                            and t_compact[:2] == r_compact[:2]
                            and _CJK_RUN_RE.fullmatch(t_compact[:2])
                        ):
                            shared_cjk_prefix = True
        if best_ratio >= 0.84:
            return SCORE_HIGH
        if best_ratio >= 0.65 and shared_cjk_prefix:
            return SCORE_MEDIUM
    else:
        folded_title = fold_punctuation(track_title)
        for r_aliases in res_entities:
            if any(alias and alias in folded_title for alias in r_aliases):
                return SCORE_HIGH

    return SCORE_NO_MATCH


def calculate_duration_score(track_duration: int, result_duration: int) -> int:
    """Calculate duration match score (0..7), or -1 if inapplicable."""
    if track_duration <= 0 or result_duration <= 0:
        return -1

    diff = abs(track_duration - result_duration)
    if diff < 1500:
        return SCORE_PERFECT
    if diff < 3000:
        return SCORE_VERY_HIGH
    if diff < 5000:
        return SCORE_HIGH
    if diff < 10000:
        return SCORE_MEDIUM
    if diff < 20000:
        return SCORE_LOW
    return SCORE_NO_MATCH


def calculate_score(track: TrackMetadata, result: SearchResult) -> float:
    """Calculate overall weighted match score (0.0..1.0) and store on result.match_score."""
    track_artists = (
        [a.strip() for a in _ARTIST_SPLIT_RE.split(track.artist) if a.strip()]
        if track.artist
        else []
    )
    result_artist_inputs = list(result.artists)
    if result.artist_string and result.artist_string not in result_artist_inputs:
        result_artist_inputs.append(result.artist_string)

    name_score, diff_tags = calculate_name_score(
        track.title,
        result.title,
        track_artists=track_artists,
        result_artists=result_artist_inputs,
        check_version_tags=True,
    )
    artist_score = calculate_artist_score(track_artists, track.title, result.artists)
    album_score = 0
    if track.album and result.album:
        album_score, _ = calculate_name_score(
            track.album,
            result.album,
            check_version_tags=False,
        )
    duration_score = calculate_duration_score(track.duration, result.duration)

    total_score = name_score * WEIGHT_NAME + artist_score * WEIGHT_ARTIST
    max_possible = MAX_SINGLE_SCORE * (WEIGHT_NAME + WEIGHT_ARTIST)

    if track.album and result.album:
        total_score += album_score * WEIGHT_ALBUM
        max_possible += MAX_SINGLE_SCORE * WEIGHT_ALBUM

    if duration_score != -1:
        total_score += duration_score * WEIGHT_DURATION
        max_possible += MAX_SINGLE_SCORE * WEIGHT_DURATION

    raw_ratio = total_score / max_possible if max_possible > 0 else 0.0

    if diff_tags & _HARD_REJECT_TAGS:
        raw_ratio *= 0.50
    elif diff_tags:
        raw_ratio *= 0.68

    if track.duration > 0 and result.duration > 0 and abs(track.duration - result.duration) >= 45000:
        raw_ratio *= 0.75

    # Guard against unmarked wild covers when caller explicitly specified an artist
    # and the candidate artist has zero overlap/similarity (artist_score == 0)
    if track_artists and result.artists and artist_score == SCORE_NO_MATCH:
        raw_ratio *= 0.78

    result.match_score = round(raw_ratio, 6)
    return result.match_score


def score_keyword_result(keyword: str, result: SearchResult) -> float:
    """
    Score a free-text keyword search candidate (used by /api/v1/search).

    Splits matched candidate artist tokens out of `keyword` when present so
    queries like '周杰伦 晴天' or 'Shape of You Ed Sheeran' evaluate cleanly
    as (title, artist) via calculate_score instead of capping at 71.4%.
    """
    kw_folded = fold_punctuation(keyword)
    if not kw_folded:
        result.match_score = 0.0
        return 0.0

    remaining = f" {kw_folded} "
    matched_artists: List[str] = []

    for entity_aliases in _expand_artist_aliases(result.artists):
        # Match longest alias first so full stage names strip cleanly
        for alias in sorted(entity_aliases, key=len, reverse=True):
            token = f" {alias} "
            if token in remaining:
                remaining = remaining.replace(token, " ", 1)
                matched_artists.append(alias)
                break
            # Handle CJK unspaced concatenation like "周杰伦晴天"
            if any("\u4e00" <= c <= "\u9fff" for c in alias) and alias in remaining:
                remaining = remaining.replace(alias, " ", 1)
                matched_artists.append(alias)
                break

    rem_title = _WHITESPACE_RE.sub(" ", remaining).strip()

    if matched_artists and rem_title:
        return calculate_score(
            TrackMetadata(title=rem_title, artist=", ".join(matched_artists)),
            result,
        )

    # Pure title search (no extra unconsumed artist words in keyword)
    name_score, diff_tags = calculate_name_score(keyword, result.title, result_artists=result.artists)
    if name_score >= SCORE_VERY_HIGH and not diff_tags:
        result.match_score = round(name_score / MAX_SINGLE_SCORE, 6)
        return result.match_score

    return calculate_score(TrackMetadata(title=keyword.strip()), result)
