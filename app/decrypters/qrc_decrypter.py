"""
QRC Decrypter
Ported from the original C++ qrc_decrypter.cpp implementation.

Decryption logic:
1. Convert hex string to bytes
2. Check for '78 9c' header (new format: pure Zlib)
3. If not new format (old format): 3DES-ECB decrypt with QQ key
4. Zlib decompress
5. Remove UTF-8 BOM if present
6. Return decoded string
"""

import zlib
import logging
from typing import Optional

from ..crypto.des_helper import triple_des_decrypt


logger = logging.getLogger(__name__)


# QQ Music encryption key (24 bytes for 3DES)
QQ_KEY = b"!@#)(*$%123ZXC!@!@#)(NHL"


def hex_string_to_bytes(hex_str: str) -> bytes:
    """Convert hex string to bytes."""
    return bytes.fromhex(hex_str)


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
    Decrypt QRC lyrics from encrypted hex string.
    
    Args:
        encrypted_lyrics: Hex-encoded encrypted lyrics string
    
    Returns:
        Decrypted lyrics string, or None if decryption fails
    
    The function handles both old format (3DES + Zlib) and 
    new format (pure Zlib, identified by '78 9c' header).
    """
    if not encrypted_lyrics:
        return None
    
    try:
        # Convert hex string to bytes
        raw_data = hex_string_to_bytes(encrypted_lyrics)
        
        logger.debug(f"Raw data length: {len(raw_data)} bytes")
        
        # Check for Zlib header '78 9c' (new format - pure Zlib)
        if raw_data.startswith(b'\x78\x9c'):
            logger.debug("Detected '78 9c' header - new format (Zlib only)")
            data_to_decompress = raw_data
        else:
            # Old format: 3DES-ECB decrypt first
            logger.debug("No '78 9c' header - old format (3DES + Zlib)")
            
            # Pad to 8-byte boundary if needed
            if len(raw_data) % 8 != 0:
                padding_len = 8 - (len(raw_data) % 8)
                raw_data = raw_data + bytes(padding_len)
            
            # 3DES decrypt
            data_to_decompress = triple_des_decrypt(raw_data, QQ_KEY)
            logger.debug(f"Decrypted data length: {len(data_to_decompress)} bytes")
        
        # Zlib decompress
        unzipped = zlib_decompress(data_to_decompress)
        
        if not unzipped:
            logger.error("Zlib decompression resulted in empty data")
            return None
        
        # Remove UTF-8 BOM if present
        utf8_bom = b'\xef\xbb\xbf'
        if unzipped.startswith(utf8_bom):
            unzipped = unzipped[len(utf8_bom):]
        
        # Decode to string
        result = unzipped.decode('utf-8')
        logger.debug(f"Decryption successful, result length: {len(result)} chars")
        
        return result
        
    except Exception as e:
        logger.error(f"QRC decryption failed: {e}")
        return None


def is_instrumental_marker(encrypted_lyrics: str) -> bool:
    """
    Check if the encrypted lyrics indicate an instrumental track.
    
    In QQ Music, pure instrumental tracks often have the '78 9c' marker
    with minimal content.
    
    Args:
        encrypted_lyrics: Hex-encoded encrypted lyrics string
    
    Returns:
        True if this appears to be an instrumental marker
    """
    if not encrypted_lyrics:
        return False
    
    try:
        raw_data = hex_string_to_bytes(encrypted_lyrics)
        return raw_data.startswith(b'\x78\x9c')
    except Exception:
        return False
