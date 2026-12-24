"""
Gentle, rate-limit-friendly baseline benchmark for LyrX v2.0.
Runs 12 representative tracks sequentially with polite pacing to measure:
- Auto-mode selection, latency, and track completeness
- Per-provider (QQMusic, Netease, Kugou, Lrclib) score, latency, word/trans/romaji coverage
"""

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lyrx import LyrxClient, LyrxSettings
from lyrx.providers import DEFAULT_PROVIDER_ORDER

BENCHMARK_TRACKS = [
    {"id": "CN_Qingtian", "category": "国语逐字", "title": "晴天", "artist": "周杰伦", "album": "叶惠美", "duration_ms": 269000},
    {"id": "CN_Yanyuan", "category": "国语YRC", "title": "演员", "artist": "薛之谦", "album": "绅士", "duration_ms": 261000},
    {"id": "HK_Fuji", "category": "粤语音译", "title": "富士山下", "artist": "陈奕迅", "album": "What's Going On...?", "duration_ms": 259000},
    {"id": "HK_Guanghui", "category": "粤语繁简", "title": "光輝歲月", "artist": "Beyond", "album": "命运派对", "duration_ms": 299000},
    {"id": "EN_Shape", "category": "英语翻译", "title": "Shape of You", "artist": "Ed Sheeran", "album": "÷", "duration_ms": 233712},
    {"id": "EN_Stay", "category": "英语多歌手", "title": "Stay", "artist": "The Kid LAROI, Justin Bieber", "album": "", "duration_ms": 141806},
    {"id": "JP_Lemon", "category": "日语三轨", "title": "Lemon", "artist": "米津玄師", "album": "Lemon", "duration_ms": 255000},
    {"id": "JP_Idol", "category": "日语片假名", "title": "アイドル", "artist": "YOASOBI", "album": "", "duration_ms": 213000},
    {"id": "KR_Ditto", "category": "韩语三轨", "title": "Ditto", "artist": "NewJeans", "album": "OMG", "duration_ms": 185507},
    {"id": "KR_LoveScen", "category": "韩语混排", "title": "Love Scenario", "artist": "iKON", "album": "Return", "duration_ms": 209000},
    {"id": "INST_River", "category": "纯音乐", "title": "River Flows in You", "artist": "Yiruma", "album": "First Love", "duration_ms": 188000},
    {"id": "LIVE_Daoxiang", "category": "Live防误配", "title": "稻香 (Live)", "artist": "周杰伦", "album": "", "duration_ms": 223000},
]


def summarize_result(res, elapsed_ms: float) -> dict:
    lyr = res.lyrics
    main_n = len(lyr.main) if lyr else 0
    syl_n = sum(1 for ln in lyr.main if ln.syllables) if lyr else 0
    tr_n = len(lyr.translation) if lyr else 0
    ro_n = len(lyr.romaji) if lyr else 0
    m = res.match
    return {
        "ok": res.ok,
        "msg": res.message,
        "ms": round(elapsed_ms, 1),
        "inst": res.instrumental,
        "source": m.source if m else None,
        "score": round(m.match_score, 3) if m else None,
        "matched_title": m.title if m else None,
        "matched_artists": m.artists if m else [],
        "main": main_n,
        "syl": syl_n,
        "tr": tr_n,
        "ro": ro_n,
    }


async def main():
    settings = LyrxSettings(cache_db_path=None, request_timeout=12.0)
    report = []

    async with LyrxClient(settings) as client:
        for idx, tr in enumerate(BENCHMARK_TRACKS, 1):
            print(f"[{idx:02d}/{len(BENCHMARK_TRACKS)}] {tr['id']} ({tr['title']} / {tr['artist']})", flush=True)

            # 1. Auto mode (all 4 sources concurrent)
            t0 = time.perf_counter()
            auto_res = await client.get_lyrics(
                title=tr["title"],
                artist=tr["artist"],
                album=tr["album"],
                duration_ms=tr["duration_ms"],
                force_refresh=True,
            )
            auto_sum = summarize_result(auto_res, (time.perf_counter() - t0) * 1000)
            await asyncio.sleep(0.25)

            # 2. Per-source sequential gentle probes
            per_source = {}
            for src in DEFAULT_PROVIDER_ORDER:
                t1 = time.perf_counter()
                res = await client.get_lyrics(
                    title=tr["title"],
                    artist=tr["artist"],
                    album=tr["album"],
                    duration_ms=tr["duration_ms"],
                    force_refresh=True,
                    prefer_sources=[src],
                )
                per_source[src] = summarize_result(res, (time.perf_counter() - t1) * 1000)
                await asyncio.sleep(0.18)

            entry = {"track": tr, "auto": auto_sum, "sources": per_source}
            report.append(entry)

            a = auto_sum
            print(
                f"  AUTO: {a['ms']:6.1f}ms | {a['msg']:12s} | src={str(a['source']):7s} "
                f"score={str(a['score']):5s} | main={a['main']}(syl={a['syl']}) tr={a['tr']} ro={a['ro']} inst={a['inst']} | matched={a['matched_title']!r}",
                flush=True,
            )
            for src in DEFAULT_PROVIDER_ORDER:
                s = per_source[src]
                print(
                    f"    - {src:7s}: {s['ms']:6.1f}ms | {s['msg']:12s} | score={str(s['score']):5s} "
                    f"| main={s['main']:2d}(syl={s['syl']:2d}) tr={s['tr']:2d} ro={s['ro']:2d} inst={s['inst']} | {s['matched_title']!r}",
                    flush=True,
                )
            await asyncio.sleep(0.30)

    out_path = ROOT / "scripts" / "baseline_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved full JSON report to {out_path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
