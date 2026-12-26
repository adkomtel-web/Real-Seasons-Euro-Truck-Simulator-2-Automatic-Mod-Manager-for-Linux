# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0.
# https://mozilla.org/MPL/2.0/
"""Odczyt czasu gry z zapisu ETS2 (tylko odczyt, plik zapisu nie jest zmieniany).
Opis formatu i klucz: otwarty projekt TheLazyTomcat/SII_Decrypt."""
import ctypes, re, struct, zlib
from ctypes import c_void_p, c_int, c_char_p
from pathlib import Path

KEY = bytes.fromhex("2a5fcb1791d22fb60245b3d8369ed0b2c27371563fbf1f3c9edf6b11825a5d0a")

def decrypt(data):
    local = Path(__file__).resolve().parent.parent/"usr/lib/libcrypto.so.3"   # w AppImage
    lib = ctypes.CDLL(str(local) if local.exists() else "libcrypto.so.3")
    lib.EVP_CIPHER_CTX_new.restype = c_void_p
    lib.EVP_aes_256_cbc.restype = c_void_p
    lib.EVP_DecryptInit_ex.argtypes = [c_void_p, c_void_p, c_void_p, c_char_p, c_char_p]
    lib.EVP_CIPHER_CTX_set_padding.argtypes = [c_void_p, c_int]
    lib.EVP_DecryptUpdate.argtypes = [c_void_p, c_void_p, ctypes.POINTER(c_int), c_char_p, c_int]
    lib.EVP_CIPHER_CTX_free.argtypes = [c_void_p]
    # nagłówek: "ScsC", HMAC (32), IV (16), rozmiar (4)
    iv, body = data[36:52], data[56:]
    ctx = lib.EVP_CIPHER_CTX_new()
    try:
        out = ctypes.create_string_buffer(len(body) + 32); n = c_int()
        lib.EVP_DecryptInit_ex(ctx, lib.EVP_aes_256_cbc(), None, KEY, iv)
        lib.EVP_CIPHER_CTX_set_padding(ctx, 0)
        lib.EVP_DecryptUpdate(ctx, out, ctypes.byref(n), body, len(body))
    finally:
        lib.EVP_CIPHER_CTX_free(ctx)
    return zlib.decompressobj().decompress(out.raw[:n.value])

# rozmiary pól formatu BSII: typ -> bajty jednej wartości (typ+1 = tablica)
FIXED = {0x03: 8, 0x05: 4, 0x07: 8, 0x09: 12, 0x11: 12, 0x17: 16, 0x25: 4, 0x27: 4,
         0x29: 2, 0x2B: 2, 0x2F: 4, 0x31: 8, 0x33: 8, 0x35: 1, 0x37: 4}
ARRAYS = {0x04: 0x03, 0x06: 0x05, 0x08: 0x07, 0x0A: 0x09, 0x12: 0x11, 0x18: 0x17, 0x26: 0x25,
          0x28: 0x27, 0x2A: 0x29, 0x2C: 0x2B, 0x32: 0x31, 0x34: 0x33, 0x36: 0x35, 0x38: 0x37}

def binary_game_time(d):
    pos = 8
    version = struct.unpack_from("<I", d, 4)[0]
    if version not in (1, 2, 3): raise ValueError(f"BSII {version}")
    def u8():
        nonlocal pos; pos += 1; return d[pos - 1]
    def u32():
        nonlocal pos; pos += 4; return struct.unpack_from("<I", d, pos - 4)[0]
    def string():
        nonlocal pos; size = u32(); pos += size; return d[pos - size:pos]
    def ident():
        nonlocal pos; size = u8(); pos += 8 * (1 if size == 0xFF else size)
    structures = {}
    while pos < len(d):
        block = u32()
        if block == 0:
            if not u8(): break
            sid = u32(); string(); fields = []
            while True:
                kind = u32()
                if kind == 0: break
                name = string()
                if kind == 0x37:   # lista nazwanych wartości
                    for _ in range(u32()): u32(); string()
                fields.append((kind, name))
            structures.setdefault(sid, fields)
            continue
        ident()
        for kind, name in structures[block]:
            if name == b"game_time" and kind in (0x27, 0x2F, 0x25): return u32()
            if kind == 0x01: string()
            elif kind == 0x02:
                for _ in range(u32()): string()
            elif kind == 0x39: ident()
            elif kind == 0x3A:
                for _ in range(u32()): ident()
            elif kind in (0x19, 0x1A):
                size = 28 if version == 1 else 32
                count = u32() if kind == 0x1A else 1
                pos += size * count
            elif kind in FIXED: pos += FIXED[kind]
            elif kind in ARRAYS:
                count = u32(); pos += FIXED[ARRAYS[kind]] * count
            else: raise ValueError(f"BSII: typ pola 0x{kind:x}")
    return None

def game_minutes(data):
    """Minuty gry z zawartości game.sii albo None."""
    if data[:4] == b"ScsC": data = decrypt(data)
    if data[:4] == b"BSII": return binary_game_time(data)
    if data[:8] == b"SiiNunit":
        found = re.search(rb"\bgame_time: (\d+)", data)
        return int(found.group(1)) if found else None
    return None
