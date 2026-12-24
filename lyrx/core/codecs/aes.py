"""
AES-128-ECB and Netease EAPI encryption codec.
"""

import hashlib
import json
from typing import Any, Dict

from Crypto.Cipher import AES

EAPI_KEY = b"e82ckenh8dichen8"


def _pkcs7_pad(data: bytes, block_size: int = 16) -> bytes:
    padding_len = block_size - (len(data) % block_size)
    return data + bytes([padding_len] * padding_len)


def _pkcs7_unpad(data: bytes) -> bytes:
    if not data:
        return data
    padding_len = data[-1]
    if padding_len > 16 or padding_len == 0:
        return data
    return data[:-padding_len]


def aes_ecb_encrypt(data: bytes, key: bytes) -> bytes:
    """Encrypt data with AES-128-ECB and PKCS7 padding."""
    if len(key) != 16:
        raise ValueError(f"AES-128 key must be 16 bytes, got {len(key)}")
    cipher = AES.new(key, AES.MODE_ECB)
    return cipher.encrypt(_pkcs7_pad(data))


def aes_ecb_decrypt(data: bytes, key: bytes) -> bytes:
    """Decrypt data with AES-128-ECB and remove PKCS7 padding."""
    if len(key) != 16:
        raise ValueError(f"AES-128 key must be 16 bytes, got {len(key)}")
    cipher = AES.new(key, AES.MODE_ECB)
    return _pkcs7_unpad(cipher.decrypt(data))


def eapi_encrypt(url: str, data: Dict[str, Any]) -> bytes:
    """Encrypt request payload for Netease EAPI endpoints."""
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    message = f"nobody{url}use{text}md5forencrypt"
    digest = hashlib.md5(message.encode("utf-8")).hexdigest()
    payload = f"{url}-36cd479b6b5-{text}-36cd479b6b5-{digest}"
    encrypted = aes_ecb_encrypt(payload.encode("utf-8"), EAPI_KEY)
    return b"params=" + encrypted.hex().upper().encode("ascii")
