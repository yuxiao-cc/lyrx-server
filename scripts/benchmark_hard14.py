"""
Gentle, rate-limit-friendly 14-track adversarial benchmark for LyrX v2.0.
Tests:
- Same-title different-artist pairs (红豆 王菲 vs 方大同; Closer Chainsmokers vs Ne-Yo)
- Multi-artist & punctuation/diacritic challenges (APT., 打上花火, Senorita -> Señorita)
- Same-song version pairs (泡沫 Studio vs Live; 十年 vs 明年今日; Cupid vs Cupid Twin Ver.)
- Cross-language group aliases & bilingual titles (봄날 (Spring Day) / BTS)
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

HARD_TRACKS = [
    {"id": "01_Hongdou_Faye", "group": "同名异曲A1", "title": "红豆", "artist": "王菲", "album": "唱游", "duration_ms": 256000},
    {"id": "02_Hongdou_Khalil", "group": "同名异曲A2", "title": "红豆", "artist": "方大同", "album": "Timeless 可啦思刻", "duration_ms": 237000},
    {"id": "03_Closer_Chainsmokers", "group": "同名异曲B1", "title": "Closer", "artist": "The Chainsmokers, Halsey", "album": "", "duration_ms": 244960},
    {"id": "04_Closer_NeYo", "group": "同名异曲B2", "title": "Closer", "artist": "Ne-Yo", "album": "Year of the Gentleman", "duration_ms": 234000},
    {"id": "05_APT_Rose_Bruno", "group": "多歌手+句号重音", "title": "APT.", "artist": "ROSÉ, Bruno Mars", "album": "", "duration_ms": 169917},
    {"id": "06_Hanabi_DAOKO_Yonezu", "group": "多歌手+乘号", "title": "打上花火", "artist": "DAOKO, 米津玄師", "album": "", "duration_ms": 289000},
    {"id": "07_Senorita_NoTilde", "group": "多歌手+缺变音符", "title": "Senorita", "artist": "Shawn Mendes, Camila Cabello", "album": "", "duration_ms": 190960},
    {"id": "08_Paomo_Studio", "group": "版本对抗C1(原版)", "title": "泡沫", "artist": "G.E.M. 邓紫棋", "album": "Xposed", "duration_ms": 258000},
    {"id": "09_Paomo_Live", "group": "版本对抗C2(Live)", "title": "泡沫 (Live)", "artist": "邓紫棋", "album": "", "duration_ms": 297000},
    {"id": "10_Shinian_Mandarin", "group": "同曲双语D1(国语)", "title": "十年", "artist": "陈奕迅", "album": "黑白灰", "duration_ms": 205000},
    {"id": "11_Mingnian_Cantonese", "group": "同曲双语D2(粤语)", "title": "明年今日", "artist": "陈奕迅", "album": "The Line-Up", "duration_ms": 205000},
    {"id": "12_Cupid_KR", "group": "版本对抗E1(韩版)", "title": "Cupid", "artist": "FIFTY FIFTY", "album": "The Beginning: Cupid", "duration_ms": 174253},
    {"id": "13_Cupid_TwinVer", "group": "版本对抗E2(英版)", "title": "Cupid (Twin Ver.)", "artist": "FIFTY FIFTY", "album": "The Beginning: Cupid", "duration_ms": 174253},
    {"id": "14_SpringDay_BTS", "group": "跨语种团名别名", "title": "봄날 (Spring Day)", "artist": "BTS", "album": "You Never Walk Alone", "duration_ms": 274000},
]

_CREDIT_RE = re.compile(
    r"(?:作词|作曲|编曲|制作人|词\s*[:：]|曲\s*[:：]|lyricist|composer|arranger|producer)",
    re.IGNORECASE,
)


def pick_vocal_preview(lines, title: str) -> str:
    if not lines:
        return ""
    norm_t = title.lower().split("(")[0].strip()
    for ln in lines[:12]:
        txt = (ln.plain_text or "").strip()
        if not txt or _CREDIT_RE.search(txt):
            continue
        if norm_t and norm_t in txt.lower() and ("-" in txt or "—" in txt):
            continue
        return txt[:38]
    return (lines[0].plain_text or "")[:38]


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
        "provider_latencies_ms": res.provider_latencies_ms,
        "inst": res.instrumental,
        "source": m.source if m else None,
        "source_id": m.source_id if m else None,
        "score": round(m.match_score, 3) if m else None,
        "matched_title": m.title if m else None,
        "matched_artists": m.artists if m else [],
        "matched_duration": m.duration if m else 0,
        "main": main_n,
        "syl": syl_n,
        "tr": tr_n,
        "ro": ro_n,
        "preview": pick_vocal_preview(lyr.main if lyr else [], title),
    }


async def main():
    settings = LyrxSettings(cache_db_path=None, request_timeout=12.0)
    report = []

    async with LyrxClient(settings) as client:
        for idx, tr in enumerate(HARD_TRACKS, 1):
            print(f"[{idx:02d}/{len(HARD_TRACKS)}] {tr['id']} ({tr['title']} / {tr['artist']})", flush=True)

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
                f"  AUTO: {a['latency_ms']:6.1f}ms | {a['msg']:9s} | src={str(a['source']):7s} "
                f"score={str(a['score']):5s} | main={a['main']:2d}(syl={a['syl']:2d}) tr={a['tr']:2d} ro={a['ro']:2d} "
                f"| matched={a['matched_title']!r} by {a['matched_artists']} | vocal={a['preview']!r}",
                flush=True,
            )
            print(f"    prov_ms={a['provider_latencies_ms']}", flush=True)
            for src in DEFAULT_PROVIDER_ORDER:
                s = per_source[src]
                print(
                    f"    - {src:7s}: {s['latency_ms']:6.1f}ms | {s['msg']:9s} | score={str(s['score']):5s} "
                    f"| main={s['main']:2d}(syl={s['syl']:2d}) tr={s['tr']:2d} ro={s['ro']:2d} "
                    f"| {s['matched_title']!r} by {s['matched_artists']} | {s['preview']!r}",
                    flush=True,
                )
            await asyncio.sleep(0.32)

    out_path = ROOT / "scripts" / "hard14_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved full JSON report to {out_path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
