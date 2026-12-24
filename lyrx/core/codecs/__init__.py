"""
Pure lyric codecs (decrypters and format parsers).
"""

from .aes import aes_ecb_decrypt, aes_ecb_encrypt, eapi_encrypt
from .des import triple_des_decrypt, triple_des_encrypt
from .krc import decrypt_krc, parse_krc
from .lrc import parse_lrc
from .qrc import (
    decode_qrc_or_plain_track,
    decrypt_qrc,
    extract_qrc_cdata,
    extract_qrc_xml_content,
    parse_qrc,
)
from .yrc import parse_yrc

__all__ = [
    "aes_ecb_encrypt",
    "aes_ecb_decrypt",
    "eapi_encrypt",
    "triple_des_decrypt",
    "triple_des_encrypt",
    "decrypt_krc",
    "parse_krc",
    "parse_lrc",
    "decrypt_qrc",
    "decode_qrc_or_plain_track",
    "extract_qrc_cdata",
    "extract_qrc_xml_content",
    "parse_qrc",
    "parse_yrc",
]
