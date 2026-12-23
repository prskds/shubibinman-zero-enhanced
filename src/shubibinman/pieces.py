"""Pictures and movements that the ROM stores as lists: figures of several tiles, and figures of several parts.

A figure is a row of four bytes per tile: x, y (signed), tile number, flags (0x01 number + 256, 0x10 the last one,
0x20 is 16x16, 0x40 mirrored, 0x80 upside down). ROM 0x1604-0x16B9.
A pose (first boss, iron face) is a row of five bytes per part: its number, x, y (words). A movement is a row of
three bytes: frames, and where its pose starts; 0 ends it and 0xFF starts it again. ROM 0x24721-0x247C3, 0x24F9C-0x24FE4.
"""
from __future__ import annotations

import struct

import pygame

from .tiles import decode_tile

LAST, LARGE, MIRRORED, UPSIDE_DOWN = 0x10, 0x20, 0x40, 0x80


def figure(data: bytes, at: int, tiles: bytes, palette, first: int = 0) -> tuple[pygame.Surface, tuple[int, int]]:
    """The picture at this file offset, and where in it its own position is. `first` is the number of the first tile."""
    pieces = []
    while True:
        x, y, number, flags = struct.unpack_from("<bbBB", data, at)
        pieces.append((x, y, number + (flags & 1) * 256 - first, flags))
        at += 4
        if flags & LAST or len(pieces) > 60:
            break
    size = lambda flags: 16 if flags & LARGE else 8
    left, top = min(p[0] for p in pieces), min(p[1] for p in pieces)
    right, bottom = (max(p[i] + size(p[3]) for p in pieces) for i in (0, 1))
    picture = pygame.Surface((right - left, bottom - top), pygame.SRCALPHA)
    for x, y, number, flags in reversed(pieces):  # the first is in front
        wide = size(flags) // 8
        piece = pygame.Surface((wide * 8, wide * 8), pygame.SRCALPHA)
        for i in range(wide * wide):
            start = (number + i % wide + i // wide * 16) * 32
            if not 0 <= start <= len(tiles) - 32:
                continue
            for j, color in enumerate(decode_tile(tiles, start)):
                if color:
                    piece.set_at((i % wide * 8 + j % 8, i // wide * 8 + j // 8), palette[color])
        picture.blit(pygame.transform.flip(piece, bool(flags & MIRRORED), bool(flags & UPSIDE_DOWN)), (x - left, y - top))
    return picture, (-left, -top)


class Movements:
    """The poses of a figure made of parts."""

    def __init__(self, data: bytes, poses: bytes, parts: int, bank: int) -> None:
        self.data, self.poses, self.parts, self.bank = data, poses, parts, bank
        self._read: dict[int, tuple] = {}

    def pose(self, at: int) -> list[tuple[int, int, int]]:
        """(part, x, y) from the back to the front."""
        return [struct.unpack_from("<Bhh", self.poses, at + 5 * i) for i in range(self.parts)
                if at + 5 * i + 5 <= len(self.poses)]

    def steps(self, at: int) -> tuple[tuple, bool]:
        """((frames, pose), ...) and whether it goes round and round."""
        if at not in self._read:
            found, place = [], self.bank + at
            while self.data[place] not in (0, 0xFF):
                found.append((self.data[place], self.pose(struct.unpack_from("<H", self.data, place + 1)[0])))
                place += 3
            self._read[at] = tuple(found), self.data[place] == 0xFF
        return self._read[at]


class Limbs:
    """Where every part is now, on its way from pose to pose."""

    def __init__(self, movements: Movements, first: int) -> None:
        self.movements = movements
        self.places: dict[int, tuple[float, float]] = {}
        self.order: list[int] = []
        self.play(first)
        for part, x, y in self.movements.steps(first)[0][0][1]:
            self.places[part] = float(x), float(y)
            self.order.append(part)

    def play(self, at: int) -> None:
        self.at, self.index, self.left, self.over = at, 0, 0, False
        self._goal: list = []

    def step(self) -> None:
        """One frame. `over` is true once the last pose was reached."""
        steps, again = self.movements.steps(self.at)
        if not self.left:
            if self.index >= len(steps):
                if not again:
                    self.over = True
                    return
                self.index = 0
            self.left, self._goal = steps[self.index]
            self.order = [part for part, _, _ in self._goal if part in self.places or not self.places]
            self.index += 1
        for part, x, y in self._goal:
            if part in self.places:
                old = self.places[part]
                self.places[part] = old[0] + (x - old[0]) / self.left, old[1] + (y - old[1]) / self.left
        self.left -= 1


class Figures:
    """The pictures of one table, made when they are first needed."""

    def __init__(self, data: bytes, table: int, tiles: bytes, palette) -> None:
        self.data, self.table, self.tiles, self.palette = data, table, tiles, palette
        self._made: dict[tuple, tuple] = {}

    def get(self, at: int, turned: bool = False, white: bool = False) -> tuple[pygame.Surface, tuple[int, int]]:
        key = at, turned, white
        if key not in self._made:
            palette = [(255, 255, 255)] * 16 if white else self.palette
            picture, (x, y) = figure(self.data, self.table + at, self.tiles, palette)
            if turned:
                picture, x = pygame.transform.flip(picture, True, False), picture.get_width() - x
            self._made[key] = picture, (x, y)
        return self._made[key]

    def draw(self, screen, at: int, x: float, y: float, turned: bool = False, white: bool = False) -> None:
        picture, (across, down) = self.get(at, turned, white)
        screen.blit(picture, (int(x) - across, int(y) - down))
