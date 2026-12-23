"""Unpack the ROM's numbered data blocks. Format: docs/findings.md."""
from __future__ import annotations

BLOCK_TABLE = 0x40000
BLOCK_COUNT = 216
RAW, TILES, LZ, LZ_SHORT = 0xA0, 0xA2, 0xA3, 0xA4


class _Reader:
    """Bytes, with flag bytes fetched when their first bit is needed (lowest bit first)."""

    def __init__(self, data: bytes, offset: int) -> None:
        self.data, self.offset = data, offset
        self.flags = self.left = 0

    def byte(self) -> int:
        self.offset += 1
        return self.data[self.offset - 1]

    def bit(self) -> int:
        if not self.left:
            self.flags, self.left = self.byte(), 8
        bit = self.flags & 1
        self.flags >>= 1
        self.left -= 1
        return bit


def block_offset(data: bytes, number: int) -> int:
    if not 0 <= number < BLOCK_COUNT:
        raise IndexError(number)
    at = BLOCK_TABLE + number * 3
    return int.from_bytes(data[at : at + 3], "little") - 0xC00000


def read_block(data: bytes, number: int) -> bytes:
    return unpack(data, block_offset(data, number))[0]


def unpack(data: bytes, offset: int) -> tuple[bytes, int]:
    """Return the unpacked bytes and the offset just past the packed ones."""
    kind = data[offset]
    size = int.from_bytes(data[offset + 1 : offset + 3], "little")
    reader = _Reader(data, offset + 3)
    if kind == RAW:
        return data[offset + 3 : offset + 3 + size], offset + 3 + size
    if kind == TILES:
        return _unpack_tiles(reader, size), reader.offset
    if kind not in (LZ, LZ_SHORT):
        raise ValueError(f"unknown block type {kind:#x} at {offset:#x}")
    out = bytearray()
    while len(out) < size:
        if reader.bit():
            out.append(reader.byte())
            continue
        if kind == LZ:
            low, high = reader.byte(), reader.byte()
            distance, length = low | high >> 4 << 8, (high & 15) + 3
        elif reader.bit():
            low, high = reader.byte(), reader.byte()
            distance = low | high >> 3 << 8
            length = (high & 7) + 2 if high & 7 else reader.byte() + 1
        else:
            length = reader.bit() * 2
            length += reader.bit() + 3
            distance = reader.byte()
        if not 0 < distance <= len(out):
            raise ValueError(f"bad back-reference in the block at {offset:#x}")
        for _ in range(length):
            out.append(out[-distance])
    if len(out) != size:
        raise ValueError(f"the block at {offset:#x} unpacks to the wrong size")
    return bytes(out), reader.offset


def _unpack_tiles(reader: _Reader, size: int) -> bytes:
    """4bpp tiles stored plane by plane, zero runs dropped, with their colours renumbered."""
    run = reader.byte() & 15
    colors = [n for _ in range(8) for b in [reader.byte()] for n in (b >> 4, b & 15)]
    stored = bytearray()
    while len(stored) < size:
        flags = reader.byte()
        for k in range(8):
            for _ in range(run):
                stored.append(reader.byte() if flags >> k & 1 else 0)
    if len(stored) != size:
        raise ValueError("tile block unpacks to the wrong size")
    out = bytearray(size)
    for tile in range(0, size, 32):
        for y in range(8):
            rows = [stored[tile + plane * 8 + y] for plane in range(4)]
            for x in range(8):
                # The stored planes have weights 1, 4, 2, 8.
                a, b, c, d = (row >> x & 1 for row in rows)
                color = colors[a | b << 2 | c << 1 | d << 3]
                for plane in range(4):
                    if color >> plane & 1:
                        out[tile + (plane >> 1) * 16 + y * 2 + (plane & 1)] |= 1 << x
    return bytes(out)
