"""The game's own lettering, portraits and big words, from the 2-bit tiles of data block 1."""
from __future__ import annotations

import pygame

from .blocks import read_block
from .tiles import decode_tile

TEXT_BLOCK = 1
FIRST_CHARACTER = 0x20  # tiles 0x00-0x3F follow ASCII from the space
MISSING = frozenset(range(0x02, 0x07)) | {0x1C, 0x1E} | frozenset(range(0x3B, 0x40))  # used for other things
# (first tile, number of tiles) of the parts of each word; they are two tiles high
WORDS = {"START": ((0x80, 7),), "STAGE CLEAR": ((0x80, 4), (0x87, 3), (0xA6, 8)), "GAME OVER": ((0x8A, 6), (0xA0, 6))}
FACES = ((0x05, 0x06, 0x1C, 0x1E), (0x3B, 0x3C, 0x3D, 0x3E))  # Raita, Azuki: TL TR BL BR
PLACE_TILES = (0x4D, 0x4E)  # "place" in Japanese
WHITE = ((72, 72, 72), (176, 176, 176), (255, 255, 255))
GOLD = ((80, 56, 0), (200, 150, 40), (255, 224, 110))
FACE_COLORS = (((90, 30, 40), (240, 150, 130), (255, 235, 230)), ((232, 44, 72), (252, 206, 192), (92, 22, 24)))


class TextPainter:
    def __init__(self, data: bytes) -> None:
        self.tiles = read_block(data, TEXT_BLOCK)
        self._cache: dict = {}

    def _tile(self, number: int, colors) -> pygame.Surface:
        key = number, colors
        if key not in self._cache:
            surface = pygame.Surface((8, 8), pygame.SRCALPHA)
            for i, color in enumerate(decode_tile(self.tiles, number * 16, 2)):
                if color:
                    surface.set_at((i % 8, i // 8), colors[color - 1])
            self._cache[key] = surface
        return self._cache[key]

    def write(self, screen: pygame.Surface, text: str, x: int, y: int, colors=WHITE) -> None:
        for i, character in enumerate(text.upper()):
            tile = ord(character) - FIRST_CHARACTER
            if 0 < tile < 0x40 and tile not in MISSING:
                screen.blit(self._tile(tile, colors), (x + i * 8, y))

    def tiles_at(self, screen: pygame.Surface, tiles: tuple[int, ...], x: int, y: int) -> None:
        for i, tile in enumerate(tiles):
            screen.blit(self._tile(tile, WHITE), (x + i * 8, y))

    def word(self, screen: pygame.Surface, word: str, y: int) -> None:
        """One of the big words, centred."""
        x = (screen.get_width() - sum(count for _, count in WORDS[word]) * 8) // 2
        for first, count in WORDS[word]:
            for i in range(count):
                for row in (0, 1):
                    screen.blit(self._tile(first + i + row * 16, WHITE), (x, y + row * 8))
                x += 8

    def face(self, screen: pygame.Surface, hero: int, x: int, y: int) -> None:
        key = "face", hero
        if key not in self._cache:  # in one piece, so that its HD picture has no seams
            face = self._cache[key] = pygame.Surface((16, 16), pygame.SRCALPHA)
            for i, tile in enumerate(FACES[hero]):
                face.blit(self._tile(tile, FACE_COLORS[hero]), (i % 2 * 8, i // 2 * 8))
        screen.blit(self._cache[key], (x, y))
