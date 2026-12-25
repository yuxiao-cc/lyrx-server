# LyrX Server

[简体中文](README.md) | English

A multi-platform lyrics aggregation Python library and local HTTP service supporting **QQ Music**, **NetEase Cloud Music**, **Kugou Music**, and **Lrclib**, with word-by-word timing, line-synced lyrics, translations, and romanized/phonetic tracks.

It can be used directly in Python as a framework-free async library (`lyrx`), or launched as a lightweight local HTTP server for cross-process desktop clients.

## Capabilities

- **Concurrent Multi-Source Aggregation**: Queries selected providers concurrently and ranks candidates by metadata match score plus actual track completeness (preventing line-only LRC results from preempting word-by-word lyrics).
- **Word-by-Word & Multi-Track Parsing**: Natively decodes QRC, YRC, and KRC word-synced formats alongside standard LRC, outputting normalized millisecond timelines for `main`, `translation`, and `romaji` tracks.
- **Auto-Match & Direct-ID Fetch**: Supports automatic best-match lookup by title/artist/album/duration as well as direct candidate retrieval via `source + source_id` after keyword search.
- **On-Demand View Projection**: Switch between `"word"` and `"line"` granularity (`mode`) or toggle `include_translation` and `include_romaji` without re-fetching upstream sources.
- **Version Filtering & Instrumental Detection**: Performs symmetric version-tag verification (`Live`, `Remix`, `Inst.`, `Ver.`, etc.), filters unmarked wild covers, and identifies instrumental tracks (`instrumental: true`).
- **Persistent Local Cache & Latency Telemetry**: Built-in two-tier cache combining in-memory `TTLCache` with local `SQLite` (`.lyrx_cache.db`) across restarts, plus end-to-end `latency_ms` and per-provider `provider_latencies_ms` metrics.

### Supported Providers

| Provider | Native Format | Word-by-Word | Translation | Romaji / Phonetics | Notes |
|---|---|---|---|---|---|
| `QQMusic` | QRC / LRC | Yes | Yes | Yes | Broad CJK catalog with romaji and Jyutping coverage |
| `Netease` | YRC / LRC | Yes | Yes | Yes | Reliable YRC word timing, Chinese translations, and Japanese romaji |
| `Kugou` | KRC | Yes | Yes | Yes | KRC containers with embedded word timing, translation, and phonetic tracks |
| `Lrclib` | LRC | No | No | No | Open lyrics database with strong Western catalog and `instrumental` flags |

## Installation & Quick Start

### Requirements

- Python 3.10+

### Install

```bash
cd lyrx-server
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# Option 1: Full installation (core library + local HTTP server)
pip install -r requirements.txt

# Option 2: Core async Python library only (no FastAPI / Uvicorn)
pip install .
```

### Start Local HTTP Server

```bash
python run.py
```

If installed via `pip install ".[server]"`, you can also run the `lyrx-server` CLI directly. The server listens on `http://127.0.0.1:8000` by default:

- **Built-in Web Test UI**: `http://127.0.0.1:8000/`
- **OpenAPI Documentation**: `http://127.0.0.1:8000/docs`
- **Health Check**: `http://127.0.0.1:8000/health`

### Built-in Web Test UI

Once the local server is running, open `http://127.0.0.1:8000/` in your browser to use the built-in test console (or open `test_ui.html` directly from disk, verify the server URL in the top-right bar, and click **检查** to test connectivity).

The console provides two tabs:
1. **Search (`/api/v1/search`)**: Search across selected providers by keyword, inspect candidate durations, match scores, and per-provider latencies, and click **加载歌词** on any row to fetch that exact candidate via `source + source_id`.
2. **Lyrics (`/api/v1/lyrics`)**: Query by song title (required) and optional artist, album, and duration, toggle `word` / `line` mode, translation, romaji, and force-refresh options, and inspect matched metadata, aligned multi-track timelines, or raw JSON output.

### CLI Flags & Environment Variables

| CLI Flag | Environment Variable | Default | Description |
|---|---|---|---|
| `--host` | `LYRX_HOST` | `127.0.0.1` | Bind host (use `--host 0.0.0.0` for LAN access) |
| `--port` | `LYRX_PORT` | `8000` | Bind port |
| `--reload` | `LYRX_DEBUG` | `false` | Enable auto-reload |
| `--cache-db` | `LYRX_CACHE_DB_PATH` | `.lyrx_cache.db` | Local SQLite cache file path (set empty string to disable disk cache) |
| `--no-disk-cache` | None | `false` | Disable SQLite persistence and use in-memory cache only |
| None | `LYRX_TIMEOUT` | `10.0` | Per-request upstream HTTP timeout in seconds |
| None | `LYRX_MATCH_THRESHOLD` | `0.60` | Minimum auto-match score threshold (`0.0` ~ `1.0`) |
| None | `LYRX_DEFAULT_SOURCES` | `QQMusic,Netease,Kugou,Lrclib` | Comma-separated default provider list |
| None | `LYRX_CACHE_TTL` | `604800` | Cache TTL in seconds (default: 7 days) |
| None | `LYRX_CACHE_MAX_SIZE` | `2000` | Maximum in-memory cache entries |

## Python SDK Usage

Use `LyrxClient` directly in async Python applications without running an HTTP server:

```python
import asyncio
from lyrx import LyrxClient, LyrxSettings


async def main() -> None:
    settings = LyrxSettings(cache_db_path=".lyrx_cache.db")
    async with LyrxClient(settings) as client:
        # 1. Auto-match best lyrics by track metadata
        result = await client.get_lyrics(
            title="晴天",
            artist="周杰伦",
            album="叶惠美",
            duration_ms=269000,
            prefer_sources=["QQMusic", "Netease", "Kugou", "Lrclib"],
            mode="word",               # "word" keeps syllables, "line" strips syllable arrays
            include_translation=True,
            include_romaji=True,
            force_refresh=False,
        )
        if result.ok and result.lyrics:
            print(f"Matched: {result.match.source} ({result.match.match_score}) in {result.latency_ms} ms")
            print(f"Main lyric lines: {len(result.lyrics.main)}")

        # 2. Concurrent keyword search
        candidates = await client.search("周杰伦 晴天", sources=["QQMusic", "Netease"])
        for item in candidates[:3]:
            print(item.source, item.source_id, item.title, item.artist_string, item.match_score)

        # 3. Direct fetch by (source, source_id)
        if candidates:
            picked = candidates[0]
            direct = await client.get_lyrics_by_id(
                source=picked.source,
                source_id=picked.source_id,
                title=picked.title,
                artist=picked.artist_string,
                duration_ms=picked.duration,
                mode="word",
            )
            print("Direct fetch status:", direct.message)


asyncio.run(main())
```

## HTTP API Reference

- **Base URL**: `http://127.0.0.1:8000`
- **Content-Type**: `application/json`

### Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/` | GET | Built-in Web Test UI (`test_ui.html`) |
| `/health` | GET | Service health check |
| `/api/v1/sources` | GET | List available lyric providers |
| `/api/v1/search` | POST | Concurrent keyword song search |
| `/api/v1/lyrics` | POST | Auto-match best lyrics or fetch directly by `source + source_id` |

### 1. Health Check (`GET /health`)

Response:

```json
{
  "status": "ok",
  "service": "lyrx-server"
}
```

### 2. List Available Sources (`GET /api/v1/sources`)

Response:

```json
{
  "sources": [
    {"name": "QQMusic", "description": "QQ Music - Chinese music platform"},
    {"name": "Netease", "description": "Netease Cloud Music - Chinese music platform"},
    {"name": "Kugou", "description": "Kugou Music - Chinese music platform"},
    {"name": "Lrclib", "description": "Lrclib.net - Open lyrics database"}
  ]
}
```

### 3. Search Songs (`POST /api/v1/search`)

Concurrently searches specified providers by keyword. Results are sorted by `match_score` in descending order, and every item carries canonical `source` and `source_id` values ready for `/api/v1/lyrics`.

Request body:

```json
{
  "keyword": "周杰伦 晴天",
  "sources": ["QQMusic", "Netease", "Kugou", "Lrclib"]
}
```

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `keyword` | string | Yes | None | Search keyword (song title or `artist title`) |
| `sources` | string[] | No | All 4 sources | Providers to query concurrently |

Response example:

```json
{
  "ok": true,
  "results": [
    {
      "title": "晴天",
      "artists": ["周杰伦"],
      "artist_string": "周杰伦",
      "album": "叶惠美",
      "album_artists": [],
      "duration": 269000,
      "source": "QQMusic",
      "source_id": "97773",
      "has_word_by_word": false,
      "has_translation": false,
      "has_romaji": false,
      "match_score": 1.0,
      "custom_data": {"mid": "0039MnYb0qxYhV"}
    }
  ],
  "latency_ms": 215.4,
  "provider_latencies_ms": {
    "QQMusic": 182.1,
    "Netease": 195.8,
    "Kugou": 214.9,
    "Lrclib": 160.3
  }
}
```

### 4. Get Lyrics (`POST /api/v1/lyrics`)

Supports two call modes:
- **Auto-Match Mode**: Pass `title` (required) plus optional `artist`, `album`, and `duration_ms` to search concurrently and return the highest-quality match.
- **Direct-ID Mode**: Pass both `source` and `source_id` (e.g., from `/api/v1/search`) to bypass search and fetch that candidate directly.

Auto-match request example:

```json
{
  "title": "晴天",
  "artist": "周杰伦",
  "album": "叶惠美",
  "duration_ms": 269000,
  "prefer_sources": ["QQMusic", "Netease", "Kugou", "Lrclib"],
  "mode": "word",
  "include_translation": true,
  "include_romaji": true,
  "force_refresh": false
}
```

Direct-ID request example:

```json
{
  "source": "QQMusic",
  "source_id": "97773",
  "title": "晴天",
  "artist": "周杰伦",
  "duration_ms": 269000,
  "mode": "word",
  "include_translation": true,
  "include_romaji": true
}
```

#### Request Parameters

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `title` | string | Conditional | `""` | Song title (required unless `source + source_id` is provided) |
| `artist` | string | No | `""` | Artist name (recommended to disambiguate covers and homonyms) |
| `album` | string | No | `""` | Album name |
| `duration_ms` | integer | No | `0` | Track duration in milliseconds (`0` disables duration penalty) |
| `position_ms` | integer | No | `0` | Current playback position in milliseconds (reserved compatibility field) |
| `prefer_sources` | string[] | No | All 4 sources | Allowed providers and tie-breaking priority order |
| `source` | string \| null | No | `null` | Target provider name for Direct-ID fetch (requires `source_id`) |
| `source_id` | string \| null | No | `null` | Provider song ID or Kugou song hash for Direct-ID fetch |
| `mode` | `"word"` \| `"line"` | No | `"word"` | `"word"` preserves `syllables`; `"line"` returns line-level timing only |
| `include_translation` | boolean | No | `true` | Include `lyrics.translation` when available |
| `include_romaji` | boolean | No | `true` | Include `lyrics.romaji` when available |
| `force_refresh` | boolean | No | `false` | Bypass local cache and re-fetch from upstream |

#### Response Example

```json
{
  "ok": true,
  "message": "matched",
  "match": {
    "title": "晴天",
    "artists": ["周杰伦"],
    "album": "叶惠美",
    "duration": 269000,
    "source": "QQMusic",
    "source_id": "97773",
    "match_score": 1.0
  },
  "lyrics": {
    "main": [
      {
        "start_time": 28500,
        "duration": 4200,
        "plain_text": "故事的小黄花",
        "phonetic_text": null,
        "syllables": [
          {"start_time": 28500, "duration": 600, "text": "故", "phonetic_text": null},
          {"start_time": 29100, "duration": 600, "text": "事", "phonetic_text": null},
          {"start_time": 29700, "duration": 600, "text": "的", "phonetic_text": null},
          {"start_time": 30300, "duration": 600, "text": "小", "phonetic_text": null},
          {"start_time": 30900, "duration": 600, "text": "黄", "phonetic_text": null},
          {"start_time": 31500, "duration": 1200, "text": "花", "phonetic_text": null}
        ]
      }
    ],
    "translation": [],
    "romaji": []
  },
  "instrumental": false,
  "latency_ms": 312.5,
  "provider_latencies_ms": {
    "QQMusic": 308.2,
    "Netease": 241.0,
    "Kugou": 276.4,
    "Lrclib": 189.7
  }
}
```

#### Response Fields & Lyrics Schema

| Field | Type | Description |
|---|---|---|
| `ok` | boolean | Request status (`true` for matched lyrics, instrumental tracks, or matched tracks without lyrics; `false` for `no_match` or `fetch_error`) |
| `message` | string | Status code: `matched`, `cached`, `instrumental`, `no_match`, `no_lyrics`, or `fetch_error` |
| `match` | MatchInfo \| null | Matched track summary and `match_score` |
| `lyrics` | LyricsData \| null | Object containing `main`, `translation`, and `romaji` `LyricLine[]` arrays (`null` when instrumental or unmatched) |
| `instrumental` | boolean | Whether the track is instrumental |
| `latency_ms` | number | End-to-end request latency in milliseconds |
| `provider_latencies_ms` | object | Per-provider network latency in milliseconds (`{}` on local cache hit) |
| `LyricLine.start_time` | integer | Line start time in milliseconds |
| `LyricLine.duration` | integer | Line duration in milliseconds |
| `LyricLine.plain_text` | string | Full line text |
| `LyricLine.phonetic_text` | string \| null | Line-level phonetic annotation (if available) |
| `LyricLine.syllables` | LyricSyllable[] | Word-by-word syllables (`start_time`, `duration`, `text`, `phonetic_text`) |

## Acknowledgments

Special thanks to [WXRIW/Lyricify-Lyrics-Helper](https://github.com/WXRIW/Lyricify-Lyrics-Helper), whose implementation served as a valuable reference for multi-platform lyric decryption, word-by-word timeline parsing, and track matching.

## Disclaimer

This project is intended solely for personal learning, lyric timing format research, and local client interoperability. It does not provide any public online service, contains no mechanism to bypass paid subscriptions or account authentication, and does not store or distribute any copyrighted music or lyric content. All lyric copyrights belong to the respective music platforms and original rights holders. Do not use this project for commercial purposes or large-scale automated scraping.

## License

Licensed under the [Apache License 2.0](LICENSE).
