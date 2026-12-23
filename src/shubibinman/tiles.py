"""Decode the SNES's planar 8x8 tiles and 15-bit colours (hardware formats)."""
from __future__ import annotations

import struct


def decode_tile(data: bytes, offset: int = 0, bpp: int = 4) -> bytes:
    """Return 64 palette indices, row by row."""
    if bpp not in (2, 4, 8):
        raise ValueError("bpp must be 2, 4 or 8")
    if offset < 0 or offset + bpp * 8 > len(data):
        raise ValueError("tile extends past the end of the data")
    out = bytearray(64)
    for y in range(8):
        for plane in range(bpp):
            # Planes come in pairs: 16 bytes per pair, two bytes per row.
            bits = data[offset + (plane // 2) * 16 + y * 2 + plane % 2]
            for x in range(8):
                out[y * 8 + x] |= ((bits >> (7 - x)) & 1) << plane
    return bytes(out)


def decode_color(word: int) -> tuple[int, int, int]:
    """Convert 0bbbbbgggggrrrrr to 8-bit RGB."""

    def widen(c: int) -> int:
        return (c << 3) | (c >> 2)

    return widen(word & 31), widen((word >> 5) & 31), widen((word >> 10) & 31)


def decode_palette(data: bytes, offset: int) -> list[tuple[int, int, int]]:
    """Read 16 colours. Slot 0 is transparent, whatever its stored value."""
    words = struct.unpack_from("<16H", data, offset)
    return [decode_color(word) for word in words]
