# LyrX Server

多平台歌词聚合服务，支持 QQ音乐、酷狗、网易云音乐和 Lrclib 四大歌词源，提供逐字歌词、翻译和音译功能。

## ✨ 特性

- **多平台支持**：聚合 QQ音乐、酷狗、网易云、Lrclib 四大歌词源
- **逐字歌词**：支持 QRC、KRC、YRC 格式的逐字同步歌词
- **翻译与音译**：自动获取歌词翻译和罗马音/注音
- **智能匹配**：基于歌曲名、艺术家、时长等多维度自动匹配最佳歌词
- **缓存机制**：内置缓存，提高响应速度
- **RESTful API**：简洁的 HTTP API，易于集成

## 📦 安装

### 环境要求

- Python 3.10+
- pip

### 安装依赖

```bash
cd lyrx-server
pip install -r requirements.txt
```

### 启动服务

```bash
python run.py
```

服务默认运行在 `http://localhost:8000`

## 🔌 API 文档

### 基础信息

- **Base URL**: `http://localhost:8000`
- **Content-Type**: `application/json`

### 端点列表

| 端点 | 方法 | 描述 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/api/v1/lyrics` | POST | 获取歌词（主接口） |
| `/api/v1/search` | POST | 搜索歌曲 |
| `/api/v1/sources` | GET | 获取可用歌词源列表 |

---

### 1. 健康检查

检查服务是否正常运行。

**请求**
```
GET /health
```

**响应**
```json
{
  "status": "ok",
  "service": "lyrx-server"
}
```

---

### 2. 获取歌词（主接口）

根据歌曲元数据自动搜索并返回最佳匹配的歌词。

**请求**
```
POST /api/v1/lyrics
Content-Type: application/json
```

**请求体**
```json
{
  "title": "晴天",
  "artist": "周杰伦",
  "album": "叶惠美",
  "duration_ms": 269000,
  "force_refresh": false,
  "prefer_sources": ["QQMusic", "Netease", "Kugou", "Lrclib"]
}
```

| 字段 | 类型 | 必填 | 描述 |
|------|------|------|------|
| `title` | string | ✅ | 歌曲名称 |
| `artist` | string | ❌ | 艺术家名称 |
| `album` | string | ❌ | 专辑名称 |
| `duration_ms` | integer | ❌ | 歌曲时长（毫秒），用于提高匹配准确度 |
| `force_refresh` | boolean | ❌ | 是否强制刷新，忽略缓存（默认 false） |
| `prefer_sources` | string[] | ❌ | 歌词源优先级顺序 |

**成功响应**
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
    "match_score": 0.95
  },
  "lyrics": {
    "main": [
      {
        "start_time": 28500,
        "duration": 4200,
        "plain_text": "故事的小黄花",
        "syllables": [
          {"start_time": 28500, "duration": 600, "text": "故"},
          {"start_time": 29100, "duration": 600, "text": "事"},
          {"start_time": 29700, "duration": 600, "text": "的"},
          {"start_time": 30300, "duration": 600, "text": "小"},
          {"start_time": 30900, "duration": 600, "text": "黄"},
          {"start_time": 31500, "duration": 1200, "text": "花"}
        ]
      }
    ],
    "translation": [
      {
        "start_time": 28500,
        "duration": 4200,
        "plain_text": "The little yellow flower of the story"
      }
    ],
    "romaji": [
      {
        "start_time": 28500,
        "duration": 4200,
        "plain_text": "gù shì de xiǎo huáng huā"
      }
    ]
  },
  "instrumental": false
}
```

**响应字段说明**

| 字段 | 类型 | 描述 |
|------|------|------|
| `ok` | boolean | 请求是否成功 |
| `message` | string | 状态消息：`matched`/`no_match`/`no_lyrics`/`instrumental`/`cached` |
| `match` | object | 匹配到的歌曲信息 |
| `lyrics` | object | 歌词数据 |
| `instrumental` | boolean | 是否为纯音乐 |

**歌词数据结构**

| 字段 | 类型 | 描述 |
|------|------|------|
| `lyrics.main` | LyricLine[] | 主歌词行 |
| `lyrics.translation` | LyricLine[] | 翻译歌词行 |
| `lyrics.romaji` | LyricLine[] | 音译/罗马音歌词行 |

**LyricLine 结构**

| 字段 | 类型 | 描述 |
|------|------|------|
| `start_time` | integer | 开始时间（毫秒） |
| `duration` | integer | 持续时间（毫秒） |
| `plain_text` | string | 整行歌词文本 |
| `syllables` | Syllable[] | 逐字时间轴（如有） |

**Syllable 结构**

| 字段 | 类型 | 描述 |
|------|------|------|
| `start_time` | integer | 开始时间（毫秒） |
| `duration` | integer | 持续时间（毫秒） |
| `text` | string | 单个字/音节文本 |
| `phonetic_text` | string | 音标/注音（如有） |

---

### 3. 搜索歌曲

使用关键词在指定歌词源中搜索歌曲。

**请求**
```
POST /api/v1/search
Content-Type: application/json
```

**请求体**
```json
{
  "keyword": "周杰伦 晴天",
  "sources": ["QQMusic", "Netease"]
}
```

| 字段 | 类型 | 必填 | 描述 |
|------|------|------|------|
| `keyword` | string | ✅ | 搜索关键词 |
| `sources` | string[] | ❌ | 要搜索的歌词源列表（默认全部） |

**响应**
```json
{
  "ok": true,
  "results": [
    {
      "title": "晴天",
      "artists": ["周杰伦"],
      "artist_string": "周杰伦",
      "album": "叶惠美",
      "duration": 269000,
      "source": "QQMusic",
      "source_id": "97773",
      "has_word_by_word": true,
      "has_translation": false,
      "has_romaji": false,
      "match_score": 0.0
    }
  ]
}
```

---

### 4. 获取歌词源列表

**请求**
```
GET /api/v1/sources
```

**响应**
```json
{
  "sources": ["QQMusic", "Netease", "Kugou", "Lrclib"]
}
```

---

## 🎵 支持的歌词源

| 源 | 逐字歌词 | 翻译 | 音译/罗马字 | 备注 |
|----|---------|------|------------|------|
| QQMusic | ✅ | ✅ | ✅ | 中文歌曲资源丰富 |
| Kugou | ✅ | ✅ | ✅ | KRC格式，完整支持 |
| Netease | ✅ | ✅ | ✅ | YRC格式逐字 |
| Lrclib | ❌ | ❌ | ❌ | 英文歌曲资源丰富 |

## 🧪 测试

打开 `test_ui.html` 可使用网页界面测试 API。

## 📁 项目结构

```
lyrx-server/
├── run.py              # 启动入口
├── config.py           # 配置文件
├── requirements.txt    # 依赖列表
├── test_ui.html        # 测试界面
└── app/
    ├── api.py          # FastAPI 路由
    ├── lyric_service.py    # 歌词服务
    ├── search_service.py   # 搜索服务
    ├── match_helper.py     # 匹配算法
    ├── cache.py            # 缓存实现
    ├── models.py           # 数据模型
    ├── providers/          # 歌词源提供者
    │   ├── qq_provider.py
    │   ├── netease_provider.py
    │   ├── kugou_provider.py
    │   └── lrclib_provider.py
    ├── parsers/            # 歌词解析器
    │   ├── qrc_parser.py
    │   ├── krc_parser.py
    │   ├── yrc_parser.py
    │   └── lrc_parser.py
    ├── decrypters/         # 歌词解密器
    │   ├── qrc_decrypter.py
    │   ├── krc_decrypter.py
    │   └── netease_crypto.py
    └── crypto/             # 加密工具
        └── des_helper.py
```

## 📄 License

MIT
