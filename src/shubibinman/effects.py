"""Hit sparks, explosions, dust and the charge shot. Tiles come from data block 0."""
from __future__ import annotations

import math

import pygame

from .blocks import read_block
from .sprites import HERO_PALETTE, ROBOT_PALETTE
from .tiles import decode_palette, decode_tile

EFFECT_BLOCK = 0
EFFECT_PALETTE = 0x0C588B
# name: (first tile, width, height) in tiles; rows are 16 tiles apart
PICTURES = {
    "dot": (0x91, 1, 1), "ball": (0x82, 2, 2), "ring": (0xA6, 2, 2),
    "dust0": (0x88, 2, 2), "dust1": (0x8A, 2, 2), "dust2": (0x8C, 2, 2), "dust3": (0x8E, 2, 2),
    "fire0": (0xA0, 2, 2), "fire1": (0xC0, 4, 4), "fire2": (0xC4, 4, 4),
    "fire3": (0xC8, 4, 4), "fire4": (0xCC, 4, 4),
    "shot0": (0x40, 4, 2), "shot1": (0x44, 3, 2),
}
PICK_BLOCK, PICKS, PICK_POSE_FRAMES = 5, (0, 2, 4, 6), 4  # first tiles; about 3-4 frames each
SPARK = (("dot", 4), ("ball", 6), ("ring", 6))
DUST = tuple((f"dust{i}", 4) for i in range(4))
BLAST = (("dot", 4), ("ball", 4), ("fire0", 4), ("fire1", 4), ("fire2", 4), ("fire3", 4), ("fire4", 8))
BLAST_PIECES, BLAST_RADIUS, BLAST_SPEED = 8, 10, 2.0
SHOT_SPEED = 8
SHOT_POSE_FRAMES = 3
BALL_TILE = 0x90  # turned round and round by mirroring: ROM 0x1C671


class Effect:
    def __init__(self, stages, x: float, y: float, speed_x: float = 0.0, speed_y: float = 0.0) -> None:
        self.stages = stages
        self.x, self.y, self.speed_x, self.speed_y = x, y, speed_x, speed_y
        self.time = 0

    @property
    def picture(self) -> str | None:
        """None once it is over."""
        time = self.time
        for name, duration in self.stages:
            if time < duration:
                return name
            time -= duration
        return None

    def update(self) -> None:
        self.time += 1
        self.x += self.speed_x
        self.y += self.speed_y


def puff(x: float, y: float) -> list[Effect]:
    """One ball of fire, for something that burns before it goes."""
    return [Effect(BLAST[2:], x, y)]


def blast(x: float, y: float) -> list[Effect]:
    pieces = []
    for i in range(BLAST_PIECES):
        angle = math.tau * i / BLAST_PIECES
        dx, dy = math.cos(angle), math.sin(angle)
        pieces.append(Effect(BLAST, x + dx * BLAST_RADIUS, y + dy * BLAST_RADIUS,
                             dx * BLAST_SPEED, dy * BLAST_SPEED))
    return pieces


class Shot:
    """The heroes' charge shot; x, y is the middle of the ball."""

    def __init__(self, x: float, y: float, direction: int, speed: float = SHOT_SPEED, damage: int | None = None) -> None:
        self.x, self.y, self.direction = x, y, direction
        self.speed, self.damage = speed, damage  # None: a whole charge shot
        self.time = 0
        self.strikes = self.stop = 0  # it strikes several times and stays for a moment after each

    def update(self) -> None:
        self.time += 1
        self.x += self.direction * self.speed


class EffectPainter:
    def __init__(self, data: bytes) -> None:
        tiles = read_block(data, EFFECT_BLOCK)
        effect, hero = decode_palette(data, EFFECT_PALETTE), decode_palette(data, HERO_PALETTE)
        self.pictures = {
            name: self._picture(tiles, hero if name.startswith("shot") else effect, *place)
            for name, place in PICTURES.items()
        }
        ball = self._picture(tiles, effect, BALL_TILE, 1, 1)
        self.balls = [pygame.transform.flip(ball, *way) for way in ((False, False), (True, False), (True, True), (False, True))]
        tools, colors = read_block(data, PICK_BLOCK), decode_palette(data, ROBOT_PALETTE)
        self.picks = [self._picture(tools, colors, first, 2, 2) for first in PICKS]

    @staticmethod
    def _picture(tiles: bytes, palette, first: int, width: int, height: int) -> pygame.Surface:
        surface = pygame.Surface((width * 8, height * 8), pygame.SRCALPHA)
        for row in range(height):
            for column in range(width):
                for i, color in enumerate(decode_tile(tiles, (first + row * 16 + column) * 32)):
                    if color:
                        surface.set_at((column * 8 + i % 8, row * 8 + i // 8), palette[color])
        return surface

    def draw(self, screen: pygame.Surface, effect: Effect, left: int, top: int) -> None:
        if effect.picture:
            picture = self.pictures[effect.picture]
            width, height = picture.get_size()
            screen.blit(picture, (int(effect.x) - left - width // 2, int(effect.y) - top - height // 2))

    def draw_shot(self, screen: pygame.Surface, shot: Shot, left: int, top: int) -> None:
        picture = self.pictures[f"shot{shot.time // SHOT_POSE_FRAMES % 2}"]
        x = picture.get_width() - 8  # the ball is at the leading end
        if shot.direction < 0:
            picture, x = pygame.transform.flip(picture, True, False), 8
        screen.blit(picture, (int(shot.x) - left - x, int(shot.y) - top - 8))

    def draw_missile(self, screen: pygame.Surface, missile, left: int, top: int) -> None:
        if missile.kind == "pick":
            picture = self.picks[missile.time // PICK_POSE_FRAMES % len(self.picks)]
        else:
            picture = self.balls[missile.time // 2 % 4]
        width, height = picture.get_size()
        screen.blit(picture, (int(missile.x) - left - width // 2, int(missile.y) - top - height // 2))
