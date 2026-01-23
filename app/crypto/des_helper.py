"""
Custom DES Helper
Ported from Lyricify C# DESHelper implementation.
This is NOT standard DES - it has specific byte ordering that differs from standard implementations.
"""

from typing import List

ENCRYPT = 1
DECRYPT = 0

# S-boxes (same as standard DES)
sbox1 = [
    14,  4, 13,  1,  2, 15, 11,  8,  3, 10,  6, 12,  5,  9,  0,  7,
     0, 15,  7,  4, 14,  2, 13,  1, 10,  6, 12, 11,  9,  5,  3,  8,
     4,  1, 14,  8, 13,  6,  2, 11, 15, 12,  9,  7,  3, 10,  5,  0,
    15, 12,  8,  2,  4,  9,  1,  7,  5, 11,  3, 14, 10,  0,  6, 13
]

sbox2 = [
    15,  1,  8, 14,  6, 11,  3,  4,  9,  7,  2, 13, 12,  0,  5, 10,
     3, 13,  4,  7, 15,  2,  8, 15, 12,  0,  1, 10,  6,  9, 11,  5,
     0, 14,  7, 11, 10,  4, 13,  1,  5,  8, 12,  6,  9,  3,  2, 15,
    13,  8, 10,  1,  3, 15,  4,  2, 11,  6,  7, 12,  0,  5, 14,  9
]

sbox3 = [
    10,  0,  9, 14,  6,  3, 15,  5,  1, 13, 12,  7, 11,  4,  2,  8,
    13,  7,  0,  9,  3,  4,  6, 10,  2,  8,  5, 14, 12, 11, 15,  1,
    13,  6,  4,  9,  8, 15,  3,  0, 11,  1,  2, 12,  5, 10, 14,  7,
     1, 10, 13,  0,  6,  9,  8,  7,  4, 15, 14,  3, 11,  5,  2, 12
]

sbox4 = [
     7, 13, 14,  3,  0,  6,  9, 10,  1,  2,  8,  5, 11, 12,  4, 15,
    13,  8, 11,  5,  6, 15,  0,  3,  4,  7,  2, 12,  1, 10, 14,  9,
    10,  6,  9,  0, 12, 11,  7, 13, 15,  1,  3, 14,  5,  2,  8,  4,
     3, 15,  0,  6, 10, 10, 13,  8,  9,  4,  5, 11, 12,  7,  2, 14
]

sbox5 = [
     2, 12,  4,  1,  7, 10, 11,  6,  8,  5,  3, 15, 13,  0, 14,  9,
    14, 11,  2, 12,  4,  7, 13,  1,  5,  0, 15, 10,  3,  9,  8,  6,
     4,  2,  1, 11, 10, 13,  7,  8, 15,  9, 12,  5,  6,  3,  0, 14,
    11,  8, 12,  7,  1, 14,  2, 13,  6, 15,  0,  9, 10,  4,  5,  3
]

sbox6 = [
    12,  1, 10, 15,  9,  2,  6,  8,  0, 13,  3,  4, 14,  7,  5, 11,
    10, 15,  4,  2,  7, 12,  9,  5,  6,  1, 13, 14,  0, 11,  3,  8,
     9, 14, 15,  5,  2,  8, 12,  3,  7,  0,  4, 10,  1, 13, 11,  6,
     4,  3,  2, 12,  9,  5, 15, 10, 11, 14,  1,  7,  6,  0,  8, 13
]

sbox7 = [
     4, 11,  2, 14, 15,  0,  8, 13,  3, 12,  9,  7,  5, 10,  6,  1,
    13,  0, 11,  7,  4,  9,  1, 10, 14,  3,  5, 12,  2, 15,  8,  6,
     1,  4, 11, 13, 12,  3,  7, 14, 10, 15,  6,  8,  0,  5,  9,  2,
     6, 11, 13,  8,  1,  4, 10,  7,  9,  5,  0, 15, 14,  2,  3, 12
]

sbox8 = [
    13,  2,  8,  4,  6, 15, 11,  1, 10,  9,  3, 14,  5,  0, 12,  7,
     1, 15, 13,  8, 10,  3,  7,  4, 12,  5,  6, 11,  0, 14,  9,  2,
     7, 11,  4,  1,  9, 12, 14,  2,  0,  6, 10, 13, 15,  3,  5,  8,
     2,  1, 14,  7,  4, 10,  8, 13, 15, 12,  9,  0,  3,  5,  6, 11
]

def _bitnum(a: bytes, b: int, c: int) -> int:
    """Extract bit from byte array with specific ordering."""
    idx = (b // 32) * 4 + 3 - (b % 32) // 8
    return ((a[idx] >> (7 - (b % 8))) & 0x01) << c

def _bitnumintr(a: int, b: int, c: int) -> int:
    """Extract bit from integer (right shift)."""
    return (((a >> (31 - b)) & 0x00000001) << c)

def _bitnumintl(a: int, b: int, c: int) -> int:
    """Extract bit from integer (left shift)."""
    return (((a << b) & 0x80000000) >> c)

def _sboxbit(a: int) -> int:
    """S-box bit extraction."""
    return (a & 0x20) | ((a & 0x1f) >> 1) | ((a & 0x01) << 4)

def _key_schedule(key: bytes, schedule: List[List[int]], mode: int):
    """Generate key schedule for single DES."""
    key_rnd_shift = [1, 1, 2, 2, 2, 2, 2, 2, 1, 2, 2, 2, 2, 2, 2, 1]
    key_perm_c = [56, 48, 40, 32, 24, 16, 8, 0, 57, 49, 41, 33, 25, 17,
                  9, 1, 58, 50, 42, 34, 26, 18, 10, 2, 59, 51, 43, 35]
    key_perm_d = [62, 54, 46, 38, 30, 22, 14, 6, 61, 53, 45, 37, 29, 21,
                  13, 5, 60, 52, 44, 36, 28, 20, 12, 4, 27, 19, 11, 3]
    key_compression = [13, 16, 10, 23, 0, 4, 2, 27, 14, 5, 20, 9,
                       22, 18, 11, 3, 25, 7, 15, 6, 26, 19, 12, 1,
                       40, 51, 30, 36, 46, 54, 29, 39, 50, 44, 32, 47,
                       43, 48, 38, 55, 33, 52, 45, 41, 49, 35, 28, 31]

    C = 0
    for i in range(28):
        C |= _bitnum(key, key_perm_c[i], 31 - i)

    D = 0
    for i in range(28):
        D |= _bitnum(key, key_perm_d[i], 31 - i)

    for i in range(16):
        C = ((C << key_rnd_shift[i]) | (C >> (28 - key_rnd_shift[i]))) & 0xfffffff0
        D = ((D << key_rnd_shift[i]) | (D >> (28 - key_rnd_shift[i]))) & 0xfffffff0

        if mode == DECRYPT:
            to_gen = 15 - i
        else:
            to_gen = i

        for j in range(6):
            schedule[to_gen][j] = 0

        for j in range(24):
            schedule[to_gen][j // 8] |= _bitnumintr(C, key_compression[j], 7 - (j % 8))

        for j in range(24, 48):
            schedule[to_gen][j // 8] |= _bitnumintr(D, key_compression[j] - 27, 7 - (j % 8))

def _ip(state: List[int], inp: bytes):
    """Initial permutation."""
    state[0] = (_bitnum(inp, 57, 31) | _bitnum(inp, 49, 30) | _bitnum(inp, 41, 29) | _bitnum(inp, 33, 28) |
                _bitnum(inp, 25, 27) | _bitnum(inp, 17, 26) | _bitnum(inp, 9, 25) | _bitnum(inp, 1, 24) |
                _bitnum(inp, 59, 23) | _bitnum(inp, 51, 22) | _bitnum(inp, 43, 21) | _bitnum(inp, 35, 20) |
                _bitnum(inp, 27, 19) | _bitnum(inp, 19, 18) | _bitnum(inp, 11, 17) | _bitnum(inp, 3, 16) |
                _bitnum(inp, 61, 15) | _bitnum(inp, 53, 14) | _bitnum(inp, 45, 13) | _bitnum(inp, 37, 12) |
                _bitnum(inp, 29, 11) | _bitnum(inp, 21, 10) | _bitnum(inp, 13, 9) | _bitnum(inp, 5, 8) |
                _bitnum(inp, 63, 7) | _bitnum(inp, 55, 6) | _bitnum(inp, 47, 5) | _bitnum(inp, 39, 4) |
                _bitnum(inp, 31, 3) | _bitnum(inp, 23, 2) | _bitnum(inp, 15, 1) | _bitnum(inp, 7, 0))

    state[1] = (_bitnum(inp, 56, 31) | _bitnum(inp, 48, 30) | _bitnum(inp, 40, 29) | _bitnum(inp, 32, 28) |
                _bitnum(inp, 24, 27) | _bitnum(inp, 16, 26) | _bitnum(inp, 8, 25) | _bitnum(inp, 0, 24) |
                _bitnum(inp, 58, 23) | _bitnum(inp, 50, 22) | _bitnum(inp, 42, 21) | _bitnum(inp, 34, 20) |
                _bitnum(inp, 26, 19) | _bitnum(inp, 18, 18) | _bitnum(inp, 10, 17) | _bitnum(inp, 2, 16) |
                _bitnum(inp, 60, 15) | _bitnum(inp, 52, 14) | _bitnum(inp, 44, 13) | _bitnum(inp, 36, 12) |
                _bitnum(inp, 28, 11) | _bitnum(inp, 20, 10) | _bitnum(inp, 12, 9) | _bitnum(inp, 4, 8) |
                _bitnum(inp, 62, 7) | _bitnum(inp, 54, 6) | _bitnum(inp, 46, 5) | _bitnum(inp, 38, 4) |
                _bitnum(inp, 30, 3) | _bitnum(inp, 22, 2) | _bitnum(inp, 14, 1) | _bitnum(inp, 6, 0))

def _inv_ip(state: List[int], out: bytearray):
    """Inverse initial permutation."""
    out[3] = (_bitnumintr(state[1], 7, 7) | _bitnumintr(state[0], 7, 6) | _bitnumintr(state[1], 15, 5) |
              _bitnumintr(state[0], 15, 4) | _bitnumintr(state[1], 23, 3) | _bitnumintr(state[0], 23, 2) |
              _bitnumintr(state[1], 31, 1) | _bitnumintr(state[0], 31, 0))

    out[2] = (_bitnumintr(state[1], 6, 7) | _bitnumintr(state[0], 6, 6) | _bitnumintr(state[1], 14, 5) |
              _bitnumintr(state[0], 14, 4) | _bitnumintr(state[1], 22, 3) | _bitnumintr(state[0], 22, 2) |
              _bitnumintr(state[1], 30, 1) | _bitnumintr(state[0], 30, 0))

    out[1] = (_bitnumintr(state[1], 5, 7) | _bitnumintr(state[0], 5, 6) | _bitnumintr(state[1], 13, 5) |
              _bitnumintr(state[0], 13, 4) | _bitnumintr(state[1], 21, 3) | _bitnumintr(state[0], 21, 2) |
              _bitnumintr(state[1], 29, 1) | _bitnumintr(state[0], 29, 0))

    out[0] = (_bitnumintr(state[1], 4, 7) | _bitnumintr(state[0], 4, 6) | _bitnumintr(state[1], 12, 5) |
              _bitnumintr(state[0], 12, 4) | _bitnumintr(state[1], 20, 3) | _bitnumintr(state[0], 20, 2) |
              _bitnumintr(state[1], 28, 1) | _bitnumintr(state[0], 28, 0))

    out[7] = (_bitnumintr(state[1], 3, 7) | _bitnumintr(state[0], 3, 6) | _bitnumintr(state[1], 11, 5) |
              _bitnumintr(state[0], 11, 4) | _bitnumintr(state[1], 19, 3) | _bitnumintr(state[0], 19, 2) |
              _bitnumintr(state[1], 27, 1) | _bitnumintr(state[0], 27, 0))

    out[6] = (_bitnumintr(state[1], 2, 7) | _bitnumintr(state[0], 2, 6) | _bitnumintr(state[1], 10, 5) |
              _bitnumintr(state[0], 10, 4) | _bitnumintr(state[1], 18, 3) | _bitnumintr(state[0], 18, 2) |
              _bitnumintr(state[1], 26, 1) | _bitnumintr(state[0], 26, 0))

    out[5] = (_bitnumintr(state[1], 1, 7) | _bitnumintr(state[0], 1, 6) | _bitnumintr(state[1], 9, 5) |
              _bitnumintr(state[0], 9, 4) | _bitnumintr(state[1], 17, 3) | _bitnumintr(state[0], 17, 2) |
              _bitnumintr(state[1], 25, 1) | _bitnumintr(state[0], 25, 0))

    out[4] = (_bitnumintr(state[1], 0, 7) | _bitnumintr(state[0], 0, 6) | _bitnumintr(state[1], 8, 5) |
              _bitnumintr(state[0], 8, 4) | _bitnumintr(state[1], 16, 3) | _bitnumintr(state[0], 16, 2) |
              _bitnumintr(state[1], 24, 1) | _bitnumintr(state[0], 24, 0))

def _f(state: int, key: List[int]) -> int:
    """Feistel function."""
    lrgstate = [0] * 6

    t1 = (_bitnumintl(state, 31, 0) | ((state & 0xf0000000) >> 1) | _bitnumintl(state, 4, 5) |
          _bitnumintl(state, 3, 6) | ((state & 0x0f000000) >> 3) | _bitnumintl(state, 8, 11) |
          _bitnumintl(state, 7, 12) | ((state & 0x00f00000) >> 5) | _bitnumintl(state, 12, 17) |
          _bitnumintl(state, 11, 18) | ((state & 0x000f0000) >> 7) | _bitnumintl(state, 16, 23))

    t2 = (_bitnumintl(state, 15, 0) | ((state & 0x0000f000) << 15) | _bitnumintl(state, 20, 5) |
          _bitnumintl(state, 19, 6) | ((state & 0x00000f00) << 13) | _bitnumintl(state, 24, 11) |
          _bitnumintl(state, 23, 12) | ((state & 0x000000f0) << 11) | _bitnumintl(state, 28, 17) |
          _bitnumintl(state, 27, 18) | ((state & 0x0000000f) << 9) | _bitnumintl(state, 0, 23))

    lrgstate[0] = (t1 >> 24) & 0x000000ff
    lrgstate[1] = (t1 >> 16) & 0x000000ff
    lrgstate[2] = (t1 >> 8) & 0x000000ff
    lrgstate[3] = (t2 >> 24) & 0x000000ff
    lrgstate[4] = (t2 >> 16) & 0x000000ff
    lrgstate[5] = (t2 >> 8) & 0x000000ff

    lrgstate[0] ^= key[0]
    lrgstate[1] ^= key[1]
    lrgstate[2] ^= key[2]
    lrgstate[3] ^= key[3]
    lrgstate[4] ^= key[4]
    lrgstate[5] ^= key[5]

    state = ((sbox1[_sboxbit(lrgstate[0] >> 2)] << 28) |
             (sbox2[_sboxbit(((lrgstate[0] & 0x03) << 4) | (lrgstate[1] >> 4))] << 24) |
             (sbox3[_sboxbit(((lrgstate[1] & 0x0f) << 2) | (lrgstate[2] >> 6))] << 20) |
             (sbox4[_sboxbit(lrgstate[2] & 0x3f)] << 16) |
             (sbox5[_sboxbit(lrgstate[3] >> 2)] << 12) |
             (sbox6[_sboxbit(((lrgstate[3] & 0x03) << 4) | (lrgstate[4] >> 4))] << 8) |
             (sbox7[_sboxbit(((lrgstate[4] & 0x0f) << 2) | (lrgstate[5] >> 6))] << 4) |
             sbox8[_sboxbit(lrgstate[5] & 0x3f)])

    state = (_bitnumintl(state, 15, 0) | _bitnumintl(state, 6, 1) | _bitnumintl(state, 19, 2) |
             _bitnumintl(state, 20, 3) | _bitnumintl(state, 28, 4) | _bitnumintl(state, 11, 5) |
             _bitnumintl(state, 27, 6) | _bitnumintl(state, 16, 7) | _bitnumintl(state, 0, 8) |
             _bitnumintl(state, 14, 9) | _bitnumintl(state, 22, 10) | _bitnumintl(state, 25, 11) |
             _bitnumintl(state, 4, 12) | _bitnumintl(state, 17, 13) | _bitnumintl(state, 30, 14) |
             _bitnumintl(state, 9, 15) | _bitnumintl(state, 1, 16) | _bitnumintl(state, 7, 17) |
             _bitnumintl(state, 23, 18) | _bitnumintl(state, 13, 19) | _bitnumintl(state, 31, 20) |
             _bitnumintl(state, 26, 21) | _bitnumintl(state, 2, 22) | _bitnumintl(state, 8, 23) |
             _bitnumintl(state, 18, 24) | _bitnumintl(state, 12, 25) | _bitnumintl(state, 29, 26) |
             _bitnumintl(state, 5, 27) | _bitnumintl(state, 21, 28) | _bitnumintl(state, 10, 29) |
             _bitnumintl(state, 3, 30) | _bitnumintl(state, 24, 31))

    return state

def _crypt(inp: bytes, key: List[List[int]]) -> bytes:
    """Single DES encryption/decryption."""
    state = [0, 0]
    out = bytearray(8)

    _ip(state, inp)

    for idx in range(15):
        t = state[1]
        state[1] = _f(state[1], key[idx]) ^ state[0]
        state[0] = t

    state[0] = _f(state[1], key[15]) ^ state[0]

    _inv_ip(state, out)
    return bytes(out)

def triple_des_key_setup(key: bytes, mode: int) -> List[List[List[int]]]:
    """Setup 3DES key schedule."""
    schedule = [[[0 for _ in range(6)] for _ in range(16)] for _ in range(3)]

    if mode == ENCRYPT:
        _key_schedule(key[0:8], schedule[0], mode)
        _key_schedule(key[8:16], schedule[1], DECRYPT)
        _key_schedule(key[16:24], schedule[2], mode)
    else:  # DECRYPT
        _key_schedule(key[0:8], schedule[2], mode)
        _key_schedule(key[8:16], schedule[1], ENCRYPT)
        _key_schedule(key[16:24], schedule[0], mode)

    return schedule

def triple_des_crypt(inp: bytes, schedule: List[List[List[int]]]) -> bytes:
    """Perform 3DES encryption/decryption."""
    out = _crypt(inp, schedule[0])
    out = _crypt(out, schedule[1])
    out = _crypt(out, schedule[2])
    return out

def triple_des_decrypt(data: bytes, key: bytes) -> bytes:
    """
    Decrypt data using custom 3DES-ECB mode (matching Lyricify implementation).
    
    Args:
        data: Encrypted data (must be multiple of 8 bytes)
        key: 24-byte key for 3DES
    
    Returns:
        Decrypted data
    """
    if len(key) != 24:
        raise ValueError(f"3DES key must be 24 bytes, got {len(key)}")
    
    if len(data) % 8 != 0:
        raise ValueError(f"Data length must be multiple of 8 bytes, got {len(data)}")
    
    schedule = triple_des_key_setup(key, DECRYPT)
    
    result = bytearray()
    for i in range(0, len(data), 8):
        block = data[i:i+8]
        decrypted_block = triple_des_crypt(block, schedule)
        result.extend(decrypted_block)
    
    return bytes(result)

def triple_des_encrypt(data: bytes, key: bytes) -> bytes:
    """
    Encrypt data using custom 3DES-ECB mode (matching Lyricify implementation).
    
    Args:
        data: Plain data (must be multiple of 8 bytes)
        key: 24-byte key for 3DES
    
    Returns:
        Encrypted data
    """
    if len(key) != 24:
        raise ValueError(f"3DES key must be 24 bytes, got {len(key)}")
    
    if len(data) % 8 != 0:
        # Pad to 8-byte boundary
        padding_len = 8 - (len(data) % 8)
        data = data + bytes([padding_len] * padding_len)
    
    schedule = triple_des_key_setup(key, ENCRYPT)
    
    result = bytearray()
    for i in range(0, len(data), 8):
        block = data[i:i+8]
        encrypted_block = triple_des_crypt(block, schedule)
        result.extend(encrypted_block)
    
    return bytes(result)
