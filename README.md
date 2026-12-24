# LyrX Server

本地优先（Local-First）的多平台歌词聚合 Python 库与轻量 HTTP 服务。聚合 **QQ音乐**、**网易云音乐**、**酷狗音乐** 和 **Lrclib** 四大歌词源，支持逐字时间轴（QRC / KRC / YRC）、逐行歌词（LRC）、多语种翻译与罗马音/粤拼注音解析。

v2.0 采用 **Library-First** 分层架构：核心包 `lyrx` 为零 Web 框架依赖的纯异步 Python 库，可直接嵌入脚本或应用；外层 `lyrx_server` 为轻量级本地 FastAPI 服务外壳，提供与 v1 兼容并扩展的 RESTful 接口及本地调试面板。

## 核心特性

- **多平台并发聚合**：并发检索 QQMusic、Netease、Kugou、Lrclib 四大歌词源，等待所选源全部返回后综合匹配得分与实际轨道完整度择优，避免纯逐行结果抢占逐字歌词。
- **逐字与多轨解析**：内置 QRC（TripleDES + zlib）、KRC（异或 + zlib）、YRC 与标准 LRC 解码器，统一输出毫秒级主歌词（`main`）、翻译（`translation`）与音译/罗马音（`romaji`）结构。
- **双形态调用**：既可直接 `import lyrx` 作为纯异步 Python SDK 调用，也可启动本地 HTTP 服务供桌面歌词客户端（如 C++ 端 LyrX）跨进程访问。
- **按需视图裁剪**：支持 `mode`（`"word"` 逐字 / `"line"` 逐行）、`include_translation` 与 `include_romaji` 开关；底层优先缓存完整逐字多轨数据，切换视图时无需重复请求上游。
- **候选直取（Direct-ID）**：搜索接口统一返回各平台规范 `source_id`（含酷狗歌曲 Hash），支持通过 `source` + `source_id` 跳过搜索阶段，直接拉取指定候选条目的歌词。
- **多维度匹配与防误配**：支持简繁归一、常见拉丁变音折叠、复合艺名拆分、版本标签对称校验（如 `Live`、`Remix`、`Inst.`、`Twin Ver.` 等）、未标注野翻唱过滤及纯音乐识别。
- **本地双层缓存与请求合并**：内置内存 `TTLCache` + 本地 `SQLite`（`.lyrx_cache.db`）持久化双层缓存与 Singleflight 并发请求合并，进程重启后缓存依然有效，无需外部 Redis。
- **透明耗时统计**：搜索与歌词接口均返回端到端总耗时 `latency_ms` 以及各上游平台独立耗时 `provider_latencies_ms`。

## 安装与快速启动

### 环境要求

- Python 3.10+

### 安装方式

安装完整运行环境（核心库 + 本地 HTTP 服务）：

```bash
cd lyrx-server
pip install -r requirements.txt
```

或通过 `pyproject.toml` 按需安装：

```bash
# 仅安装纯 Python 核心库 lyrx（不引入 FastAPI / Uvicorn）
pip install .

# 安装核心库 + 本地 HTTP 服务与 CLI
pip install ".[server]"

# 安装开发与离线测试依赖
pip install -e ".[server,dev]"
```

### 启动本地服务

```bash
python run.py
```

若通过 `pip install ".[server]"` 安装，也可直接运行命令行入口：

```bash
lyrx-server --host 127.0.0.1 --port 8000
```

启动后默认监听 `http://127.0.0.1:8000`：

- **本地调试面板**：`http://127.0.0.1:8000/`（支持关键词搜索、候选一键直取、参数开关验证与原始 JSON 查看）
- **交互式 API 文档**：`http://127.0.0.1:8000/docs`
- **健康检查**：`http://127.0.0.1:8000/health`

### CLI 参数与环境变量

| CLI 参数 | 环境变量 | 默认值 | 说明 |
|---|---|---|---|
| `--host` | `LYRX_HOST` | `127.0.0.1` | 监听地址（局域网共享可设为 `0.0.0.0`） |
| `--port` | `LYRX_PORT` | `8000` | 监听端口 |
| `--reload` | `LYRX_DEBUG` | `false` | 开启开发热重载 |
| `--cache-db` | `LYRX_CACHE_DB_PATH` | `.lyrx_cache.db` | 本地 SQLite 缓存文件路径（设为空字符串则禁用落盘） |
| `--no-disk-cache` | 无 | `false` | 禁用 SQLite 持久化，仅使用内存 `TTLCache` |
| 无 | `LYRX_TIMEOUT` | `10.0` | 单次上游 HTTP 请求超时时间（秒） |
| 无 | `LYRX_MATCH_THRESHOLD` | `0.60` | 自动匹配最低分数阈值（`0.0` ~ `1.0`） |
| 无 | `LYRX_DEFAULT_SOURCES` | `QQMusic,Netease,Kugou,Lrclib` | 默认歌词源列表（英文逗号分隔） |
| 无 | `LYRX_CACHE_TTL` | `604800` | 缓存有效期（秒，默认 7 天） |
| 无 | `LYRX_CACHE_MAX_SIZE` | `2000` | 内存缓存最大条目数 |
| 无 | `LYRX_USER_AGENT` | `LyrX/2.0 (Python)` | 请求上游开放接口时的自定义 User-Agent |

## Python SDK 用法

不启动 HTTP 服务时，可直接在异步 Python 代码中使用 `LyrxClient`：

```python
import asyncio
from lyrx import LyrxClient, LyrxSettings


async def main() -> None:
    settings = LyrxSettings(cache_db_path=".lyrx_cache.db")
    async with LyrxClient(settings) as client:
        # 1. 按歌曲元数据自动匹配最佳逐字歌词
        result = await client.get_lyrics(
            title="晴天",
            artist="周杰伦",
            album="叶惠美",
            duration_ms=269000,
            mode="word",               # "word" 保留逐字 syllables，"line" 仅输出逐行文本
            include_translation=True,
            include_romaji=True,
        )
        if result.ok and result.lyrics:
            print(f"命中平台: {result.match.source} (score={result.match.match_score})")
            print(f"主歌词行数: {len(result.lyrics.main)}, 耗时: {result.latency_ms} ms")

        # 2. 关键词并发搜索
        candidates = await client.search("周杰伦 晴天", sources=["QQMusic", "Netease"])
        for item in candidates[:3]:
            print(item.source, item.source_id, item.title, item.artist_string, item.match_score)

        # 3. 通过搜索得到的 (source, source_id) 直接拉取指定候选歌词
        if candidates:
            picked = candidates[0]
            direct = await client.get_lyrics_by_id(
                source=picked.source,
                source_id=picked.source_id,
                title=picked.title,
                artist=picked.artist_string,
                duration_ms=picked.duration,
            )
            print("直取状态:", direct.message)


asyncio.run(main())
```

## HTTP API 文档

- **Base URL**: `http://127.0.0.1:8000`
- **Content-Type**: `application/json`

### 端点总览

| 端点 | 方法 | 描述 |
|---|---|---|
| `/` | GET | 本地开发者调试面板（`test_ui.html`） |
| `/health` | GET | 服务健康检查 |
| `/api/v1/sources` | GET | 获取已注册的歌词源列表及描述 |
| `/api/v1/search` | POST | 按关键词并发搜索歌曲候选列表 |
| `/api/v1/lyrics` | POST | 自动匹配最佳歌词，或按 `source + source_id` 直取指定歌词 |

### 1. 健康检查

```http
GET /health
```

响应示例：

```json
{
  "status": "ok",
  "service": "lyrx-server"
}
```

### 2. 获取可用歌词源列表

```http
GET /api/v1/sources
```

响应示例：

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

### 3. 搜索歌曲

使用关键词在指定歌词源中并发搜索候选歌曲，结果按关键词相关度 `match_score` 降序排列。所有平台均返回可直接用于 `/api/v1/lyrics` 直取的 `source_id`。

```http
POST /api/v1/search
Content-Type: application/json
```

请求体示例：

```json
{
  "keyword": "周杰伦 晴天",
  "sources": ["QQMusic", "Netease", "Kugou", "Lrclib"]
}
```

| 字段 | 类型 | 必填 | 默认值 | 描述 |
|---|---|---|---|---|
| `keyword` | string | 是 | 无 | 搜索关键词（如歌名，或 `歌手 歌名`） |
| `sources` | string[] | 否 | 全部 4 个源 | 指定参与并发搜索的歌词源列表 |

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

### 4. 获取歌词（主接口）

支持两种工作模式：
1. **元数据自动匹配**：传入 `title`（必填）以及可选的 `artist`、`album`、`duration_ms`，并发检索 `prefer_sources` 后自动返回最优匹配歌词。
2. **指定候选直取**：同时传入 `source` 与 `source_id`（例如来自 `/api/v1/search` 的搜索结果），直接跳过搜索拉取该条目歌词。

```http
POST /api/v1/lyrics
Content-Type: application/json
```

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

#### 请求字段说明

| 字段 | 类型 | 必填 | 默认值 | 描述 |
|---|---|---|---|---|
| `title` | string | 条件必填 | `""` | 歌曲名称（未提供 `source + source_id` 时必填） |
| `artist` | string | 否 | `""` | 艺术家名称（建议填写以过滤同名翻唱与异曲） |
| `album` | string | 否 | `""` | 专辑名称 |
| `duration_ms` | integer | 否 | `0` | 歌曲时长（毫秒，`0` 表示不限制时长，提供后可显著区分电台版/现场版） |
| `position_ms` | integer | 否 | `0` | 当前播放进度（毫秒，预留兼容字段） |
| `prefer_sources` | string[] | 否 | 全部 4 个源 | 允许参与检索的歌词源及同分平局时的优先级顺序 |
| `source` | string \| null | 否 | `null` | 直取模式下的目标平台名称（需与 `source_id` 同时提供） |
| `source_id` | string \| null | 否 | `null` | 直取模式下的平台歌曲 ID 或酷狗歌曲 Hash |
| `mode` | `"word"` \| `"line"` | 否 | `"word"` | `"word"` 返回逐字 `syllables`；`"line"` 清空 `syllables` 仅保留整行时间轴 |
| `include_translation` | boolean | 否 | `true` | 是否在响应中包含翻译轨道 `lyrics.translation` |
| `include_romaji` | boolean | 否 | `true` | 是否在响应中包含音译/罗马音轨道 `lyrics.romaji` |
| `force_refresh` | boolean | 否 | `false` | 是否忽略本地缓存强制重新请求上游 |

#### 成功响应示例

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

#### 响应顶层字段

| 字段 | 类型 | 描述 |
|---|---|---|
| `ok` | boolean | 请求处理是否成功（纯音乐或无歌词但匹配到曲目时亦为 `true`，未命中曲目或上游拉取失败为 `false`） |
| `message` | string | 状态标识：`matched`（命中新歌词）、`cached`（命中本地缓存）、`instrumental`（纯音乐）、`no_match`（未匹配到曲目）、`no_lyrics`（曲目暂无歌词）、`fetch_error`（直取上游异常） |
| `match` | MatchInfo \| null | 命中的目标歌曲元数据与匹配分 |
| `lyrics` | LyricsData \| null | 多轨歌词数据（纯音乐或未命中时为 `null`） |
| `instrumental` | boolean | 是否识别为纯音乐 / 伴奏曲目 |
| `latency_ms` | number | 本次请求端到端总耗时（毫秒） |
| `provider_latencies_ms` | object | 各上游歌词源网络耗时明细（毫秒；命中本地缓存时为空对象 `{}`） |

#### 歌词数据结构（`LyricsData` / `LyricLine` / `LyricSyllable`）

| 层级与字段 | 类型 | 描述 |
|---|---|---|
| `lyrics.main` | LyricLine[] | 主歌词行列表 |
| `lyrics.translation` | LyricLine[] | 翻译歌词行列表（`include_translation=false` 时为空数组） |
| `lyrics.romaji` | LyricLine[] | 罗马音/粤拼注音行列表（`include_romaji=false` 时为空数组） |
| `LyricLine.start_time` | integer | 当前行起始时间（毫秒） |
| `LyricLine.duration` | integer | 当前行持续时间（毫秒） |
| `LyricLine.plain_text` | string | 当前行完整文本 |
| `LyricLine.phonetic_text` | string \| null | 整行注音文本（如有） |
| `LyricLine.syllables` | LyricSyllable[] | 逐字时间轴列表（仅逐字源且 `mode="word"` 时非空） |
| `LyricSyllable.start_time` | integer | 单字/音节绝对起始时间（毫秒） |
| `LyricSyllable.duration` | integer | 单字/音节持续时间（毫秒） |
| `LyricSyllable.text` | string | 单字/音节文本 |
| `LyricSyllable.phonetic_text` | string \| null | 单字/音节注音（如有） |

## 支持的歌词源

| 歌词源 | 原生格式 | 逐字时间轴 | 翻译 | 音译/罗马音 | 特点说明 |
|---|---|---|---|---|---|
| `QQMusic` | QRC / LRC | 支持 | 支持 | 支持 | 华语、日语、韩语曲库及罗马音/粤拼覆盖全面 |
| `Netease` | YRC / LRC | 支持 | 支持 | 支持 | YRC 逐字、中文翻译与日语罗马音质量稳定 |
| `Kugou` | KRC | 支持 | 支持 | 支持 | KRC 内嵌逐字、翻译与音译三轨 JSON 数据 |
| `Lrclib` | LRC | 不支持 | 不支持 | 不支持 | 开源歌词库，欧美曲目及纯音乐标记（`instrumental`）覆盖良好 |

## 架构与项目结构

项目内部遵循严格的单向分层依赖（`L0 -> L1 -> L2 -> L3`），底层 `lyrx/core` 由单元测试通过 AST 静态检查保证零网络与零框架依赖：

```text
lyrx-server/
├── pyproject.toml                  # 包构建配置（支持 pip install . 与 .[server]）
├── requirements.txt                # 完整本地服务依赖清单
├── run.py                          # 本地快速启动入口
├── test_ui.html                    # 本地开发者调试面板（GET /）
├── lyrx/                           # 纯异步 Python 核心库（零 FastAPI 依赖）
│   ├── __init__.py                 # 公共导出接口
│   ├── settings.py                 # L2 运行时配置与 LYRX_* 环境变量解析
│   ├── cache.py                    # L2 内存 TTLCache + SQLite 本地双层缓存
│   ├── client.py                   # L2 LyrxClient 并发编排、择优、直取与 Singleflight
│   ├── exceptions.py               # 领域异常类型定义
│   ├── core/                       # L0 纯算法与数据契约层（零 I/O）
│   │   ├── models.py               # Pydantic v2 核心模型
│   │   ├── matcher.py              # 多语种归一化、版本对称惩罚与关键词评分
│   │   ├── normalizer.py           # 多源歌词统一组装、纯音乐检测与视图投影
│   │   └── codecs/                 # 歌词解密与解析器（aes / des / qrc / krc / yrc / lrc）
│   └── providers/                  # L1 平台异步 HTTP 适配器（qq / netease / kugou / lrclib）
├── lyrx_server/                    # L3 轻量本地 HTTP 服务外壳
│   ├── app.py                      # FastAPI 应用工厂与路由挂载
│   ├── cli.py                      # lyrx-server 命令行参数解析
│   └── schemas.py                  # HTTP 请求与响应 Schema
├── tests/                          # 离线确定性单元测试套件
│   ├── fixtures/samples.py         # 合成加密样本（QRC / KRC / YRC / LRC）
│   ├── test_phase0_contract.py     # API Schema 契约测试
│   ├── test_phase1_core.py         # 编解码器、匹配器与 L0 零 I/O AST 守卫测试
│   ├── test_phase2_providers.py    # Mock Transport 下的各平台协议与异常处理测试
│   ├── test_phase3_client.py       # 并发择优、双层缓存持久化与 Singleflight 测试
│   ├── test_phase4_server.py       # FastAPI 端点与 Direct-ID 直取集成测试
│   └── test_phase5_optimizations.py# 复杂版本标签、多语种边界与视图裁剪回归测试
└── scripts/                        # 在线真实曲库回归与延迟基准脚本
    ├── benchmark_lyrics.py         # 基础代表性曲目四源延迟与覆盖率测试
    ├── benchmark_hard14.py         # 14 首跨语种/版本易混曲目在线对抗测试
    ├── benchmark_edge_and_inst.py  # 纯音乐、罕见符号歌名与同名野翻唱边界测试
    └── benchmark_final_regression.py # 26 首全量曲目端到端回归套件
```

## 测试与回归验证

运行离线单元测试（无需联网，默认覆盖全部 37 项编解码、匹配评分、缓存与接口契约测试）：

```bash
pytest -q
```

运行在线真实曲库全量回归测试（需联网访问四大上游歌词源）：

```bash
python scripts/benchmark_final_regression.py
```

## License

MIT
