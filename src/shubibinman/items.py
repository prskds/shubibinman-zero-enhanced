"""Things that enemies drop, and the small words that rise when one is picked up.

What each thing is, does and scores is from the ROM; see docs/findings.md.
"""
from __future__ import annotations

from dataclasses import dataclass

import pygame

from .blocks import read_block
from .contact import box_of_hero, overlap
from .effects import EFFECT_BLOCK, EFFECT_PALETTE, PICK_BLOCK, EffectPainter
from .hero import CELL, World
from .sprites import HERO_PALETTE
from .text import TextPainter
from .tiles import decode_palette

POP_SPEED, GRAVITY, MAX_FALL = -5.0, 80 / 256, 10.0  # ROM 0x13DF9 and 0x210B6
BLINK_AFTER, GONE_AFTER = 210, 300  # ROM 0x13DC8 and 0x13E15
SPIN_FRAMES = 3
POPUP_FRAMES, POPUP_RISES = 40, 20  # ROM 0x13EDA-0x13F2D
NAME_FRAMES = 100  # ROM 0x13EC0
MAX_LIFE = 99  # fills the whole bar


@dataclass(frozen=True)
class Kind:
    name: str
    points: int
    block: int
    palette: int
    frames: tuple[tuple[int, int, int], ...]  # (first tile, width, height), shown in turn
    life: int = 0  # how many cells of the life bar it gives


def _souvenir(name: str, points: int, block: int, tile: int, palette: int = HERO_PALETTE) -> Kind:
    return Kind(name, points, block, palette, ((tile, 2, 2),))


# In the order of the ROM's table at 0x1D151, counted from 1. Names: 0x28001 + 32 for each, from number 0x51 on.
KINDS = (
    Kind("AKADEN", 500, EFFECT_BLOCK, HERO_PALETTE, ((0x68, 2, 2),), 1),
    Kind("KURODEN", 2000, EFFECT_BLOCK, HERO_PALETTE, ((0x6A, 2, 2),), MAX_LIFE),
    Kind("JUEL", 800, EFFECT_BLOCK, EFFECT_PALETTE, tuple((tile, 1, 1) for tile in range(0xAA, 0xB0))),
    Kind("GOLD", 1000, EFFECT_BLOCK, EFFECT_PALETTE, ((0x7E, 2, 1),)),
    Kind("COIN", 200, EFFECT_BLOCK, EFFECT_PALETTE, ((0x7C, 1, 1), (0x7D, 1, 1), (0x6D, 1, 1), (0x7D, 1, 1))),
    _souvenir("CHERRY-SHELL", 2000, 6, 0x6A), _souvenir("BUTTERFLY", 500, 6, 0x6C),
    _souvenir("CLAY-IMAGE", 500, 6, 0x6E), _souvenir("EBISU SHELL", 500, 6, 0x40),
    _souvenir("GAME-CASSETTE", 500, PICK_BLOCK, 0x68), _souvenir("S-FAMICOM", 1000, PICK_BLOCK, 0x6A),
    _souvenir("RADIO", 500, PICK_BLOCK, 0x6C), _souvenir("PASOCOM", 500, PICK_BLOCK, 0x6E),
    _souvenir("TOADSTOOL", 100, 8, 0x60), _souvenir("SQUIRREL", 500, 8, 0x62),
    _souvenir("TYOUTIN", 500, 7, 0x6A), _souvenir("KOBAN", 2000, 7, 0x6C, EFFECT_PALETTE),
    _souvenir("CRYSTAL", 500, 9, 0x08), _souvenir("ATOMIC-ENERGY", 500, 9, 0x28, EFFECT_PALETTE),
    _souvenir("UFO", 500, 9, 0x48), _souvenir("GRAY", 5000, 9, 0x68),
    _souvenir("BEAR", 500, 10, 0x2C), _souvenir("MIRROR", 500, 10, 0x4C),
    _souvenir("RING", 5000, 10, 0x6C, EFFECT_PALETTE), _souvenir("DIAMOND", 10000, 10, 0x6E),
    _souvenir("PHOTO", 500, 12, 0x68), _souvenir("OPARTS", 500, 12, 0x6A),
    _souvenir("NA.SU.KA", 1000, 12, 0x6C, EFFECT_PALETTE), _souvenir("- UMININ -", 20000, 12, 0x6E),
)
RED_BATTERY, COIN = KINDS[0], KINDS[4]


class Item:
    def __init__(self, kind: Kind, x: float, y: float) -> None:
        self.kind, self.x, self.y = kind, float(x), float(y)  # y is its lower edge
        self.speed_y = POP_SPEED
        self.time = 0

    @property
    def visible(self) -> bool:
        return self.time < BLINK_AFTER or self.time % 2 == 0

    def update(self, world: World) -> None:
        self.time += 1
        if self.speed_y >= 0 and world.floor(self.x, self.y, self.y) is not None:
            self.speed_y = 0.0
            return
        self.speed_y = min(MAX_FALL, self.speed_y + GRAVITY)
        new = self.y + self.speed_y
        floor = world.floor(self.x, self.y, new) if self.speed_y > 0 else None
        self.y = new if floor is None else float(floor)

    def touches(self, hero) -> bool:
        """Not while it still flies up: ROM 0x13E4B. Small things are small."""
        _, width, height = self.kind.frames[0]
        half, tall = (4 if width == 1 or self.kind is RED_BATTERY else 8), (8 if width == 1 else 16)
        return self.speed_y >= 0 and overlap(box_of_hero(hero), (self.x - half, self.y - tall, 2 * half, tall))

    def give(self, hero) -> tuple[int, str]:
        """Use it. Returns the points and the word to show."""
        if self.kind.life and hero.health < hero.most:
            hero.health = min(hero.most, hero.health + self.kind.life * CELL)
            return 0, "MAX" if self.kind.life == MAX_LIFE else "LIFE"
        return self.kind.points, str(self.kind.points)  # batteries score when there is no life to restore


class Popup:
    def __init__(self, text: str, x: float, y: float) -> None:
        self.text, self.x, self.y, self.time = text, x, y, 0

    def update(self) -> None:
        self.time += 1
        self.y -= self.time <= POPUP_RISES


COIN_OR_BATTERY = 0


def left_behind(number: int | None, weak: bool) -> Kind | None:
    """What a beaten enemy leaves; `weak` is whether a hero has fewer than two cells of life (ROM 0x13D66-0x13D89)."""
    if number is None:
        return None
    if number == COIN_OR_BATTERY:
        return RED_BATTERY if weak else COIN
    return KINDS[number - 1]


class ItemPainter:
    def __init__(self, data: bytes, text: TextPainter) -> None:
        self.text = text
        self.pictures = {
            kind.name: [
                EffectPainter._picture(read_block(data, kind.block), decode_palette(data, kind.palette), *frame)
                for frame in kind.frames
            ]
            for kind in KINDS
        }

    def draw(self, screen: pygame.Surface, item: Item, left: int, top: int) -> None:
        if item.visible:
            pictures = self.pictures[item.kind.name]
            picture = pictures[item.time // SPIN_FRAMES % len(pictures)]
            width, height = picture.get_size()
            screen.blit(picture, (int(item.x) - left - width // 2, int(item.y) - top - height))

    def draw_popup(self, screen: pygame.Surface, popup: Popup, left: int, top: int) -> None:
        self.text.write(screen, popup.text, int(popup.x) - left - len(popup.text) * 4, int(popup.y) - top)
