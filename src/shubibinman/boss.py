"""The boss of level 1, a robot made of balls ("YUNOHE" on its life bar).

Its poses, movements and rules are the ROM's: 0x24A16-0x24E60 and 0x24EB0-0x24F90; see docs/findings.md.
"""
from __future__ import annotations

import pygame

from .blocks import read_block
from .hero import MAX_FALL, World
from .pieces import Limbs, Movements, figure
from .rom import load
from .tiles import decode_color, decode_palette

NAME = "YUNOHE"
BLOCK, POSES = 21, 22
PALETTE, GLOW_PALETTE = 0x2AD67, 0x2AD87
FIGURES = 0x2AC7A
RED_STEPS = 0x2ADA7
SMALL, SMALL_TOO, BIG, MIDDLE, FACE, BODY = 0x04, 0x08, 0x00, 0x0C, 0x10, 0x14
KINDS = {0: BIG, 2: SMALL, 4: SMALL, 6: SMALL, 8: FACE, 10: MIDDLE}  # of each limb; two arms, two legs
PARTS = {limb + part: kind for limb in (0x00, 0x20, 0x40, 0x60) for part, kind in KINDS.items()}
PARTS |= {0x80: BIG, 0x82: BODY, 0x86: SMALL, 0x88: MIDDLE, 0x8A: SMALL_TOO, 0x8C: SMALL_TOO}
GLOW = (0x1C, 0x20)  # a fist about to strike
RIGHT_FIST, LEFT_FIST = 0x0A, 0x2A
OTHER_SIDE = {part: part ^ 0x20 for part in PARTS if part < 0x80} | {0x8A: 0x8C, 0x8C: 0x8A}
STAND, TURN, WALK, FALL, LAND, STOOP, RISE, DYING = 0xAD25, 0xAD2C, 0xAD30, 0xAD12, 0xAD19, 0xAD1D, 0xAD21, 0xACEF
# movement, the fist that glows, the fist that hurts
PUNCH = ((0xAD5F, RIGHT_FIST, None), (0xAD63, None, RIGHT_FIST))
TWO_PUNCHES = ((0xAD3D, LEFT_FIST, None), (0xAD41, None, LEFT_FIST), (0xAD45, RIGHT_FIST, None), (0xAD49, None, RIGHT_FIST))
LOW_PUNCH = ((0xAD50, RIGHT_FIST, None), (0xAD57, None, RIGHT_FIST), (0xAD5B, None, None), (STOOP, None, None), (RISE, None, None))
# how close a hero has to be, and how far above and below its feet the space reaches
CHOICES = ((30, -60, 20, PUNCH), (60, -60, 20, TWO_PUNCHES), (80, -32, -16, LOW_PUNCH))
FALLS_APART = 0x2ABFE  # (part, frames to wait) in turn
HEALTH = 1030  # ROM 0x2469E
ENTRY_X = 224
WALK_SPEED, NEAR, GRAVITY = 2.0, 60, 0.125
PUSHED = 3  # pixels, by every blow
FLASH_FRAMES = 9
DYING_FRAMES, BALL_FRAMES, BALL_BOUNCE = 50, 20, -3.0


class Boss:
    half, tall = 16, 64
    striking = False
    white = False
    is_boss, name, painter, bar_width = True, NAME, "boss", 80
    fist = None

    def __init__(self, x: float = ENTRY_X, y: float = 128) -> None:
        data = load().data
        self.x, self.y = float(x), float(y)
        self.facing = -1
        self.speed_y = 0.0
        self.health = HEALTH
        self.limbs = Limbs(Movements(data, read_block(data, POSES), 30, 0x20000), FALL)
        self.state = "fall"  # fall, land, stand, walk, turn, strike, dead, gone
        self.time = self.age = self.flash = 0
        self.moves: tuple = ()
        self.step = 0
        self.missiles: list = []
        self.gone: set[int] = set()  # parts that came off
        self.loose: list[list] = []  # part, x, y, speed, frames since it touched the ground
        self._plan = self._falling(data)

    @staticmethod
    def _falling(data: bytes) -> list[tuple[int, int]]:
        plan, at = [], FALLS_APART
        while data[at + 1] != 0xFF:
            plan.append((data[at], data[at + 2]))
            at += 4
        return plan

    @property
    def solid(self) -> bool:
        return self.state not in ("dead", "gone")

    @property
    def bar(self) -> float:
        """How full the life bar looks, 0 to 1."""
        return min(self.health / HEALTH, self.age / self.bar_width)

    @property
    def glowing(self) -> int | None:
        """The fist that lights up."""
        if self.state != "strike":
            return None
        _, glows, hurts = self.moves[self.step]
        return glows if glows is not None else hurts

    @property
    def harm(self) -> tuple:
        if self.state != "strike" or self.moves[self.step][2] is None:
            return ()
        return ((*self._place(self.moves[self.step][2]), 4),)

    def _place(self, part: int) -> tuple[float, float]:
        x, y = self.limbs.places[part]
        return self.x + x * self.facing, self.y + y

    def _enter(self, state: str, movement: int) -> None:
        self.state, self.time = state, 0
        self.limbs.play(movement)

    def hit(self, damage: int, direction: int) -> None:
        self.health = max(0, self.health - damage)
        self.flash = FLASH_FRAMES
        self.x += direction * PUSHED
        if not self.health:
            self._enter("dead", DYING)

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self.time += 1
        self.age += 1
        self.flash = max(0, self.flash - 1)
        if self.state == "gone":
            return
        self._drop_down(world)
        self.limbs.step()
        gap, height = target_x - self.x, target_y - self.y
        if self.state == "dead":
            self._fall_apart(world)
        elif self.state == "stand":
            self._choose(gap, height)
        elif self.state == "walk":
            if self._choice(gap, height, ((NEAR, -60, 20, ()),)) is not None:
                self._enter("stand", STAND)
            elif gap * self.facing < 0:
                self._enter("turn", TURN)
            elif not world.blocked(self.x + self.facing * (WALK_SPEED + 24), self.y):
                self.x += self.facing * WALK_SPEED
        elif self.state == "turn":
            if self.limbs.over:
                self.facing = -self.facing
                places = self.limbs.places
                self.limbs.places = {part: places[OTHER_SIDE.get(part, part)] for part in places}
                self._enter("stand", STAND)
        elif self.state == "strike":
            if self.limbs.over:
                self.step += 1
                if self.step < len(self.moves):
                    self.limbs.play(self.moves[self.step][0])
                    self.limbs.step()
                else:
                    self._enter("stand", STAND)
        elif self.state == "land" and self.limbs.over:
            if self.limbs.at == LAND:
                self.limbs.play(RISE)
            else:
                self._enter("stand", STAND)

    def _drop_down(self, world: World) -> None:
        self.speed_y = min(MAX_FALL, self.speed_y + GRAVITY)
        floor = world.floor(self.x, self.y, self.y + self.speed_y)
        if floor is None:
            self.y += self.speed_y
            return
        self.y, self.speed_y = float(floor), 0.0
        if self.state == "fall":
            self._enter("land", LAND)

    def _choice(self, gap: float, height: float, choices: tuple) -> tuple | None:
        for far, above, below, moves in choices:
            if -8 <= gap * self.facing <= far + 8 and above < height < below + 32:
                return moves
        return None

    def _choose(self, gap: float, height: float) -> None:
        moves = self._choice(gap, height, CHOICES)
        if moves:
            self.moves, self.step = moves, 0
            self._enter("strike", moves[0][0])
        elif gap * self.facing < 0:
            self._enter("turn", TURN)
        else:
            self._enter("walk", WALK)

    def _fall_apart(self, world: World) -> None:
        if self.time >= DYING_FRAMES:
            self.wait = getattr(self, "wait", 0) - 1
            while self._plan and self.wait <= 0:
                part, self.wait = self._plan.pop(0)
                self.gone.add(part)
                self.loose.append([part, *self._place(part), 0.0, 0])
        for ball in self.loose:
            ball[3] = min(MAX_FALL, ball[3] + GRAVITY)
            if ball[4]:
                ball[4] += 1
            elif ball[3] > 0 and world.floor(ball[1], ball[2], ball[2] + ball[3]) is not None:
                ball[3], ball[4] = BALL_BOUNCE, 1
            ball[2] += ball[3]
        self.loose = [ball for ball in self.loose if ball[4] <= BALL_FRAMES]
        if not self._plan and not self.loose:
            self._enter("gone", DYING)

    def balls(self) -> list[tuple[int, float, float]]:
        """Everything to draw, from the back to the front: which figure, and where on the map."""
        if self.state == "gone":
            return []
        placed = []
        for part in self.limbs.order:
            if part not in self.gone:
                kind = GLOW[self.age // 2 % 2] if part == self.glowing else PARTS[part]
                placed.append((kind, *self._place(part)))
        return placed + [(PARTS[ball[0]], ball[1], ball[2]) for ball in self.loose if self.age % 2]


class BossPainter:
    def __init__(self, data: bytes) -> None:
        tiles = read_block(data, BLOCK)
        normal, glow = decode_palette(data, PALETTE), decode_palette(data, GLOW_PALETTE)
        shades = []  # a blow turns it red, and it fades back in five steps: ROM 0x24EA5-0x24EC8
        for step in range(5):
            at = 0x20000 + int.from_bytes(data[RED_STEPS + 2 * step :][:2], "little")
            shades.append(normal[:1] + [decode_color(int.from_bytes(data[at + 2 * i :][:2], "little")) for i in range(6)] + normal[7:])
        self.pictures = {
            (kind, step): figure(data, FIGURES + kind, tiles, glow if kind in GLOW else colors)
            for step, colors in enumerate(shades)
            for kind in {*PARTS.values(), *GLOW}
        }

    def draw(self, screen: pygame.Surface, boss: Boss, left: int, top: int) -> None:
        step = min(4, (boss.flash + 1) // 2)
        for kind, x, y in boss.balls():
            picture, (across, down) = self.pictures[kind, step]
            screen.blit(picture, (int(x) - left - across, int(y) - top - down))
