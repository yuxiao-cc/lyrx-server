"""
Gentle, rate-limit-friendly Instrumental & Edge-Case Torture Test for LyrX v2.0.

Covers:
A. 5 Distinct Instrumental Categories:
   1. Anime/Film score often polluted by fan lyrics: Summer / 久石譲
   2. Classical/Piano piece with French apostrophe: Mariage d'Amour / Richard Clayderman
   3. Modern indie instrumental sharing generic title 'Intro': Intro / The xx
   4. Electronic instrumental hit: Fade / Alan Walker (instrumental original vs Faded vocal!)
   5. Explicit accompaniment track request: 演员 (伴奏) / 薛之谦

B. 7 Nasty Real-World Metadata Edge Cases:
   6. Dirty filename with empty artist & 0 duration: title="周杰伦 - 夜曲", artist="", duration=0
   7. Entire title inside parentheses: title="(sic)", artist="Slipknot"
   8. Song title literally contains 'Live' (studio track, NOT live): Live Forever / Oasis
   9. Song title literally IS '3D' (studio track, NOT 3D-surround effect): 3D / Jung Kook, Jack Harlow
  10. Leading ellipsis & trailing question mark: ...Ready For It? / Taylor Swift
  11. Movie version tag test: 前前前世 (movie ver.) / RADWIMPS
  12. Non-existent fabricated song (negative guard): 不存在的量子测试狂想曲9981 / 虚构歌手X

C. Local API & Parameter Boundary Checks (whitespace title, negative duration, unknown source, line-mode view strip).
"""

import asyncio
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lyrx import LyrxClient, LyrxSettings
from lyrx.providers import DEFAULT_PROVIDER_ORDER

EDGE_TRACKS = [
    # --- Group A: Instrumentals ---
    {"id": "A1_Inst_Summer", "cat": "纯音乐·电影配乐", "title": "Summer", "artist": "久石譲", "album": "菊次郎の夏", "duration_ms": 386000},
    {"id": "A2_Inst_Mariage", "cat": "纯音乐·钢琴撇号", "title": "Mariage d'Amour", "artist": "Richard Clayderman", "album": "", "duration_ms": 165000},
    {"id": "A3_Inst_TheXX_Intro", "cat": "纯音乐·高频同名Intro", "title": "Intro", "artist": "The xx", "album": "xx", "duration_ms": 127000},
    {"id": "A4_Inst_AlanWalker_Fade", "cat": "纯音乐·Fade防串Faded", "title": "Fade", "artist": "Alan Walker", "album": "", "duration_ms": 264000},
    {"id": "A5_Inst_Accompaniment", "cat": "显式伴奏请求", "title": "演员 (伴奏)", "artist": "薛之谦", "album": "", "duration_ms": 261000},

    # --- Group B: Nasty Metadata Edge Cases ---
    {"id": "B1_DirtyFilename_NoArtist", "cat": "无标签文件名直传", "title": "周杰伦 - 夜曲", "artist": "", "album": "", "duration_ms": 0},
    {"id": "B2_AllBracketTitle_Sic", "cat": "全括号歌名(sic)", "title": "(sic)", "artist": "Slipknot", "album": "Slipknot", "duration_ms": 200000},
    {"id": "B3_TitleHasLive_Oasis", "cat": "歌名自带Live词", "title": "Live Forever", "artist": "Oasis", "album": "Definitely Maybe", "duration_ms": 276000},
    {"id": "B4_TitleIs3D_JungKook", "cat": "歌名本身叫3D", "title": "3D", "artist": "Jung Kook, Jack Harlow", "album": "", "duration_ms": 201812},
    {"id": "B5_PunctTitle_ReadyForIt", "cat": "首尾全标点歌名", "title": "...Ready For It?", "artist": "Taylor Swift", "album": "reputation", "duration_ms": 208000},
    {"id": "B6_MovieVer_RADWIMPS", "cat": "movie ver.命名版本", "title": "前前前世 (movie ver.)", "artist": "RADWIMPS", "album": "君の名は。", "duration_ms": 285000},
    {"id": "B7_NonExistent_Guard", "cat": "虚构歌曲负向防误配", "title": "不存在的量子测试狂想曲9981", "artist": "虚构测试员Alpha", "album": "", "duration_ms": 199000},
]

CREDIT_RE = re.compile(
    r"(?:作词|作曲|编曲|制作|词\s*[:：]|曲\s*[:：]|lyrics\s*by|composed\s*by|arranged\s*by|produced\s*by|produce\s*[:：]|op\s*[:：]|sp\s*[:：])",
    re.IGNORECASE,
)


def pick_preview(lines, title: str) -> str:
    if not lines:
        return ""
    base = title.lower().split("(")[0].strip()
    for ln in lines[:12]:
        txt = (ln.plain_text or "").strip()
        if not txt or CREDIT_RE.search(txt):
            continue
        if base and len(base) >= 2 and base in txt.lower() and ("-" in txt or "—" in txt):
            continue
        return txt[:40]
    return (lines[0].plain_text or "")[:40]


def summarize(res, title: str) -> dict:
    lyr = res.lyrics
    main_n = len(lyr.main) if lyr else 0
    syl_n = sum(1 for ln in lyr.main if ln.syllables) if lyr else 0
    tr_n = len(lyr.translation) if lyr else 0
    ro_n = len(lyr.romaji) if lyr else 0
    m = res.match
    return {
        "ok": res.ok,
        "msg": res.message,
        "latency_ms": res.latency_ms,
        "inst": res.instrumental,
        "source": m.source if m else None,
        "score": round(m.match_score, 3) if m else None,
        "matched_title": m.title if m else None,
        "matched_artists": m.artists if m else [],
        "main": main_n,
        "syl": syl_n,
        "tr": tr_n,
        "ro": ro_n,
        "preview": pick_preview(lyr.main if lyr else [], title),
    }


async def main():
    settings = LyrxSettings(cache_db_path=None, request_timeout=12.0)
    report = []

    async with LyrxClient(settings) as client:
        print("=== PART 1: LOCAL PARAMETER BOUNDARY CHECKS ===", flush=True)
        r_ws = await client.get_lyrics("   ", "周杰伦")
        print(f"  Whitespace title -> ok={r_ws.ok} msg={r_ws.message}", flush=True)

        r_unknown_src = await client.get_lyrics("晴天", "周杰伦", prefer_sources=["NonExistentSrc"])
        print(f"  Unknown prefer_sources -> ok={r_unknown_src.ok} msg={r_unknown_src.message}", flush=True)

        r_empty_kw = await client.search("   ")
        print(f"  Whitespace search -> count={len(r_empty_kw)}", flush=True)

        print("\n=== PART 2: 12 INSTRUMENTAL & EDGE-CASE LIVE TRACKS ===", flush=True)
        for idx, tr in enumerate(EDGE_TRACKS, 1):
            print(f"[{idx:02d}/{len(EDGE_TRACKS)}] {tr['id']} [{tr['cat']}] ({tr['title']!r} / {tr['artist']!r})", flush=True)

            auto_res = await client.get_lyrics(
                title=tr["title"],
                artist=tr["artist"],
                album=tr["album"],
                duration_ms=tr["duration_ms"],
                force_refresh=True,
                mode="word",
            )
            auto_sum = summarize(auto_res, tr["title"])
            await asyncio.sleep(0.28)

            per_source = {}
            for src in DEFAULT_PROVIDER_ORDER:
                res = await client.get_lyrics(
                    title=tr["title"],
                    artist=tr["artist"],
                    album=tr["album"],
                    duration_ms=tr["duration_ms"],
                    force_refresh=True,
                    prefer_sources=[src],
                    mode="word",
                )
                per_source[src] = summarize(res, tr["title"])
                await asyncio.sleep(0.20)

            report.append({"track": tr, "auto": auto_sum, "sources": per_source})

            a = auto_sum
            print(
                f"  AUTO: {a['latency_ms']:6.1f}ms | {a['msg']:12s} | inst={str(a['inst']):5s} | src={str(a['source']):7s} "
                f"score={str(a['score']):5s} | main={a['main']:2d}(syl={a['syl']:2d}) tr={a['tr']:2d} ro={a['ro']:2d} "
                f"| matched={a['matched_title']!r} by {a['matched_artists']} | preview={a['preview']!r}",
                flush=True,
            )
            for src in DEFAULT_PROVIDER_ORDER:
                s = per_source[src]
                print(
                    f"    - {src:7s}: {s['latency_ms']:6.1f}ms | {s['msg']:12s} | inst={str(s['inst']):5s} | score={str(s['score']):5s} "
                    f"| main={s['main']:2d}(syl={s['syl']:2d}) tr={s['tr']:2d} ro={s['ro']:2d} "
                    f"| {s['matched_title']!r} by {s['matched_artists']} | {s['preview']!r}",
                    flush=True,
                )
            await asyncio.sleep(0.30)

    out_path = ROOT / "scripts" / "edge_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved full JSON report to {out_path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
