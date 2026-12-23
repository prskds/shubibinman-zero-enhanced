"""Stage layers: which tiles, map and palettes go together. Format: docs/findings.md."""
from __future__ import annotations

import struct
from dataclasses import dataclass

import pygame

from .blocks import read_block
from .tiles import decode_palette, decode_tile

# (level, file offset of its first 10-byte layer record, number of records)
LEVELS = (
    ("1-city", 0x292FF, 10),
    ("2-museum", 0x294F3, 13),
    ("3-forest", 0x29825, 12),
    ("4-cave", 0x29A03, 7),
    ("5-palace", 0x29BD9, 13),
    ("6-fortress", 0x29F39, 19),
)
# A record has three palettes: foregrounds use slots 2-4 and backgrounds 5-7.
FOREGROUND_SLOT, BACKGROUND_SLOT = 2, 5
# Metatile sets with a collision table, and the table's block.
COLLISION = {47: 51, 48: 52, 60: 64, 61: 65, 75: 79, 76: 80, 86: 90, 87: 91, 99: 101,
             111: 118, 112: 119, 113: 120, 114: 121}
TILE_BASE = {187: 0x100}  # this metatile set numbers its tiles from here
STACKED = (84,)  # the right half of this map belongs below its left half
FIRST_TILES = {183: 34}  # this one takes its first 16 tiles from another block, the moving bones of the last fight
CLEAR = (255, 0, 255)
# Lists of 14-byte records, one for each area: its two layers first, and the address of its list of view heights last.
AREA_RECORDS = ((0x2929D, 7), (0x29483, 8), (0x297B5, 8), (0x299BD, 5), (0x29B69, 8), (0x29E83, 13))


@dataclass(frozen=True)
class LayerInfo:
    tiles: int  # block numbers
    map: int
    metatiles: int
    palettes: int  # file offset


@dataclass(frozen=True)
class Layer:
    info: LayerInfo
    width: int  # in 16x16 cells
    height: int
    cells: bytes  # metatile numbers, row by row
    metatiles: tuple[tuple[int, ...], ...]  # four SNES tilemap words each: TL TR BL BR
    tiles: bytes
    palettes: list[list[tuple[int, int, int]]]
    collision: bytes | None  # one byte per metatile

    def cell(self, x: int, y: int) -> int:
        return self.cells[y * self.width + x]


def layer_infos(data: bytes) -> list[tuple[str, LayerInfo]]:
    result = []
    for name, start, count in LEVELS:
        for i in range(count):
            tiles, map_, metatiles, palettes = struct.unpack_from("<4H", data, start + i * 10)
            result.append((name, LayerInfo(tiles, map_, metatiles, 0x20000 + palettes)))
    return result


def view_heights(data: bytes, map_: int) -> list[tuple[int, int]]:
    """Where along a map the view changes its height, and to what: ROM 0x3D5D and 0x4F2F."""
    word = lambda at: struct.unpack_from("<H", data, at)[0]
    for start, count in AREA_RECORDS:
        for record in range(start, start + count * 14, 14):
            if word(0x20000 + word(record) + 2) == map_:
                at, heights = 0x10000 + word(record + 8), []
                while not heights or heights[-1][0] < 0x7000:
                    heights.append(struct.unpack_from("<hh", data, at))
                    at += 4
                return heights
    raise ValueError(f"map {map_} has no list of heights")


def load_layer(data: bytes, info: LayerInfo) -> Layer:
    packed = read_block(data, info.map)
    width, height = struct.unpack_from("<HH", packed)
    cells = packed[4 : 4 + width * height]
    if len(cells) != width * height:
        raise ValueError(f"map {info.map} is shorter than its {width}x{height} size")
    if info.map in STACKED:
        half = width // 2
        rows = [cells[y * width : (y + 1) * width] for y in range(height)]
        cells = b"".join([row[:half] for row in rows] + [row[half:] for row in rows])
        width, height = half, height * 2
    words = read_block(data, info.metatiles)
    metatiles = tuple(struct.iter_unpack("<4H", words[: len(words) // 8 * 8]))
    used = {word >> 10 & 7 for n in set(cells) if n < len(metatiles) for word in metatiles[n] if word & 0x3FF}
    first = BACKGROUND_SLOT if used and min(used) >= BACKGROUND_SLOT else FOREGROUND_SLOT
    palettes = [[(0, 0, 0)] * 16 for _ in range(8)]
    for i in range(3):
        palettes[first + i] = decode_palette(data, info.palettes + i * 32)
    collision = COLLISION.get(info.metatiles)
    tiles = read_block(data, info.tiles)
    if info.metatiles in FIRST_TILES:
        tiles = read_block(data, FIRST_TILES[info.metatiles])[:16 * 32] + tiles
    return Layer(
        info, width, height, cells, metatiles, tiles, palettes,
        read_block(data, collision) if collision else None,
    )


class LayerRenderer:
    def __init__(self, layer: Layer) -> None:
        self.layer = layer
        self._cache: dict = {}

    def metatile(self, number: int, over: bool = False) -> pygame.Surface:
        """With `over`, only the tiles marked to be shown in front of the characters."""
        key = number, over
        if key not in self._cache:
            surface = pygame.Surface((16, 16))
            surface.fill(CLEAR)
            surface.set_colorkey(CLEAR)
            words = self.layer.metatiles[number] if number < len(self.layer.metatiles) else ()
            for i, word in enumerate(words):
                if over and not word & 0x2000:
                    continue
                offset = ((word & 0x3FF) - TILE_BASE.get(self.layer.info.metatiles, 0)) * 32
                if not 0 <= offset <= len(self.layer.tiles) - 32:
                    continue
                tile = pygame.image.frombuffer(decode_tile(self.layer.tiles, offset), (8, 8), "P")
                tile.set_palette([CLEAR] + self.layer.palettes[word >> 10 & 7][1:])
                tile = pygame.transform.flip(tile, bool(word & 0x4000), bool(word & 0x8000))
                surface.blit(tile, (i % 2 * 8, i // 2 * 8))
            self._cache[key] = surface
        return self._cache[key]

    def draw(self, target: pygame.Surface, left: int, top: int, wrap: bool = False, over: bool = False, skip=()) -> None:
        """Draw the part of the layer whose top left corner is (left, top)."""
        layer = self.layer
        for y in range(top // 16, (top + target.get_height() - 1) // 16 + 1):
            for x in range(left // 16, (left + target.get_width() - 1) // 16 + 1):
                if wrap:
                    number = layer.cell(x % layer.width, y % layer.height)
                elif 0 <= x < layer.width and 0 <= y < layer.height:
                    number = layer.cell(x, y)
                else:
                    continue
                if (x, y) in skip:
                    continue
                target.blit(self.metatile(number, over), (x * 16 - left, y * 16 - top))

    def image(self) -> pygame.Surface:
        surface = pygame.Surface((self.layer.width * 16, self.layer.height * 16), pygame.SRCALPHA)
        self.draw(surface, 0, 0)
        return surface
