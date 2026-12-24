"""
Final Unified 26-Track Regression Suite (12 Baseline + 14 Hard-Mode).
Compares current v2.0 auto-mode results against Round 1 (baseline_report.json)
and Round 2 (hard14_report.json), plus verifies switches, SQLite cache,
direct source_id fetch, and keyword search 100% scoring.
"""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lyrx import LyrxClient, LyrxSettings
from scripts.benchmark_hard14 import HARD_TRACKS, pick_vocal_preview
from scripts.benchmark_lyrics import BENCHMARK_TRACKS


def load_prev_map(filename: str, id_key: str = "id") -> dict:
    p = ROOT / "scripts" / filename
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {item["track"][id_key]: item["auto"] for item in data}


async def main():
    r1_prev = load_prev_map("baseline_report.json")
    r2_prev = load_prev_map("hard14_report.json")

    all_tracks = [("R1", t, r1_prev.get(t["id"])) for t in BENCHMARK_TRACKS] + [
        ("R2", t, r2_prev.get(t["id"])) for t in HARD_TRACKS
    ]

    with tempfile.TemporaryDirectory() as td:
        db_path = str(Path(td) / "final_reg.db")
        settings = LyrxSettings(cache_db_path=db_path, request_timeout=12.0)
        results = []

        async with LyrxClient(settings) as client:
            print(f"=== RUNNING 26-TRACK FINAL REGRESSION (12 R1 + 14 R2) ===", flush=True)
            for idx, (rnd, tr, prev) in enumerate(all_tracks, 1):
                res = await client.get_lyrics(
                    title=tr["title"],
                    artist=tr["artist"],
                    album=tr["album"],
                    duration_ms=tr["duration_ms"],
                    force_refresh=False,
                    mode="word",
                )
                lyr = res.lyrics
                main_n = len(lyr.main) if lyr else 0
                syl_n = sum(1 for ln in lyr.main if ln.syllables) if lyr else 0
                tr_n = len(lyr.translation) if lyr else 0
                ro_n = len(lyr.romaji) if lyr else 0
                m = res.match
                vocal = pick_vocal_preview(lyr.main if lyr else [], tr["title"])

                prev_desc = ""
                if prev:
                    p_ms = prev.get("ms") or prev.get("latency_ms") or 0
                    prev_desc = (
                        f"prev=[{prev.get('source')} {prev.get('score')} "
                        f"m={prev.get('main')}(s={prev.get('syl')})/t={prev.get('tr')}/r={prev.get('ro')} {p_ms:.0f}ms]"
                    )

                print(
                    f"[{idx:02d}/26 {rnd}] {tr['title'][:16]:16s} | {res.latency_ms:6.1f}ms | "
                    f"{res.message:12s} | src={str(m.source if m else None):7s} sc={str(round(m.match_score,3) if m else None):5s} | "
                    f"m={main_n:2d}(s={syl_n:2d})/t={tr_n:2d}/r={ro_n:2d} inst={str(res.instrumental):5s} | {prev_desc}",
                    flush=True,
                )
                results.append(
                    {
                        "round": rnd,
                        "id": tr["id"],
                        "title": tr["title"],
                        "artist": tr["artist"],
                        "ok": res.ok,
                        "msg": res.message,
                        "inst": res.instrumental,
                        "latency_ms": res.latency_ms,
                        "source": m.source if m else None,
                        "source_id": m.source_id if m else None,
                        "matched_title": m.title if m else None,
                        "score": round(m.match_score, 3) if m else None,
                        "main": main_n,
                        "syl": syl_n,
                        "tr": tr_n,
                        "ro": ro_n,
                        "vocal": vocal,
                        "prev": prev,
                    }
                )
                await asyncio.sleep(0.35)

            print("\n=== FUNCTIONAL & CACHE & KEYWORD SEARCH VERIFICATION ===", flush=True)
            # 1. Cache + Line-mode view projection check on Lemon
            hit_line = await client.get_lyrics(
                title="Lemon",
                artist="米津玄師",
                album="Lemon",
                duration_ms=255000,
                mode="line",
                include_translation=False,
                include_romaji=False,
            )
            hl_syl = sum(1 for ln in hit_line.lyrics.main if ln.syllables) if hit_line.lyrics else -1
            print(
                f"  Cache+LineSwitch (Lemon): msg={hit_line.message} latency={hit_line.latency_ms}ms "
                f"main={len(hit_line.lyrics.main)} syl={hl_syl} tr={len(hit_line.lyrics.translation)} ro={len(hit_line.lyrics.romaji)}",
                flush=True,
            )

            # 2. Direct get_lyrics_by_id check
            sample_hit = next(r for r in results if r["ok"] and not r["inst"] and r["source_id"])
            by_id = await client.get_lyrics_by_id(sample_hit["source"], sample_hit["source_id"], title=sample_hit["title"])
            print(
                f"  Direct ID fetch ({sample_hit['source']}:{sample_hit['source_id']}): ok={by_id.ok} msg={by_id.message} main={len(by_id.lyrics.main) if by_id.lyrics else 0}",
                flush=True,
            )

            # 3. Free-text keyword search 100% check
            for kw in ["周杰伦 晴天", "米津玄師 Lemon", "ROSÉ Bruno Mars APT."]:
                sr, lat, _ = await client.search_detailed(kw)
                top = sr[0] if sr else None
                print(
                    f"  Search {kw!r:24s} -> {lat:5.1f}ms | count={len(sr)} | top={top.source if top else None}:{top.title if top else None} score={top.match_score if top else 0:.3f}",
                    flush=True,
                )
                await asyncio.sleep(0.25)

        out_file = ROOT / "scripts" / "final_regression_report.json"
        out_file.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSaved final 26-track report to {out_file}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
