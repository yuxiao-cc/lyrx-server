"""
Offline deterministic test fixtures for LyrX codecs, normalizer, and matcher.
"""

import base64
import json
import zlib


QRC_QQ_KEY = b"!@#)(*$%123ZXC!@!@#)(NHL"
KRC_XOR_KEY = bytes([
    0x40, 0x47, 0x61, 0x77, 0x5E, 0x32, 0x74, 0x47,
    0x51, 0x36, 0x31, 0x2D, 0xCE, 0xD2, 0x6E, 0x69,
])


SAMPLE_QRC_MAIN = (
    "[ti:晴天]\n"
    "[ar:周杰伦]\n"
    "[28500,3600]故(28500,600)事(29100,600)的(29700,600)小(30300,600)黄(30900,600)花(31500,600)\n"
    "[32100,4000]从(32100,800)出(32900,800)生(33700,800)那(34500,800)年(35300,800)就(36100,0)\n"
)

SAMPLE_QRC_TRANS = (
    "[00:28.50]The little yellow flower of the story\n"
    "[00:32.10]Ever since the year it was born\n"
)

SAMPLE_QRC_ROMAJI = (
    "[28500,3600]gu (28500,600)shi (29100,600)de (29700,600)xiao (30300,600)huang (30900,600)hua(31500,600)\n"
    "[32100,4000]cong (32100,800)chu (32900,800)sheng (33700,800)na (34500,800)nian(35300,800)\n"
)

SAMPLE_QRC_INSTRUMENTAL = "[00:00.00]此歌曲为没有填词的纯音乐，请您欣赏\n"


def make_qrc_xml(lyric_content: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        f'<QrcInfos><LyricInfo LyricCount="1"><Lyric_1 LyricType="1" LyricContent="{lyric_content}"/></LyricInfo></QrcInfos>'
    )


def make_qrc_zlib_hex(xml_text: str, with_bom: bool = True) -> str:
    """Encode QRC using new format (pure Zlib starting with 78 9c)."""
    raw = (b"\xef\xbb\xbf" if with_bom else b"") + xml_text.encode("utf-8")
    return zlib.compress(raw).hex().upper()


def make_qrc_3des_hex(xml_text: str, encrypt_fn) -> str:
    """Encode QRC using legacy format (3DES-ECB + Zlib)."""
    compressed = zlib.compress(b"\xef\xbb\xbf" + xml_text.encode("utf-8"))
    encrypted = encrypt_fn(compressed, QRC_QQ_KEY)
    return encrypted.hex().upper()


def make_krc_text() -> str:
    lang_payload = {
        "content": [
            {
                "type": 0,
                "lyricContent": [
                    ["yu", "me", "na", "ra", "ba"],
                    ["do", "re", "ho", "do"],
                ],
            },
            {
                "type": 1,
                "lyricContent": [
                    ["如果这一切都是梦境"],
                    ["该有多好呢"],
                ],
            },
        ],
        "version": 1,
    }
    lang_b64 = base64.b64encode(json.dumps(lang_payload, ensure_ascii=False).encode("utf-8")).decode("ascii")
    return (
        "[ti:Lemon]\n"
        "[ar:米津玄師]\n"
        f"[language:{lang_b64}]\n"
        "[1000,2500]<0,500,0>夢<500,500,0>な<1000,500,0>ら<1500,500,0>ば<2000,500,0>さ\n"
        "[4000,2000]<0,500,0>ど<500,500,0>れ<1000,500,0>ほ<1500,500,0>ど\n"
    )


def make_krc_encrypted_b64(krc_text: str) -> str:
    """Encode KRC: prepend BOM char, zlib compress, XOR with 16-byte key, prepend 4-byte magic, base64."""
    payload = ("\ufeff" + krc_text).encode("utf-8")
    compressed = zlib.compress(payload)
    xored = bytes(b ^ KRC_XOR_KEY[i % len(KRC_XOR_KEY)] for i, b in enumerate(compressed))
    return base64.b64encode(b"krc1" + xored).decode("ascii")


SAMPLE_YRC_TEXT = (
    '{"t":0,"c":[{"tx":"作词: "},{"tx":"薛之谦"}]}\n'
    "[12000,3200](12000,800,0)简(12800,800,0)单(13600,800,0)点(14400,800,0)吧\n"
    "[16000,3000](16000,1000,0)说(17000,1000,0)话(18000,1000,0)的\n"
)

SAMPLE_LRC_MULTI_TS = (
    "[ti:Test Song]\n"
    "[00:05.00]Intro line\n"
    "[00:10.50][01:20.250]Repeated chorus line\n"
    "[00:15.00]Verse line\n"
)
