"""The scenes before the title: fireworks over the city, the heroes' faces, and four short fights with a portrait each.

Times are seconds in the video they were measured in, so they can be checked against it: docs/findings.md, "Opening".
Positions are read off by eye from pictures 0.1-0.2 s apart. The maker's logo that comes first is not in the port:
the ROM only holds a later version of it, which the video does not show.
"""
from __future__ import annotations

import random

import pygame

from . import opening_data as art
from .app import SCREEN
from .blocks import read_block
from .effects import EffectPainter, blast
from .demo import SpritePainter
from .rom import Rom
from .sprites import BOSS_PALETTE, ENEMIES, HERO_PALETTE, HEROES, NINJA, ROBOT, ROBOT_PALETTE
from .tiles import decode_tile
from .title import MIDDLE, SONG, TitlePainter

WIDTH, HEIGHT = SCREEN
FPS = 60
BEGIN, END = 7.0, 64.3
GROUND = 191
RUN_POSE, ACT_POSE = 6, 5  # frames of the game per picture
FADE = 0.3
BAR_TIME = 12.2, 12.9  # black bars close in
BARS = 56  # their height
FACES_STOP = 17.15  # Raita comes from the right and Azuki from the left, 1 px per frame
SLIDE_STOP, SLIDE_SPEED = 28.35 - 27.45, 4.3 * FPS  # portraits; seconds after the card appears

RAITA, AZUKI = HEROES
GALKO = next(s for s in ENEMIES if s.name == "set_02A811")
CAST = {
    "raita": (RAITA, HERO_PALETTE), "azuki": (AZUKI, HERO_PALETTE), "kagemaru": (NINJA, 0xC58CB),
    "galko": (GALKO, BOSS_PALETTE), "robot": (ROBOT, ROBOT_PALETTE),
}
WALK, CHEER, HIT, THROWN, LYING = (3, 2, 3, 4), (18, 19, 20, 19), (6,), (7,), (8,)
RAITA_RUN, RAITA_PUNCH = (11, 12, 13, 12), (25, 26)
AZUKI_RUN = (10, 11, 12, 11)


def _crowd():
    """Robots that come to see Galko one after another and leave cheering."""
    actors = []
    for i in range(24):
        start = 55.05 + i * 0.22
        speed = 1.7 + i * 7 % 5 * 0.15
        meet = start + (264 - 134) / speed / FPS
        actors.append(("robot", (
            (start, WALK, 264, 0, -1), (meet, CHEER, 134, 0, -1), (meet + 230 / (speed + 0.4) / FPS, None, -96, 0, -1))))
    return tuple(actors)


# (who, ((time, pictures, x, height above the ground, facing), ...)): moves evenly from one entry to the next
FIGHTS = (
    (19.85, 27.4, (
        ("robot", ((20.25, THROWN, 26, 150, 1), (20.4, (0,), 26, 0, 1), (21.5, WALK, 26, 0, 1), (21.8, HIT, 50, 0, 1),
                   (22.6, THROWN, 52, 2, 1), (22.82, THROWN, 40, 64, 1), (23.25, LYING, 2, 0, 1), (23.8, None, 0, 0, 1))),
        ("robot", ((20.25, THROWN, 221, 150, -1), (20.4, (0,), 221, 0, -1), (22.5, WALK, 221, 0, -1),
                   (23.35, HIT, 138, 0, -1), (23.98, THROWN, 146, 2, -1), (24.26, THROWN, 168, 62, -1),
                   (24.6, LYING, 215, 0, -1), (25.2, None, 215, 0, -1))),
        ("raita", ((19.8, (0,), 128, 0, 1), (21.42, RAITA_RUN, 128, 0, -1), (21.84, RAITA_PUNCH, 68, 0, -1),
                   (22.44, (28, 29), 66, 0, -1), (22.62, (30,), 66, 0, -1), (22.9, (0,), 68, 0, 1),
                   (23.0, RAITA_RUN, 70, 0, 1), (23.36, RAITA_PUNCH, 118, 0, 1), (23.86, (28,), 120, 0, 1),
                   (23.98, (29,), 120, 0, 1), (24.12, (30,), 120, 0, 1), (24.36, (2,), 118, 0, 1), (24.48, (0,), 118, 0, 1),
                   (24.7, (6,), 118, 0, 1), (24.96, (7,), 118, 0, 1), (25.06, (8,), 118, 0, 1), (25.18, (9,), 118, 0, 1))),
    ), ((23.8, 0, 12), (25.2, 215, 12))),
    (31.4, 39.0, (
        ("robot", ((32.5, WALK, 264, 0, -1), (33.95, HIT, 86, 0, -1), (34.62, THROWN, 86, 14, -1), (34.82, THROWN, 105, 62, -1),
                   (35.2, LYING, 150, 0, -1), (35.45, LYING, 163, 0, -1), (35.8, None, 163, 0, -1))),
        ("robot", ((33.35, WALK, 264, 0, -1), (34.3, (0,), 192, 0, -1), (34.5, WALK, 192, 0, -1), (35.45, HIT, 140, 0, -1),
                   (36.02, THROWN, 146, 10, -1), (36.2, THROWN, 186, 62, -1), (36.55, LYING, 222, 0, -1), (37.1, None, 228, 0, -1))),
        ("azuki", ((33.4, AZUKI_RUN, -14, 0, 1), (34.06, (25,), 58, 0, 1), (34.18, (26,), 58, 0, 1), (34.3, (27,), 60, 0, 1),
                   (34.42, (28,), 62, 0, 1), (34.54, (29,), 63, 0, 1), (34.9, (0,), 66, 0, 1), (35.0, AZUKI_RUN, 68, 0, 1),
                   (35.36, (25, 26), 110, 0, 1), (35.6, (27, 28), 112, 0, 1), (35.84, (29,), 113, 0, 1), (36.1, (0,), 114, 0, 1),
                   (36.95, (7,), 118, 0, 1), (37.08, (8,), 118, 0, 1))),
    ), ((35.8, 163, 12), (37.1, 228, 12))),
    (43.2, 49.7, (
        ("raita", ((43.2, (0,), 65, 0, 1), (44.28, RAITA_RUN, 65, 0, 1), (44.68, (46, 47), 113, 0, 1), (45.0, (36, 44), 114, 0, 1),
                   (45.94, (38,), 116, 0, 1), (46.5, RAITA_PUNCH, 116, 0, 1), (47.75, (22,), 116, 6, 1), (48.0, (22,), 90, 50, 1),
                   (48.35, (23,), 34, 0, 1), (48.6, (23,), 26, 0, 1))),
        ("kagemaru", ((43.2, (0,), 226, 0, -1), (46.0, (6,), 226, 0, -1), (46.22, (6,), 186, 92, -1), (46.5, (12, 13), 140, 0, -1),
                      (47.55, (14,), 138, 0, -1), (47.75, (22,), 138, 0, -1), (47.88, (22,), 132, 20, -1), (48.0, (0,), 136, 0, -1),
                      (48.98, (23,), 136, 0, -1), (49.44, (0,), 136, 0, -1))),
    ), ()),
    (53.9, 60.35, (
        ("galko", ((54.12, (3,), 128, 150, -1), (54.28, (2,), 128, 0, -1), (54.66, (4,), 128, 0, -1), (55.12, (0,), 128, 0, -1),
                   (56.05, (1, 1, 0), 128, 0, -1))),
        *_crowd(),
    ), ()),
)
SHOT = 45.97, 46.45, 134, 220, 20  # Raita's charge shot at Kagemaru: from, to, x, x, height
CARDS = (
    (27.45, 31.05, "RAITA", "SCHBINMAN", (0, 8, 198)), (39.1, 43.15, "AZUKI", "SCHBINMAN", (165, 33, 24)),
    (49.75, 53.75, "KAGEMARU", "BBDAN", (115, 33, 173)), (60.4, 64.2, "GALKO", "BBDAN", (115, 33, 173)),
)

GREEN = {1: (222, 247, 165), 2: (132, 222, 115), 3: (57, 173, 49), 4: (33, 132, 33), 5: (24, 107, 24), 10: (41, 33, 24)}
BLUE = {1: (247, 247, 173), 2: (247, 247, 173), 5: (41, 165, 49), 6: (148, 206, 222), 7: (49, 156, 206), 8: (16, 107, 165)}
# rows of tiles; "h" is mirrored
BALLS = tuple(tuple(tuple(row.split()) for row in ball.split("/")) for ball in (
    "72", "52 53/54 55", "58 59/60 61", "62 63/64 65", "66 67/68 69", "70 71/. 73"))
DOMES = tuple(tuple(tuple(row.split()) for row in dome.split("/")) for dome in (
    "4 5 5h 4h/20 21 21h 20h/6 7 7h 6h/22 23 24 25", "48 49 49h 48h/32 33 34 35", "50 51 51h 50h/36 37 38 39"))
BIG = tuple(tuple(row.split()) for row in (
    ". 2h 1h 0h 0 1 2 .", "16h 17 17 17 17 17 17 16", "18h 17 17 17 17 17 17 18"))
TRAIL = tuple(tuple(row.split()) for row in (
    ". . . . . . . 10", ". . . . . . . 26", ". . . . . . 8 9", ". . . . . 11 12 .", ". . . . 27 28 29 .",
    "13 14 15 30 31 47 . .", "17 17 17 17 45 46 . ."))
BALL_POSE, DOME_POSE, BIG_FRAMES = 6, 9, 11


def from_afar(keys):
    """Whoever walks in from the edge of the original's picture sets out earlier, at the same speed, from the edge of ours."""
    (start, pictures, x, up, facing), after = keys[:2]
    if 0 <= x <= 256:
        return keys
    further = MIDDLE + 8 if x > 256 else -MIDDLE - 8
    earlier = further * (after[0] - start) / (x - after[2])
    return ((start - earlier, pictures, x + further, up, facing), *keys[1:])


class Actor:
    """What the sprite painter needs to know about somebody."""

    def __init__(self, frame: int, x: float, y: float, facing: int) -> None:
        self.frame, self.x, self.y, self.facing = frame, x, y, facing


def pose_at(keys, time: float) -> Actor | None:
    """Where somebody is at this time, or None when they are away."""
    now = None
    for i, key in enumerate(keys):
        if key[0] > time:
            break
        now = i
    if now is None or keys[now][1] is None:
        return None
    start, pictures, x, up, facing = keys[now]
    if now + 1 < len(keys):
        part = (time - start) / (keys[now + 1][0] - start)
        x += (keys[now + 1][2] - x) * part
        up += (keys[now + 1][3] - up) * part
    each = RUN_POSE if len(pictures) == 4 else ACT_POSE
    return Actor(pictures[int((time - start) * FPS) // each % len(pictures)], x, GROUND - up, facing)


class OpeningPainter:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.sprites, self.effects = SpritePainter(data), EffectPainter(data)
        self.sky = TitlePainter.skyline(data)
        self.looks = [self._picture(p) for p in (art.RAITA_LOOKS, art.AZUKI_LOOKS)]
        self.street = self._street()
        self.cards = {name: self._card(name, word, color) for _, _, name, word, color in CARDS}
        sparks = read_block(data, 200)
        self.balls = [self._shape(sparks, rows, GREEN) for rows in BALLS]
        self.domes = [self._shape(sparks, rows, GREEN) for rows in DOMES]
        self.big, self.trail = self._shape(sparks, BIG, BLUE), self._shape(sparks, TRAIL, BLUE)

    def _picture(self, picture) -> pygame.Surface:
        block, bits, (left, top), rows, colors = picture
        tiles = read_block(self.data, block)
        surface = pygame.Surface((256, HEIGHT), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x in range(0, len(row), 2):
                if row[x] != ".":
                    pixels = decode_tile(tiles, int(row[x : x + 2], 16) * bits * 8, bits)
                    TitlePainter._put(surface, pixels, colors, (left + x // 2) * 8, (top + y) * 8)
        return surface

    def _word(self, word, color) -> pygame.Surface:
        block, (left, top), rows = word
        tiles = read_block(self.data, block)
        colors = {13: tuple(c * 2 // 3 for c in color), 14: tuple(c * 5 // 6 for c in color), 15: color}
        surface = pygame.Surface((256, HEIGHT), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x in range(0, len(row), 3):
                if row[x] != ".":
                    pixels = decode_tile(tiles, int(row[x : x + 2], 16) * 32)
                    TitlePainter._put(surface, pixels, colors, (left + x // 3) * 8, (top + y) * 8, int(row[x + 2]))
        return surface

    def _card(self, name: str, word: str, color):
        """The background, the lettering, the portrait, and the portrait's even and odd lines."""
        back = pygame.Surface((WIDTH, HEIGHT))
        shades = getattr(art, f"{name}_SHADES")
        for i, shade in enumerate(shades):
            back.fill(shade, (0, i * 8, WIDTH, 8))
        letters = self._word(getattr(art, word), color)
        letters.blit(self._picture(getattr(art, f"{name}_NAME")), (0, 0))
        face = self._picture(getattr(art, f"{name}_FACE"))
        halves = []
        for odd in (0, 1):
            half = face.copy()
            for y in range(odd, HEIGHT, 2):
                half.fill((0, 0, 0, 0), (0, y, 256, 1))
            halves.append(half)
        return back, letters, face, halves

    def _street(self) -> pygame.Surface:
        tiles = read_block(self.data, 207)
        surface = pygame.Surface((WIDTH, HEIGHT))
        for y in range(28):
            row = art.STREET[y]
            for x in range(WIDTH // 8):
                square = row[(x - MIDDLE // 8) % 32 * 3 :][:3]
                more = int(square[2], 36)
                colors = art.STREET_COLORS[more // 4]
                pixels = decode_tile(tiles, int(square[:2], 16) * 32)
                whole = {color: colors.get(color, (0, 0, 0)) for color in range(16)}
                surface.fill(whole[0], (x * 8, y * 8, 8, 8))
                TitlePainter._put(surface, pixels, whole, x * 8, y * 8, more % 4)
        return surface

    @staticmethod
    def _shape(tiles: bytes, rows, colors) -> pygame.Surface:
        surface = pygame.Surface((max(map(len, rows)) * 8, len(rows) * 8), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x, square in enumerate(row):
                if square != ".":
                    pixels = decode_tile(tiles, int(square.rstrip("h")) * 32)
                    shown = {c: colors.get(c, colors[1]) for c in range(16)}
                    TitlePainter._put(surface, pixels, shown, x * 8, y * 8, int(square.endswith("h")))
        return surface


class Fireworks:
    """Where they go off is ours; what they look like and how long each lasts is not."""

    def __init__(self) -> None:
        self.random = random.Random(7)
        self.shown: list[list] = []  # kind, x, y, time

    def update(self) -> None:
        roll = self.random
        for shown in self.shown:
            shown[3] += 1
        ends = {"ball": BALL_POSE * 6, "dome": DOME_POSE * 4, "big": BIG_FRAMES, "trail": BIG_FRAMES}
        self.shown = [s for s in self.shown if s[3] < ends[s[0]]]
        if roll.random() < 0.12:
            self.shown.append(["ball", roll.randrange(WIDTH), roll.randrange(60, 165), 0])
        if roll.random() < 0.08:
            self.shown.append(["dome", roll.randrange(WIDTH), roll.randrange(150, 178), 0])
        if roll.random() < 0.08:
            self.shown.append([roll.choice(("big", "big", "trail")), roll.randrange(WIDTH), HEIGHT, 0])

    def draw(self, screen, painter: OpeningPainter) -> None:
        for kind, x, y, time in self.shown:
            if kind == "ball":
                picture = painter.balls[time // BALL_POSE]
                y += picture.get_height() // 2
            elif kind == "dome":
                picture = painter.domes[min(2, time // DOME_POSE)]
            else:
                picture = painter.big if kind == "big" else painter.trail
            screen.blit(picture, (x - picture.get_width() // 2, y - picture.get_height()))


class OpeningScene:
    song = SONG

    def __init__(self, rom: Rom) -> None:
        self.painter = OpeningPainter(rom.data)
        self.previous: frozenset[str] = frozenset({"start"})
        self.sounds: list[str] = []
        self.frames = 0
        self.skipped = False
        self.fireworks = Fireworks()
        self.effects: list = []

    @property
    def time(self) -> float:
        return BEGIN + self.frames / FPS

    @property
    def done(self) -> bool:
        return self.skipped or self.time >= END

    def update(self, held: frozenset[str]) -> None:
        if held - self.previous:
            self.skipped = True
        self.previous = held
        before = self.time
        self.frames += 1
        if self.time < 19.6:
            self.fireworks.update()
        for effect in self.effects:
            effect.update()
        self.effects = [effect for effect in self.effects if effect.picture]
        for _, _, _, blasts in FIGHTS:
            for at, x, up in blasts:
                if before < at <= self.time:
                    self.effects += blast(x, GROUND - up)

    def draw(self, screen) -> None:
        time, light = self.time, 0.0
        screen.fill((0, 0, 0))
        if time < 19.5:
            self._draw_sky(screen, time)
            light = self._light(time, BEGIN, 19.6)
        for start, end, actors, _ in FIGHTS:
            if start <= time < end:
                self._draw_fight(screen, time, actors)
                light = self._light(time, start, end)
        for start, end, name, _, _ in CARDS:
            if start <= time < end:
                self._draw_card(screen, time - start, name)
                light = self._light(time, start, end)
        if light < 1:
            screen.fill((int(255 * light),) * 3, special_flags=pygame.BLEND_MULT)

    @staticmethod
    def _light(time: float, start: float, end: float) -> float:
        return max(0.0, min(1.0, (time - start) / FADE, (end - time) / FADE))

    def _draw_sky(self, screen, time: float) -> None:
        painter = self.painter
        screen.blit(painter.sky, (0, 0))
        self.fireworks.draw(screen, painter)
        left = max(0, int((FACES_STOP - time) * FPS))
        if time > BAR_TIME[1]:
            screen.blit(painter.looks[0], (MIDDLE + left, 0))
            screen.blit(painter.looks[1], (MIDDLE - left, 0))
        bar = int(BARS * max(0.0, min(1.0, (time - BAR_TIME[0]) / (BAR_TIME[1] - BAR_TIME[0]))))
        if bar:
            screen.fill((0, 0, 0), (0, 0, WIDTH, bar))
            screen.fill((0, 0, 0), (0, HEIGHT - bar, WIDTH, bar))

    def _draw_fight(self, screen, time: float, actors) -> None:
        painter = self.painter
        screen.blit(painter.street, (0, 0))
        for who, keys in actors:
            actor = pose_at(from_afar(keys), time)
            if actor:
                painter.sprites.draw(screen, actor, *CAST[who], -MIDDLE, 0)
        start, end, x0, x1, up = SHOT
        if start <= time < end:
            ball = Actor(0, x0 + (x1 - x0) * (time - start) / (end - start), GROUND - up, 1)
            ball.direction, ball.time = 1, int((time - start) * FPS)
            painter.effects.draw_shot(screen, ball, -MIDDLE, 0)
        for effect in self.effects:
            painter.effects.draw(screen, effect, -MIDDLE, 0)

    def _draw_card(self, screen, time: float, name: str) -> None:
        back, letters, face, halves = self.painter.cards[name]
        screen.blit(back, (0, 0))
        screen.blit(letters, (MIDDLE, 0))
        away = int((SLIDE_STOP - time) * SLIDE_SPEED)
        if away > 0:
            screen.blit(halves[0], (MIDDLE - away, 0))
            screen.blit(halves[1], (MIDDLE + away, 0))
        else:
            screen.blit(face, (MIDDLE, 0))
