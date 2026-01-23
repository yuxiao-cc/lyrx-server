"""
Netease Music EAPI Encryption
Ported from the original C++ netease_crypto.cpp implementation.

The EAPI encryption format:
1. Create message: "nobody{url}use{data_json}md5forencrypt"
2. Calculate MD5 digest of message
3. Create data_to_encrypt: "{url}-36cd479b6b5-{data_json}-36cd479b6b5-{digest}"
4. Encrypt with AES-128-ECB using key "e82ckenh8dichen8"
5. Return "params=" + hex(encrypted).upper()
"""

import json
import hashlib
from typing import Dict, Any

from .aes_helper import aes_ecb_encrypt


# Netease EAPI encryption key
EAPI_KEY = b"e82ckenh8dichen8"


def eapi_encrypt(url: str, data: Dict[str, Any]) -> bytes:
    """
    Encrypt request data for Netease EAPI.
    
    Args:
        url: The EAPI URL path (e.g., "/api/song/lyric/v1")
        data: The request data dictionary
    
    Returns:
        Encrypted request body as bytes in format "params=HEXDATA"
    """
    # Convert data to JSON string
    text = json.dumps(data, separators=(',', ':'), ensure_ascii=False)
    
    # Create message for MD5 hash
    message = f"nobody{url}use{text}md5forencrypt"
    
    # Calculate MD5 digest
    digest = hashlib.md5(message.encode('utf-8')).hexdigest()
    
    # Create data to encrypt
    data_to_encrypt = f"{url}-36cd479b6b5-{text}-36cd479b6b5-{digest}"
    
    # Encrypt with AES-128-ECB
    encrypted = aes_ecb_encrypt(data_to_encrypt.encode('utf-8'), EAPI_KEY)
    
    # Return as "params=HEXDATA"
    return b"params=" + encrypted.hex().upper().encode('ascii')
