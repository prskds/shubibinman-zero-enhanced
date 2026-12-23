"""Save every graphic that can be decoded as PNG files."""
from __future__ import annotations

from pathlib import Path

import pygame

from .blocks import read_block
from .sprites import (
    ENEMIES, ENEMY_PALETTES, HERO_PALETTE, HEROES, PORTRAIT_COUNT, PORTRAIT_PALETTES, PORTRAITS,
)
from .stages import LayerRenderer, layer_infos, load_layer
from .tiles import decode_palette, decode_tile
from .viewer import sprite_sheet

GREYS = [(0, 0, 0)] + [(i * 17,) * 3 for i in range(1, 16)]
TITLE_BLOCKS = (196, 213)
FONT, FONT_TILES = 0xCB000, 1024  # 2 bits per pixel is a guess that gives readable text


def tile_sheet(data: bytes, offset: int, count: int, palette, bpp: int = 4, columns: int = 16) -> pygame.Surface:
    sheet = pygame.Surface((columns * 8, -(-count // columns) * 8))
    for i in range(count):
        tile = pygame.image.frombuffer(decode_tile(data, offset + i * bpp * 8, bpp), (8, 8), "P")
        tile.set_palette(palette)
        sheet.blit(tile, (i % columns * 8, i // columns * 8))
    return sheet


def portrait_sheet(data: bytes) -> pygame.Surface:
    """One column per face, one row per palette: which pairs belong together is only partly known."""
    sheet = pygame.Surface((PORTRAIT_COUNT * 34, len(PORTRAIT_PALETTES) * 34))
    for row, palette in enumerate(PORTRAIT_PALETTES):
        for i in range(PORTRAIT_COUNT):
            face = tile_sheet(data, PORTRAITS + i * 512, 16, decode_palette(data, palette), columns=4)
            sheet.blit(face, (i * 34 + 1, row * 34 + 1))
    return sheet


def export_all(data: bytes, folder: Path) -> list[Path]:
    saved = []

    def save(surface: pygame.Surface, name: str) -> None:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(surface, str(path))
        saved.append(path)

    for hero in HEROES:
        save(sprite_sheet(data, hero, decode_palette(data, HERO_PALETTE)), f"heroes/{hero.name}.png")
    for enemy in ENEMIES:
        known = ENEMY_PALETTES.get(enemy.name)
        palette = decode_palette(data, known) if known else GREYS
        save(sprite_sheet(data, enemy, palette), f"enemies/{enemy.name}.png")
    save(portrait_sheet(data), "portraits.png")
    for number in TITLE_BLOCKS:
        tiles = read_block(data, number)
        save(tile_sheet(tiles, 0, len(tiles) // 32, GREYS), f"title_tiles_{number}.png")
    greys = [(0, 0, 0), (255, 255, 255), (170, 170, 170), (85, 85, 85)]
    save(tile_sheet(data, FONT, FONT_TILES, greys, bpp=2, columns=32), "font_tiles.png")
    done = set()
    for level, info in layer_infos(data):
        if info not in done:
            done.add(info)
            save(LayerRenderer(load_layer(data, info)).image(), f"stages/{level}/map{info.map:03}.png")
    return saved
