"""
KRC Decrypter
Ported from the original C++ krc_decrypter.cpp implementation.

Decryption logic:
1. Base64 decode
2. Skip first 4 bytes
3. XOR with 16-byte key (cycling)
4. Zlib decompress
5. Skip first byte of result
6. Return decoded string
"""

import base64
import zlib
import logging
from typing import Optional


logger = logging.getLogger(__name__)


# Kugou KRC decryption key (16 bytes)
DECRYPT_KEY = bytes([
    0x40, 0x47, 0x61, 0x77, 0x5e, 0x32, 0x74, 0x47,
    0x51, 0x36, 0x31, 0x2d, 0xce, 0xd2, 0x6e, 0x69
])


def xor_decrypt(data: bytes) -> bytes:
    """
    XOR decrypt data with the KRC key.
    
    Args:
        data: Encrypted data
    
    Returns:
        XOR decrypted data
    """
    key_length = len(DECRYPT_KEY)
    result = bytearray(len(data))
    
    for i in range(len(data)):
        result[i] = data[i] ^ DECRYPT_KEY[i % key_length]
    
    return bytes(result)


def zlib_decompress(data: bytes) -> bytes:
    """
    Decompress zlib data.
    
    Args:
        data: Zlib compressed data
    
    Returns:
        Decompressed data
    
    Raises:
        ValueError: If decompression fails
    """
    try:
        return zlib.decompress(data)
    except zlib.error as e:
        logger.error(f"Zlib decompression failed: {e}")
        raise ValueError(f"Zlib decompression failed: {e}")


def decrypt_lyrics(encrypted_lyrics: str) -> Optional[str]:
    """
    Decrypt KRC lyrics from base64-encoded encrypted string.
    
    Args:
        encrypted_lyrics: Base64-encoded encrypted lyrics string
    
    Returns:
        Decrypted lyrics string, or None if decryption fails
    """
    if not encrypted_lyrics:
        return None
    
    try:
        # Base64 decode
        data = base64.b64decode(encrypted_lyrics)
        
        if len(data) < 4:
            logger.error("KRC data too short")
            return None
        
        # Skip first 4 bytes
        data = data[4:]
        
        # XOR decrypt
        decrypted = xor_decrypt(data)
        
        # Zlib decompress
        decompressed = zlib_decompress(decrypted)
        
        if not decompressed:
            logger.error("KRC decompression resulted in empty data")
            return None
        
        # Decode to string
        result = decompressed.decode('utf-8')
        
        # Skip first character (as in original implementation)
        if result:
            result = result[1:]
        
        logger.debug(f"KRC decryption successful, result length: {len(result)} chars")
        
        return result
        
    except Exception as e:
        logger.error(f"KRC decryption failed: {e}")
        return None
