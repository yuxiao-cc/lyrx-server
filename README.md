# LyrX Server

简体中文 | [English](README.en.md)

多平台歌词聚合 Python 库与本地 HTTP 服务，支持 **QQ音乐**、**网易云音乐**、**酷狗音乐** 和 **Lrclib** 四大歌词源，提供逐字时间轴、逐行歌词、多语种翻译与罗马音/粤拼注音获取能力。

既可以作为零 Web 框架依赖的纯异步 Python 库 `lyrx` 直接在代码中调用，也可以启动本地 HTTP 服务供桌面客户端跨进程调用。

## 支持能力

- **四源并发检索与择优**：并发请求所选平台，结合歌曲信息匹配度与实际歌词轨道完整度自动择优（避免纯逐行结果抢占逐字歌词）。
- **逐字与多轨统一解析**：原生解码 QRC、YRC、KRC 逐字歌词与标准 LRC 逐行歌词，统一输出毫秒级主歌词（`main`）、翻译（`translation`）与音译/罗马音（`romaji`）。
- **自动匹配 + 候选直取**：支持按歌名/歌手/专辑/时长自动匹配最佳歌词，也支持先按关键词搜索候选列表，再通过 `source + source_id` 直接拉取指定条目。
- **按需视图裁剪**：支持通过 `mode`（`"word"` 逐字 / `"line"` 逐行）、`include_translation`、`include_romaji` 控制输出轨道，无需重复请求上游。
- **版本区分与纯音乐识别**：支持 `Live`、`Remix`、`Inst.`、`Ver.` 等版本标签对称校验、同名翻唱过滤，并自动标记伴奏/纯音乐曲目（`instrumental: true`）。
- **本地持久化缓存与耗时统计**：内置内存 `TTLCache` + 本地 `SQLite`（`.lyrx_cache.db`）缓存，重启进程后依然有效；接口响应附带总耗时 `latency_ms` 与各源独立耗时 `provider_latencies_ms`。

### 支持的歌词源

| 歌词源 | 原生格式 | 逐字时间轴 | 翻译 | 音译/罗马音 | 说明 |
|---|---|---|---|---|---|
| `QQMusic` | QRC / LRC | 支持 | 支持 | 支持 | 华语、日语、韩语曲库及罗马音/粤拼覆盖全面 |
| `Netease` | YRC / LRC | 支持 | 支持 | 支持 | YRC 逐字、中文翻译与日语罗马音稳定 |
| `Kugou` | KRC | 支持 | 支持 | 支持 | KRC 内嵌逐字、翻译与音译三轨数据 |
| `Lrclib` | LRC | 不支持 | 不支持 | 不支持 | 开源歌词库，欧美曲目及纯音乐标记覆盖良好 |

## 安装与启动

### 环境要求

- Python 3.10+

### 安装

```bash
cd lyrx-server
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 方式一：安装完整依赖（核心库 + 本地 HTTP 服务）
pip install -r requirements.txt

# 方式二：仅安装纯 Python 歌词库（不引入 FastAPI / Uvicorn）
pip install .
```

### 启动本地 HTTP 服务

```bash
python run.py
```

若通过 `pip install ".[server]"` 安装，也可直接执行命令行 `lyrx-server`。服务默认监听 `http://127.0.0.1:8000`：

- **内置网页测试面板**：`http://127.0.0.1:8000/`
- **OpenAPI 接口文档**：`http://127.0.0.1:8000/docs`
- **健康检查**：`http://127.0.0.1:8000/health`

### 内置网页测试面板（Test UI）

启动本地服务后，浏览器直接打开 `http://127.0.0.1:8000/` 即可进入内置网页测试界面；也可以直接在本地用浏览器打开仓库根目录的 `test_ui.html` 文件，在页面右上角填入服务地址（默认 `http://127.0.0.1:8000`）并点击 **检查** 验证服务连接。

测试面板包含两个功能页：
1. **搜索歌曲 (`/api/v1/search`)**：输入关键词并勾选目标源并发搜索，查看候选歌曲的时长、匹配度及各源响应耗时；点击任意结果右侧的 **加载歌词** 即可通过 `source + source_id` 直取该条目歌词。
2. **获取歌词 (`/api/v1/lyrics`)**：填写歌曲名称（必填）及歌手、专辑、时长等可选信息，切换 `逐字 (word)` / `逐行 (line)`、翻译、音译与强制刷新开关，左侧查看命中曲目与各源耗时，右侧预览多轨歌词时间轴或切换查看 **原始 JSON**。

### 启动参数与环境变量

| CLI 参数 | 环境变量 | 默认值 | 说明 |
|---|---|---|---|
| `--host` | `LYRX_HOST` | `127.0.0.1` | 监听地址（局域网访问可传 `--host 0.0.0.0`） |
| `--port` | `LYRX_PORT` | `8000` | 监听端口 |
| `--reload` | `LYRX_DEBUG` | `false` | 开启热重载 |
| `--cache-db` | `LYRX_CACHE_DB_PATH` | `.lyrx_cache.db` | 本地 SQLite 缓存路径（设为空字符串则禁用落盘） |
| `--no-disk-cache` | 无 | `false` | 禁用 SQLite 持久化，仅使用内存缓存 |
| 无 | `LYRX_TIMEOUT` | `10.0` | 单次上游请求超时时间（秒） |
| 无 | `LYRX_MATCH_THRESHOLD` | `0.60` | 自动匹配最低分数阈值（`0.0` ~ `1.0`） |
| 无 | `LYRX_DEFAULT_SOURCES` | `QQMusic,Netease,Kugou,Lrclib` | 默认歌词源列表（英文逗号分隔） |
| 无 | `LYRX_CACHE_TTL` | `604800` | 缓存有效期（秒，默认 7 天） |
| 无 | `LYRX_CACHE_MAX_SIZE` | `2000` | 内存缓存最大条目数 |

## Python 调用方式

不启动 HTTP 服务时，可直接在异步 Python 代码中调用 `LyrxClient`：

```python
import asyncio
from lyrx import LyrxClient, LyrxSettings


async def main() -> None:
    settings = LyrxSettings(cache_db_path=".lyrx_cache.db")
    async with LyrxClient(settings) as client:
        # 1. 按歌曲元数据自动匹配最佳歌词
        result = await client.get_lyrics(
            title="晴天",
            artist="周杰伦",
            album="叶惠美",
            duration_ms=269000,
            prefer_sources=["QQMusic", "Netease", "Kugou", "Lrclib"],
            mode="word",               # "word" 保留逐字 syllables，"line" 仅保留整行时间轴
            include_translation=True,
            include_romaji=True,
            force_refresh=False,
        )
        if result.ok and result.lyrics:
            print(f"命中: {result.match.source} ({result.match.match_score}), 耗时: {result.latency_ms} ms")
            print(f"主歌词行数: {len(result.lyrics.main)}")

        # 2. 按关键词并发搜索候选歌曲
        candidates = await client.search("周杰伦 晴天", sources=["QQMusic", "Netease"])
        for item in candidates[:3]:
            print(item.source, item.source_id, item.title, item.artist_string, item.match_score)

        # 3. 按 (source, source_id) 直接拉取指定候选歌词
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
            print("直取结果:", direct.message)


asyncio.run(main())
```

## HTTP API 调用说明

- **Base URL**: `http://127.0.0.1:8000`
- **Content-Type**: `application/json`

### 接口列表

| 端点 | 方法 | 描述 |
|---|---|---|
| `/` | GET | 内置网页测试面板（`test_ui.html`） |
| `/health` | GET | 健康检查 |
| `/api/v1/sources` | GET | 获取可用歌词源列表 |
| `/api/v1/search` | POST | 按关键词并发搜索歌曲 |
| `/api/v1/lyrics` | POST | 自动匹配最佳歌词，或按 `source + source_id` 直取歌词 |

### 1. 健康检查 (`GET /health`)

响应：

```json
{
  "status": "ok",
  "service": "lyrx-server"
}
```

### 2. 获取可用歌词源 (`GET /api/v1/sources`)

响应：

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

### 3. 搜索歌曲 (`POST /api/v1/search`)

使用关键词并发搜索指定歌词源，结果按 `match_score` 降序排列，每条结果均携带可直接传给 `/api/v1/lyrics` 的 `source` 与 `source_id`。

请求体：

```json
{
  "keyword": "周杰伦 晴天",
  "sources": ["QQMusic", "Netease", "Kugou", "Lrclib"]
}
```

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `keyword` | string | 是 | 无 | 搜索关键词（歌名，或 `歌手 歌名`） |
| `sources` | string[] | 否 | 全部 4 个源 | 要检索的歌词源列表 |

响应示例：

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

### 4. 获取歌词 (`POST /api/v1/lyrics`)

支持两种调用方式：
- **自动匹配模式**：提供 `title`（必填）及可选的 `artist`、`album`、`duration_ms`，服务并发检索后自动挑选最优歌词。
- **候选直取模式**：同时提供 `source` 和 `source_id`（例如取自 `/api/v1/search` 返回项），跳过搜索直接获取该曲目歌词。

自动匹配请求示例：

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

指定候选直取请求示例：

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

#### 请求参数

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `title` | string | 条件必填 | `""` | 歌曲名称（未提供 `source + source_id` 时必填） |
| `artist` | string | 否 | `""` | 歌手名称（建议提供，用于过滤同名异曲与翻唱） |
| `album` | string | 否 | `""` | 专辑名称 |
| `duration_ms` | integer | 否 | `0` | 歌曲时长（毫秒，`0` 表示不限制时长） |
| `position_ms` | integer | 否 | `0` | 当前播放位置（毫秒，兼容保留字段） |
| `prefer_sources` | string[] | 否 | 全部 4 个源 | 允许参与检索的歌词源及同分时的优先级 |
| `source` | string \| null | 否 | `null` | 直取模式的目标平台名（需与 `source_id` 同时传入） |
| `source_id` | string \| null | 否 | `null` | 直取模式的平台歌曲 ID 或酷狗歌曲 Hash |
| `mode` | `"word"` \| `"line"` | 否 | `"word"` | `"word"` 返回逐字 `syllables`，`"line"` 仅返回整行时间轴 |
| `include_translation` | boolean | 否 | `true` | 是否返回翻译轨道 `lyrics.translation` |
| `include_romaji` | boolean | 否 | `true` | 是否返回音译/罗马音轨道 `lyrics.romaji` |
| `force_refresh` | boolean | 否 | `false` | 是否跳过本地缓存强制刷新 |

#### 响应示例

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

#### 响应字段与歌词结构

| 字段 | 类型 | 说明 |
|---|---|---|
| `ok` | boolean | 请求是否成功（命中歌词、纯音乐或曲目暂无歌词时为 `true`，未匹配到曲目或直取异常时为 `false`） |
| `message` | string | 状态值：`matched`（新命中）、`cached`（命中缓存）、`instrumental`（纯音乐）、`no_match`（无匹配）、`no_lyrics`（曲目无歌词）、`fetch_error`（直取失败） |
| `match` | MatchInfo \| null | 命中的歌曲信息与 `match_score` |
| `lyrics` | LyricsData \| null | 包含 `main`、`translation`、`romaji` 三个 `LyricLine[]` 数组（纯音乐或未命中时为 `null`） |
| `instrumental` | boolean | 是否为纯音乐 / 伴奏 |
| `latency_ms` | number | 本次请求总耗时（毫秒） |
| `provider_latencies_ms` | object | 各歌词源网络耗时明细（毫秒；命中本地缓存时为 `{}`） |
| `LyricLine.start_time` | integer | 歌词行起始时间（毫秒） |
| `LyricLine.duration` | integer | 歌词行持续时间（毫秒） |
| `LyricLine.plain_text` | string | 整行歌词文本 |
| `LyricLine.phonetic_text` | string \| null | 整行注音文本（如有） |
| `LyricLine.syllables` | LyricSyllable[] | 逐字时间轴列表，每项含 `start_time`、`duration`、`text`、`phonetic_text` |

## 致谢与参考

本项目在多平台歌词解密、逐字时间轴解析与曲目匹配设计上参考了 [WXRIW/Lyricify-Lyrics-Helper](https://github.com/WXRIW/Lyricify-Lyrics-Helper) 的实现，特此致谢。

## 免责声明

本项目仅用于个人学习、歌词时间轴格式研究与本地客户端互操作，不提供任何公网在线服务，不包含任何绕过平台付费或账号鉴权的机制，也不存储或分发任何受版权保护的音乐及歌词内容。所有歌词数据的著作权均归各音乐平台及原权利人所有，请勿将本项目用于任何商业用途或大规模自动化抓取。

## 开源协议

本项目基于 [Apache License 2.0](LICENSE) 协议开源。
