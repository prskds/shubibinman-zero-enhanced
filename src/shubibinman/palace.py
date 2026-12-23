"""The enemies, traps and boss of level 5: the palace.

How they look and what they do is from the longplay in docs/findings.md, 1468-1801 s.
Values marked PLACEHOLDER have not been measured.
"""
from __future__ import annotations

import math

import pygame

from .blocks import read_block
from .cave import Painter
from .effects import EffectPainter
from .enemies import Enemy, Missile, length, pose
from .forest import ForestPainter, Trap
from .hero import SOLID, World
from .movers import KINDS, SOLID_BIT, Lift, Mover
from .museum import BossBase
from .pieces import Figures
from .sprites import RABBIT
from .tiles import decode_palette

ACROBAT_PALETTE, RABBIT_PALETTE, GOLD_PALETTE, MISSILE_PALETTE = 0x29DFB, 0x29E1B, 0x29E3B, 0x2A2F7
PALACE_BLOCK, MISSILE_BLOCK = 10, 28
ROCKET_FIGURES = 0x1E847


class Rabbit(Enemy):
    """Hops on the spot and turns to a hero; then it leaps up and throws a carrot from the top (ROM 0x0BA2E-0x0BD00)."""
    worth = 500
    sprites, palette = RABBIT, RABBIT_PALETTE
    HURT, FLYING, LYING = 6, 6, 2
    box = (-9, 18, -25, 25)
    HOP_Y, LEAP_Y, HOPS = -3.0, -5.0, 2
    AIM = ((0, 8), (1, 7), (2, 17), (7, 12))
    NOTICE_DISTANCE, CARROT_HEIGHT = 288, 29

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.hops, self.thrown = 0, False

    def _own_frame(self) -> int:
        if self.state == "aim":
            return pose(self.AIM, self.time)
        if self.state == "leap":
            return 4 if self.thrown else 3
        return 8 if self.state == "hop" and self.speed_y < 0 else 0

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "hop":
            if self._fly(world):
                self.hops += 1
                self._enter("guard")
        elif self.state == "aim":
            if self.time >= length(self.AIM):
                self.speed_x, self.speed_y, self.thrown = 0.0, self.LEAP_Y, False
                self._enter("leap")
        elif self.state == "leap":
            landed = self._fly(world)
            if self.speed_y >= 0 and not self.thrown:
                self.thrown = True
                self.missiles = [Carrot(self.x, self.y - self.CARROT_HEIGHT, self.facing)]
            if landed:
                self.hops = 0
                self._enter("guard")
        elif abs(gap) <= self.NOTICE_DISTANCE and self.time >= 4:
            self._face(gap)
            if self.hops >= self.HOPS:
                self._enter("aim")
            else:
                self.speed_x, self.speed_y = 0.0, self.HOP_Y
                self._enter("hop")


class Acrobat(Enemy):
    """Somersaults at a hero, or over one, turns round and kicks (ROM 0x129E8-0x12B0C)."""
    worth = 1000
    full = 800  # ROM 0x128F5
    sprites, palette = RABBIT, ACROBAT_PALETTE
    HURT, FLYING, LYING = 22, 22, 23
    FLIP = ((21, 14), (19, 5), (20, 5), (18, 14), (21, 8))
    KICK = ((13, 8), (14, 8), (10, 10))  # after every landing
    FLIP_X, FLIP_Y = 2.5, -6.0
    STAND_FRAMES, NOTICE_DISTANCE = 4, 288
    box, reach, strikes = (-8, 16, -30, 30), 21, ((21, -19),)

    def _own_frame(self) -> int:
        if self.state == "kick":
            return pose(self.KICK, self.time)
        if self.state == "flip":
            return pose(self.FLIP, self.time)
        return 10

    @property
    def striking(self) -> bool:
        return self.state == "kick" and self.frame == 14

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "flip":
            if self._fly(world):
                self._face(gap)
                self._enter("kick")
        elif self.state == "kick":
            if self.time >= length(self.KICK):
                self._enter("guard")
        elif abs(gap) <= self.NOTICE_DISTANCE and self.time >= self.STAND_FRAMES:
            self._face(gap)
            for way in (self.FLIP_X, self.FLIP_X / 2, 0.0):  # ours: it does not jump into a pit
                ahead = self.x + self.facing * way * 38
                if world.floor(ahead, self.y - 56, self.y + 64) is not None and not world.burns(ahead, self.y + 16):
                    self.speed_x, self.speed_y = self.facing * way, self.FLIP_Y
                    self._enter("flip")
                    return


class Guillotine(Trap):
    """The blade drops until it meets the floor, and is pulled up again; those further right are later
    (ROM 0x1328A-0x13355). x, y is the blade itself; the frame is in the map."""

    painter = "palace"
    ROUND, FALL, RISE = 64, 10, 2

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.falling = False

    @property
    def harm_box(self) -> tuple | None:
        return (self.x - 4, self.y - 8, 8, 16) if self.falling else None

    def _act(self, target_x: float, target_y: float, world: World) -> None:
        if self.falling:
            if world.kind(self.x, self.y) & SOLID:
                self.falling = False
            else:
                self.y += self.FALL
            return
        if not world.kind(self.x, self.y - 16) & SOLID:
            self.y -= self.RISE
        self.falling = world.clock % self.ROUND == int(self.x) // 8 % self.ROUND


class Hover(Mover):
    """A purple platform held up by jets of air. It glides from wall to wall (ROM 0x131C3-0x1321A)."""

    width, kind, painter = 64, "hover", "palace"
    DEEP, SPEED, TURN = 15, 1.0, 0.3125

    def __init__(self, x: float, y: float, phase: float = 0.0) -> None:
        super().__init__(x, y, phase)
        self.speed, self.way = 0.0, -1
        self.ends = self.x, self.x  # of its left edge

    def _height(self) -> int:
        return round(self.y) - self.DEEP

    def settle(self, world) -> None:
        def free(x: float) -> bool:
            return not world.kind(x, self.y - 8) & SOLID_BIT

        left, right = self.x, self.x
        while free(left):
            left -= 1
        while free(right + self.width):
            right += 1
        self.ends = left, right

    @property
    def span(self) -> tuple[float, float]:
        return self.ends[0], self.ends[1] + self.width

    def step(self, ridden: bool) -> None:
        super().step(ridden)
        goal = self.way * self.SPEED
        self.speed += max(-self.TURN, min(self.TURN, goal - self.speed))
        self.dx = self.speed
        self.x += self.speed
        if self.way < 0 and self.x <= self.ends[0]:
            self.way = 1
        elif self.way > 0 and self.x >= self.ends[1]:
            self.way = -1


class HoverLift(Lift):
    """The same platform, going up and down (ROM 0x1321B-0x13258)."""

    width, kind, painter = Hover.width, "hover lift", "palace"


KINDS["hover"], KINDS["hover lift"] = Hover, HoverLift


class Meke(BossBase):
    """A machine with a man's face, high up on the wall. The way up is on its own rockets (ROM 0x17340-0x17800)."""

    name, painter, bar_width = "MEKE", "palace", 203
    full, WEAK_AT = 2400, (1800, 1200, 600)  # ROM 0x17369; it loses a part of its armour at each
    half, box, pushes = 24, (-24, 48, -24, 48), False
    GATES = (256, 304, 320, 288)
    # height of the opening, and when it fires, counted from the start of each row: ROM 0x1E62E
    ROWS = (
        ((272, 120), (288, 120), (304, 120), (368, 250), (352, 250), (336, 250), (272, 400), (288, 400), (352, 400),
         (368, 400), (304, 550), (320, 550), (336, 550)),
        ((368, 144), (336, 208), (304, 272), (272, 336), (288, 400), (320, 464), (352, 528)),
        ((320, 144), (336, 192), (304, 192), (352, 240), (288, 240), (368, 288), (272, 288)),
    )
    BREAK_FRAMES = 30

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.new_movers: list[Mover] = []
        self.rockets: list[Rocket] = []
        self.blasts: list[tuple[float, float]] = []
        self.row, self.place, self.clock, self.late = 0, 0, 0, 0
        self.breaking = 0
        self.gates = [Gate(y, self._next()) for y in self.GATES]

    def _next(self) -> tuple[int, int]:
        """The next entry of the rows: a height, and how long from now."""
        if self.place == len(self.ROWS[self.row]):
            self.late += self.ROWS[self.row][-1][1]
            self.row, self.place = (self.row + 1) % len(self.ROWS), 0
        y, time = self.ROWS[self.row][self.place]
        self.place += 1
        return y, self.late + time - self.clock

    @property
    def solid(self) -> bool:
        return self.state == "wait"

    @property
    def harm(self) -> tuple:
        return tuple((rocket.nose + 8, rocket.y + 8, 0) for rocket in self.rockets) if self.state == "wait" else ()

    def hit(self, damage: int, direction: int) -> None:
        before = self.health
        self.health = max(0, self.health - damage)
        self.flash = 10
        if any(self.health < level <= before for level in self.WEAK_AT):
            self.breaking = self.BREAK_FRAMES
        if not self.health:
            self._enter("dead")

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self._tick()
        self.new_movers, self.blasts, self.puffs = [], [], []
        self.rockets = [rocket for rocket in self.rockets if not rocket.over]
        if self.breaking or self.state == "dead":
            self.breaking = max(0, self.breaking - 1)
            if self.age % 8 == 1:
                self.puffs = [(self.x + self.age * 7 % 44 - 22, self.y - self.age * 11 % 48 + 24)]
        if self.state == "dead" and self.time >= self.BREAK_FRAMES * 3:
            self._enter("gone")
        if self.state != "wait":
            return
        self.clock += 1
        for number, gate in enumerate(self.gates):
            if gate.step():
                self.rockets.append(gate.rocket)
                self.new_movers.append(gate.rocket)
            if gate.done:
                self.gates[number] = Gate(gate.y, self._next())


class Carrot(Missile):
    """Bounces along the floor until its fuse has burnt down (ROM 0x0BC05-0x0BD00)."""

    FUSE, HURRY = 180, 80

    def __init__(self, x: float, y: float, way: int) -> None:
        super().__init__("carrot", x, y, way * 3.0, -5.0, 5 / 16)
        self.harmless = True  # only the explosion hurts

    def act(self, world: World, target) -> None:
        if world.kind(self.x + math.copysign(7, self.speed_x), self.y - 7) == SOLID:
            self.speed_x = -self.speed_x
        floor = world.floor(self.x, self.y - self.speed_y, self.y) if self.speed_y > 0 else None
        if floor is not None:
            self.y, self.speed_y, self.speed_x = float(floor), -self.speed_y / 2, self.speed_x / 2
        self.burst = self.time >= self.FUSE


class Rocket(Mover):
    """Can be ridden; its point hurts (ROM 0x176BA-0x1775C)."""

    width, kind, painter = 48, "rocket", "palace"
    START, FASTER, FASTEST = 1.0, 1 / 256, 3.0

    def __init__(self, x: float, y: float) -> None:
        self.nose, self.speed = float(x), self.START
        super().__init__(x + 16, y - 8)

    def _height(self) -> int:
        return round(self.y)

    def step(self, ridden: bool) -> None:
        super().step(ridden)
        self.speed = min(self.FASTEST, self.speed + self.FASTER)
        self.dx = -self.speed
        self.x += self.dx
        self.nose += self.dx
        self.over = self.nose < -80


class Gate:
    """One of four openings that slide up and down the wall (ROM 0x17592-0x17690)."""

    X, SPEED, CLEAR = 400, 3, 64
    OPENING = (0x268, 0x248, 0x228, 0x204, 0x1E0)
    POSE_FRAMES = 3

    def __init__(self, y: int, plan: tuple[int, int]) -> None:
        self.y, self.plan, self.wait = float(y), plan, plan[1]
        self.open = 0  # frames of opening so far
        self.rocket: Rocket | None = None

    @property
    def picture(self) -> int:
        return self.OPENING[min(4, self.open // self.POSE_FRAMES)]

    def step(self) -> bool:
        """True when it fires."""
        self.wait -= 1
        goal = self.plan[0]
        if self.y != goal:
            self.y += max(-self.SPEED, min(self.SPEED, goal - self.y))
        elif self.wait <= 0 and self.rocket is None:
            self.open += 1
            if self.open >= 4 * self.POSE_FRAMES:
                self.rocket = Rocket(self.X, self.y)
                return True
        elif self.rocket and self.rocket.nose + self.CLEAR < self.X:
            self.open -= 1
        return False

    @property
    def done(self) -> bool:
        return self.rocket is not None and self.open <= 0


class PalacePainter(Painter):
    def __init__(self, data: bytes) -> None:
        super().__init__()
        rabbit, gold, green = (decode_palette(data, n) for n in (RABBIT_PALETTE, GOLD_PALETTE, MISSILE_PALETTE))
        palace, rockets = read_block(data, PALACE_BLOCK), read_block(data, MISSILE_BLOCK)
        cut = EffectPainter._picture
        self.missiles = {"carrot": [cut(palace, rabbit, 0x68, 2, 2), cut(palace, rabbit, 0x6A, 2, 2)]}
        self.rockets = Figures(data, ROCKET_FIGURES, rockets, green)
        self.blade = self._blade(cut(palace, gold, 0x00, 2, 4))
        self.hover = ForestPainter._mirrored(cut(palace, gold, 0x03, 5, 2), 32)
        self.air = [cut(palace, gold, 0x08, 2, 2), cut(palace, gold, 0x0A, 2, 2)]

    @staticmethod
    def _blade(half: pygame.Surface) -> pygame.Surface:
        """The left half is in the ROM; the edge goes on to the right."""
        whole = pygame.Surface((24, 32), pygame.SRCALPHA)
        whole.blit(half, (16, 13), (8, 16, 8, 16))
        whole.blit(half, (0, 16), (0, 16, 16, 16))
        whole.blit(half, (4, 0), (0, 0, 16, 16))  # the rope
        return whole

    def draw_missile(self, screen: pygame.Surface, missile: Missile, left: int, top: int) -> bool:
        if isinstance(missile, Carrot):  # its fuse burns down
            left_over = missile.FUSE - missile.time
            if left_over < missile.HURRY and left_over // (2 if left_over < 30 else 4) % 2:
                return True
        return super().draw_missile(screen, missile, left, top)

    def draw_mover(self, screen: pygame.Surface, mover: Mover, left: int, top: int) -> None:
        x, y = int(mover.x) - left, mover.top - top
        if isinstance(mover, (Hover, HoverLift)):
            screen.blit(self.hover, (x, y))
            air = self.air[mover.time // 4 % 2]
            if mover.time % 4 < 2:  # it flickers, so that one can see through it
                screen.blit(air, (x + 4, y + 14))
                screen.blit(air, (x + 44, y + 14))
            return
        flame = (0x84, 0xA4, 0xC4, 0xE4, 0x104, 0x124, 0x144, 0x164)[mover.time // 3 % 8]
        clip = screen.get_clip()
        screen.set_clip((0, 0, max(0, Gate.X + 4 - left), screen.get_height()))
        self.rockets.draw(screen, flame, mover.nose - left, mover.top + 8 - top, True)
        screen.set_clip(clip)

    def draw(self, screen: pygame.Surface, enemy, left: int, top: int) -> None:
        if isinstance(enemy, Guillotine):
            screen.blit(self.blade, (int(enemy.x) - 12 - left, int(enemy.y) + 8 - self.blade.get_height() - top))
        elif isinstance(enemy, Meke):
            for gate in enemy.gates:
                self.rockets.draw(screen, gate.picture, gate.X - left, gate.y - top, True)
