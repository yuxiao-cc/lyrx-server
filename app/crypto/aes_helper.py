"""
AES Helper
AES-128-ECB encryption used for Netease EAPI requests.
Ported from the original C++ netease_crypto.cpp implementation.
"""

from Crypto.Cipher import AES


def pkcs7_pad(data: bytes, block_size: int = 16) -> bytes:
    """Apply PKCS7 padding to data."""
    padding_len = block_size - (len(data) % block_size)
    return data + bytes([padding_len] * padding_len)


def pkcs7_unpad(data: bytes) -> bytes:
    """Remove PKCS7 padding from data."""
    if not data:
        return data
    padding_len = data[-1]
    if padding_len > 16 or padding_len == 0:
        return data
    return data[:-padding_len]


def aes_ecb_encrypt(data: bytes, key: bytes) -> bytes:
    """
    Encrypt data using AES-128-ECB mode with PKCS7 padding.
    
    Args:
        data: Plain data
        key: 16-byte key for AES-128
    
    Returns:
        Encrypted data
    """
    if len(key) != 16:
        raise ValueError(f"AES-128 key must be 16 bytes, got {len(key)}")
    
    padded_data = pkcs7_pad(data)
    cipher = AES.new(key, AES.MODE_ECB)
    return cipher.encrypt(padded_data)


def aes_ecb_decrypt(data: bytes, key: bytes) -> bytes:
    """
    Decrypt data using AES-128-ECB mode and remove PKCS7 padding.
    
    Args:
        data: Encrypted data
        key: 16-byte key for AES-128
    
    Returns:
        Decrypted data
    """
    if len(key) != 16:
        raise ValueError(f"AES-128 key must be 16 bytes, got {len(key)}")
    
    cipher = AES.new(key, AES.MODE_ECB)
    decrypted = cipher.decrypt(data)
    return pkcs7_unpad(decrypted)
