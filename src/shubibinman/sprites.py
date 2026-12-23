"""Assemble character animation frames from the ROM. Format: docs/findings.md."""
from __future__ import annotations

import struct
from dataclasses import dataclass, replace

from .blocks import read_block
from .tiles import decode_tile

LAST, LARGE, FLIP_X, FLIP_Y = 0x10, 0x20, 0x40, 0x80


@dataclass(frozen=True)
class SpriteSet:
    name: str
    layouts: int  # file offset that layout offsets are relative to
    table: int  # file offset of the 6-byte frame records
    count: int
    graphics: int  # file offset that graphics offsets are relative to
    block: int | None = None  # if set, graphics offsets are into this unpacked block


HERO_PALETTE = 0x1F0B5  # shared by both heroes

HEROES = (
    SpriteSet("Raita", 0x18456, 0x187AA, 56, 0x30000),
    SpriteSet("Azuki", 0x188FA, 0x18C36, 51, 0x35AC0),
)


def _enemy(table: int, layouts: int, count: int, block: int) -> SpriteSet:
    return SpriteSet(f"set_{table:06X}", layouts, table, count, 0, block)


ROBOT_PALETTE = 0x0C586B
BOSS_PALETTE = 0x0C58AB
ROBOT = SpriteSet("robot", 0x1C3F3, 0x1C553, 22, 0x3A9A0)  # the helmeted robot of stage 1
GUNNER = SpriteSet("gunner", 0x1C6A1, 0x1C76D, 13, 0x3C960)
# Frames 0-7 are the soldier with the pickaxe, 8-14 the robot on a spring.
SOLDIER = replace(_enemy(0x1A0FD, 0x1A01D, 15, 13), name="soldier")
# Frames 0-9 are the dinosaur of level 2, 10-20 the clay idol.
DINOSAUR = replace(_enemy(0x1A2FF, 0x1A1E7, 21, 14), name="dinosaur")
# Frames 24-36 are the fighter in the middle of level 2; the first half is someone else.
NINJA = replace(_enemy(0x1D7AC, 0x1D4C8, 37, 19), name="ninja")

# The spiny animal of level 3, and its two bosses: robot 0-4 and 11-19, bird 5-10, hound 20-26.
HEDGEHOG = replace(_enemy(0x1A455, 0x1A445, 9, 15), name="hedgehog")
TWINS = replace(_enemy(0x1E091, 0x1DE31, 27, 24), name="twins")

# Level 4: the robot with the long arm 0-12, the miner 13-18. Level 5: rabbit 0-9, acrobat 10-23. Level 6: jet robot.
MINER = _enemy(0x1A7BF, 0x1A5BB, 19, 16)
RABBIT = _enemy(0x1ABB1, 0x1A9DD, 24, 17)
JET = _enemy(0x1AE21, 0x1ADB5, 8, 18)
CLOWN = _enemy(0x1E287, 0x1E267, 22, 27)  # the last boss of level 4
VILLAIN = _enemy(0x1EBDC, 0x1EB04, 8, 30)
GALKO = _enemy(0x2A811, 0x2A5E9, 19, 20)
DOCTOR = _enemy(0x2BCD0, 0x2BBFC, 12, 35)  # the heroes' friend

# Enemies and bosses. Those not named yet go by table offset.
ENEMIES = (
    ROBOT,
    GUNNER,
    SOLDIER,
    DINOSAUR,
    HEDGEHOG,
    MINER,
    RABBIT,
    JET,
    NINJA,
    TWINS,
    CLOWN,
    VILLAIN,
    GALKO,
    DOCTOR,
)

# Palettes seen to fit in the video; the other sets' palettes are unknown.
ENEMY_PALETTES = {
    "robot": ROBOT_PALETTE,
    "gunner": ROBOT_PALETTE,
    "soldier": ROBOT_PALETTE,
    "dinosaur": 0x29795,  # the idol uses 0x29775
    "ninja": 0x0C58CB,
    "hedgehog": 0x2997D,
    "twins": 0x2A297,  # the second one uses 0x2A2B7
    "set_02A811": BOSS_PALETTE,
    "set_01A7BF": 0x29B29,  # the miner uses 0x29B49
    "set_01ABB1": 0x29E1B,  # the acrobat uses 0x29DFB
    "set_01AE21": 0x2A1F7,
    "set_01E287": 0x1E5DB,
    "set_01EBDC": 0x2A44D,
    "set_02BCD0": 0x2A257,
}

PORTRAITS, PORTRAIT_COUNT = 0xC8000, 23  # 4x4 tiles each
PORTRAIT_PALETTES = (0x1EFB5, 0x1EFD5, 0x1EFF5, 0x1F015, 0x1F035, HERO_PALETTE)


@dataclass(frozen=True)
class Piece:
    x: int  # relative to the character's position; y = 0 is roughly the feet
    y: int
    tile: int
    flags: int

    @property
    def cells(self) -> int:
        """Width and height in 8x8 tiles."""
        return 2 if self.flags & LARGE else 1


@dataclass(frozen=True)
class Frame:
    graphics: int  # file offset of the upper tile row
    row_size: int  # bytes from the upper to the lower tile row
    pieces: tuple[Piece, ...]  # front to back

    def tile_offset(self, tile: int) -> int | None:
        """Tiles 0-15 are the upper row, 16-31 the lower.

        None means the frame does not supply that tile (Raita's index 41 has one).
        """
        if tile >= 32:
            raise ValueError(f"tile {tile:#x} is outside both tile rows")
        if (tile & 15) * 32 >= self.row_size:
            return None
        return self.graphics + (tile >> 4) * self.row_size + (tile & 15) * 32


def read_layout(data: bytes, offset: int) -> tuple[Piece, ...]:
    pieces = []
    while True:
        piece = Piece(*struct.unpack_from("<bbBB", data, offset))
        pieces.append(piece)
        if piece.flags & LAST:
            return tuple(pieces)
        if len(pieces) == 128:  # the SNES cannot show more
            raise ValueError("sprite layout has no end marker")
        offset += 4


def read_frame(data: bytes, sprites: SpriteSet, index: int) -> Frame:
    if not 0 <= index < sprites.count:
        raise IndexError(index)
    graphics, row_size, layout = struct.unpack_from("<HHH", data, sprites.table + index * 6)
    return Frame(sprites.graphics + graphics, row_size, read_layout(data, sprites.layouts + layout))


def set_graphics(data: bytes, sprites: SpriteSet) -> bytes:
    """The bytes that the set's frames take their tiles from."""
    return data if sprites.block is None else read_block(data, sprites.block)


def frame_pixels(data: bytes, frame: Frame) -> dict[tuple[int, int], int]:
    """Return the opaque pixels as {(x, y): palette index}. data: see set_graphics."""
    pixels: dict[tuple[int, int], int] = {}
    for piece in reversed(frame.pieces):
        size = piece.cells * 8
        for cell_y in range(piece.cells):
            for cell_x in range(piece.cells):
                offset = frame.tile_offset(piece.tile + cell_x + cell_y * 16)
                if offset is None or offset + 32 > len(data):
                    continue
                tile = decode_tile(data, offset)
                for i, color in enumerate(tile):
                    if color:
                        x, y = cell_x * 8 + i % 8, cell_y * 8 + i // 8
                        if piece.flags & FLIP_X:
                            x = size - 1 - x
                        if piece.flags & FLIP_Y:
                            y = size - 1 - y
                        pixels[piece.x + x, piece.y + y] = color
    return pixels
