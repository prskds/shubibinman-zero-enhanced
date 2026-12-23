"""The enemies, traps and bosses of level 6: the flying fortress.

How they look and what they do is from the longplay in docs/findings.md, 1870-2470 s.
Values marked PLACEHOLDER have not been measured.
"""
from __future__ import annotations

import math

import pygame

from .blocks import read_block
from .cave import Kage, Machine, Painter
from .effects import EFFECT_BLOCK, EFFECT_PALETTE, EffectPainter
from .enemies import LYING_FRAMES, Burst, Enemy, Missile, launch, length, pose
from .forest import Trap
from .hero import SOLID, World
from .museum import BossBase
from .pieces import Figures, Limbs, Movements
from .rom import load
from .sprites import GALKO, JET, VILLAIN, BOSS_PALETTE
from .tiles import decode_palette

BLUE_JET, KAGE_PALETTE = 0x2A1F7, 0x2A277
GIFT_PALETTE, VILLAIN_PALETTE, MOTH_PALETTE, WORM_PALETTE = 0x2A44D, 0x2A44D, 0x2A46D, 0x2A1B7
GIFT_BLOCK, MOTH_BLOCK, WORM_BLOCK = 31, 29, 32
GIFT_FIGURES, MOTH_FIGURES, BONE_FIGURES, SPARK_FIGURES = 0x2AA7A, 0x2A4B5, 0x2AE4D, 0x19319


class Jet(Enemy):
    """Hangs in the air above the floor, rises, and fires seven shots all round below it (ROM 0x0C055-0x0C36A)."""
    worth = 800
    sprites, palette = JET, BLUE_JET
    HURT, FLYING, LYING = 6, 6, 7
    box = (-8, 16, -30, 30)
    HEIGHT, HOVER_FRAMES, RISE_FRAMES, TURN_EVERY = 64, 220, 30, 16
    ANGLES, SHOT_FRAMES, SHOT_SPEED = range(70, 200, 20), 6, 2.0

    def _own_frame(self) -> int:
        return {"rise": 1, "fire": 2}.get(self.state, self.time // 6 % 2)

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "guard":
            if self.time % self.TURN_EVERY == 0:
                self._face(gap)
            floor = world.floor(self.x, self.y, self.y + 200)
            goal = (self.y if floor is None else floor - self.HEIGHT) + 4 * math.sin(self.time / 12)
            self.y += max(-1.0, min(1.0, goal - self.y))
            if self.time >= self.HOVER_FRAMES:
                self._enter("rise")
        elif self.state == "rise":
            if world.kind(self.x, self.y - 34) != SOLID:
                self.y -= 1
            if self.time >= self.RISE_FRAMES:
                self._enter("fire")
        else:
            number, rest = divmod(self.time, self.SHOT_FRAMES)
            if not rest and number <= len(self.ANGLES):
                self.missiles = [launch("ball", self.x, self.y - 20, -self.facing * self.ANGLES[number - 1], self.SHOT_SPEED)]
            if number > len(self.ANGLES):
                self._enter("guard")


class FireShape(Trap):
    """Balls of fire held in a ring, a bar, a square or a star. Its shape and what it does are read from the ROM."""

    painter = "fortress"
    TURN = 256  # angles are counted in parts of a turn, turning speeds in 256ths of those

    def __init__(self, x: float, y: float, balls: tuple = ((0, 255),), size: int = 100, angle: int = 0,
                 speed: int = 0, steps: tuple = (), again: int | None = None) -> None:
        super().__init__(x, y)
        self.balls, self.size, self.angle, self.speed = balls, size, float(angle), speed
        self.steps, self.again, self.step, self.waited = steps, again, 0, 0

    @property
    def points(self) -> list[tuple[float, float]]:
        found = []
        for angle, distance in self.balls:
            turn, far = math.tau * (angle + self.angle) / self.TURN, distance * self.size / 512  # ROM 0x2678B-0x26864
            found.append((self.x + far * math.sin(turn), self.y - far * math.cos(turn)))
        return found

    @property
    def harm(self) -> tuple:
        return tuple((x, y, 0) for x, y in self.points)

    def _act(self, target_x: float, target_y: float, world: World) -> None:
        self.angle = (self.angle + self.speed / 256) % self.TURN
        if self.step == len(self.steps):
            if self.again is None:
                return
            self.step = self.again
        what, value = self.steps[self.step]
        if what == "wait":
            self.waited += 1
            done = self.waited >= value
        elif what == "size":
            self.size += (value > self.size) - (value < self.size)
            done = self.size == value
        else:  # turns one part per frame until it stands at this angle, and then no longer
            self.speed = 0
            self.angle = (self.angle + (1 if self.angle < value else -1)) % self.TURN
            done = int(self.angle) == value
        if done:
            self.step, self.waited = self.step + 1, 0


class Cannon(Machine):
    """The gun at the end of the light halls. Its beam crosses the whole of them, over and over, and strikes everybody
    in its way, robots too (ROM 0x261DF-0x26397, 0x265FA-0x266A6)."""

    painter = "fortress"
    everywhere = True  # it never sleeps
    full, half, pushes, worth = 600, 32, False, 5000
    box = (0, 64, -32, 64)
    WAIT, OPEN, HOLD, SHUT = 100, 8, 60, 32
    DYING_FRAMES = 100
    LENGTH, THICK, DAMAGE = 0xA00, 64, 603

    @staticmethod
    def cells(world: World) -> set[tuple[int, int]]:
        """The map cells it fills; the way goes on behind it."""
        return {(column, row) for column in range(144, 148) for row in range(4, 10)}

    @property
    def light(self) -> int:
        """How thick the beam is just now."""
        time = self.time % (self.WAIT + self.OPEN + self.HOLD + self.SHUT) - self.WAIT
        if self.state != "on" or time < 0:
            return 0
        if time < self.OPEN:
            return (time + 1) * self.THICK // self.OPEN
        time -= self.OPEN + self.HOLD
        return self.THICK if time < 0 else self.THICK - 2 * time

    @property
    def solid(self) -> bool:
        return self.state == "on"

    @property
    def harm_box(self) -> tuple | None:
        time = self.time % (self.WAIT + self.OPEN + self.HOLD + self.SHUT) - self.WAIT - self.OPEN
        if self.state != "on" or not 0 <= time < self.HOLD:
            return None
        return self.x - self.LENGTH, self.y - self.THICK // 2, self.LENGTH, self.THICK

    def update(self, target_x: float, target_y: float, world: World) -> None:
        super().update(target_x, target_y, world)
        if self.state == "gone":
            world.opened |= self.cells(world)


class Collapse(Trap):
    """The fortress is falling apart: explosions all over the picture, which hurt nobody (ROM 0x22217-0x222BF)."""

    painter = "none"
    everywhere, shakes = True, True
    EVERY = 4


class Pillar(Machine):
    """One of five that hold up Galko's stage. It goes white and breaks (ROM 0x24456-0x24560)."""

    painter = "fortress"
    full, half, pushes = 2000, 8, False  # health: ROM 0x2445C
    box = (-8, 16, -112, 112)
    DYING_FRAMES = 120
    worth = 0

    def _die(self) -> None:
        if self.time % 8 == 1:
            self.puffs = [(self.x + self.time * 5 % 16 - 8, self.y - self.time * 13 % 112)]


class Galko(BossBase):
    """Walks about on a stage out of reach and throws presents. Break the pillars and she falls (ROM 0x23EAB-0x2409B)."""

    name, painter = "", "sprites"
    sprites, palette = GALKO, BOSS_PALETTE
    PLACES = (120, 168, 216, 264, 312)
    WALK, WALK_POSE_FRAMES, SPEED = (9, 10, 11, 10), 8, 1
    COLUMN, REACH, THROWS = 64, 256, 3
    TURN_FRAMES, WIND_FRAMES, THROW_FRAMES, STUN_FRAMES = 20, 16, 8, 100
    LYING = ((14, 200),) + ((5, 8), (6, 8)) * 4 + ((14, 60),)
    solid, pushes = False, False

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.pillars = [Pillar(place, 384) for place in self.PLACES]
        self.helpers = self.pillars
        self.broken, self.throws = 0, 0
        self.column = self.x // self.COLUMN
        self.speed_y, self.beaten_by = 0.0, 0
        self.state = "walk"
        self.blasts: list[tuple[float, float]] = []

    @property
    def frame(self) -> int:
        if self.state == "dead":
            return pose(self.LYING, self.time)
        fixed = {"stun": 15, "fall": 12, "turn": 0, "throw": 18, "wind": 0 if self.time < 8 else 17}
        return fixed.get(self.state, self.WALK[self.age // self.WALK_POSE_FRAMES % 4])

    def hit(self, damage: int, direction: int) -> None:
        pass

    @staticmethod
    def _clear(world: World, column: int, rows) -> None:
        world.opened |= {(column, row) for row in rows}

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self._tick()
        self.blasts, self.puffs = [], []
        broken = 0
        for pillar in self.pillars:
            if pillar.state == "gone":
                broken += 1
                self._clear(world, int(pillar.x // 16), range(17, 24))
        if broken > self.broken and self.state not in ("fall", "dead", "gone"):
            self.broken = broken
            self._enter("stun")
            if broken == len(self.pillars):
                self.beaten_by = self.pillars[-1].beaten_by
                self.blasts = [(x, 260) for x in self.PLACES]
                for column in range(5, 22):
                    self._clear(world, column, (16,))
                self._enter("fall")
        if self.state == "walk":
            self._walk(target_x, world)
        elif self.state == "wind":
            if self.time >= self.WIND_FRAMES:
                self.missiles = [Gift(self.x + 8 * self.facing, self.y - 16, target_x, target_y)]
                self._enter("throw")
        elif self.state == "throw":
            if self.time >= self.THROW_FRAMES:
                self.throws -= 1
                self._enter("wind" if self.throws else "walk")
        elif self.state in ("stun", "turn"):
            if self.time >= (self.STUN_FRAMES if self.state == "stun" else self.TURN_FRAMES):
                self._enter("walk")
        elif self.state == "fall":
            self.speed_y = min(10.0, self.speed_y + 5 / 16)
            self.y += self.speed_y
            if self.y >= 384:
                self.y = 384.0
                self._enter("dead")
        elif self.state == "dead" and self.time >= length(self.LYING):
            self._enter("gone")

    def _walk(self, target_x: float, world: World) -> None:
        if world.floor(self.x + 8 * self.facing, self.y, self.y) is None:
            self.facing = -self.facing
            self._enter("turn")
            return
        self.x += self.facing * self.SPEED
        gap = target_x - self.x
        if self.x // self.COLUMN != self.column and abs(gap) < self.REACH:
            self.column = self.x // self.COLUMN
            self.facing = 1 if gap > 0 else -1
            self.throws = self.THROWS
            self._enter("wind")


class BeamKage(Kage):
    """The last fight with Kagemaru. He has learned to throw a beam of light (2231-2248 s; ROM 0x15230, 0x153D4-0x154D0)."""

    palette = KAGE_PALETTE
    full = 2500  # ROM 0x149CF, the same as in the other two meetings
    BEAM_NEAR, BEAM_HEIGHT = (40, 140), (-30, 62)
    CHARGE_FRAMES, BEAM_FRAMES, FADE = 20, 70, 24
    GROWS, THICK = 15, 20  # pixels a frame, up to the edge of the picture

    @property
    def beam(self) -> tuple[float, float, float] | None:
        """How long it is, how thick, and how far above his feet its middle is."""
        if self.state != "beam":
            return None
        left = self.BEAM_FRAMES - self.time
        return min(400.0, self.time * self.GROWS), min(self.THICK, left), 20

    @property
    def harm(self) -> tuple:
        if not self.beam or self.time > self.BEAM_FRAMES - self.FADE:
            return ()
        far = self.beam[0]
        return tuple((self.x + self.facing * d, self.y - 20, 4) for d in range(16, int(far), 16))

    def _own_frame(self) -> int:
        if self.state == "charge":
            return 18 + self.time // 5 % 2
        return 23 if self.state == "beam" else super()._own_frame()

    def _run(self, gap: float, height: float, world: World) -> None:
        if not self._close(gap, height, self.NEAR) and self.BEAM_NEAR[0] <= gap * self.facing <= self.BEAM_NEAR[1] \
                and self.BEAM_HEIGHT[0] < height < self.BEAM_HEIGHT[1]:
            self.speed_x = 0.0
            self._enter("charge")
            return
        super()._run(gap, height, world)

    def _strike(self, gap: float, height: float, world: World) -> None:
        if self.state == "charge":
            if self.time >= self.CHARGE_FRAMES:
                self._enter("beam")
        elif self.state == "beam":
            if self.time >= self.BEAM_FRAMES:
                self._enter("land")
        else:
            super()._strike(gap, height, world)


class Capsule(BossBase):
    """The doctor's reactor: a glass wall first, then the core. He floats beside it on a disc of light, and steel
    moths keep coming (ROM 0x23244-0x23C80)."""

    name, painter, bar_width = "", "fortress", 83
    full = 2000  # ROM 0x23AE4; the wall has as much: 0x239AF
    WALL, CORE = (528, 208, 16, 144), (592, 224, 48, 96)
    WALL_FRAMES, CORE_FRAMES, AWAY_FRAMES = 120, 280, 120
    MOTHS, MOTH_EVERY, MOTH_X = 4, 50, (384, 496)
    pushes = False

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.wall = self.full
        self.breaking = 0  # frames since the wall was beaten
        self.rider = [float(self.WALL[0] + 40), 294.0]
        self.moths: list[Moth] = []
        self.made = 0
        self.new_enemies: list[Moth] = []
        self.blasts: list[tuple[float, float]] = []

    @property
    def part(self) -> tuple[int, int, int, int]:
        return self.WALL if self.wall else self.CORE

    @property
    def half(self) -> float:
        return self.part[2] / 2

    @property
    def box(self) -> tuple:
        left, top, width, height = self.part
        return (left - self.x, width, top - self.y, height)

    @property
    def solid(self) -> bool:
        return self.state == "wait" and (self.wall > 0 or self.breaking > self.WALL_FRAMES)

    @property
    def white(self) -> bool:
        return self.flash % 4 > 1

    def hit(self, damage: int, direction: int) -> None:
        self.flash = 10
        if self.wall:
            self.wall = max(0, self.wall - damage)
            return
        self.health = max(0, self.health - damage)
        if not self.health:
            self._enter("dead")

    def _explode(self, part: tuple[int, int, int, int]) -> None:
        left, top, width, height = part
        if self.age % 8 == 1:
            self.puffs = [(left + self.age * 13 % width, top + self.age * 29 % height)]

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self._tick()
        self.x = self.part[0] + self.part[2] / 2
        if self.breaking > self.WALL_FRAMES:
            world.opened |= {(self.WALL[0] // 16, row) for row in range(13, 22)}
        self.blasts, self.puffs, self.new_enemies = [], [], []
        self.moths = [moth for moth in self.moths if moth.state != "gone"]
        if self.state == "wait":
            self.rider[1] += max(-1.0, min(1.0, 286 + 8 * math.sin(math.tau * self.age * 2 / 256) - self.rider[1]))
            if not self.wall:
                self.breaking += 1
                if self.breaking < self.WALL_FRAMES:
                    self._explode(self.WALL)
            if self.age % self.MOTH_EVERY == 0 and len(self.moths) < self.MOTHS:
                self.made += 1
                self.new_enemies = [Moth(self.MOTH_X[self.made % 2], self.made)]
                self.moths += self.new_enemies
        elif self.state == "dead":
            for moth in self.moths:
                if moth.solid:
                    moth.hit(moth.health, 1)
            if self.time < self.CORE_FRAMES:
                self._explode(self.CORE)
            else:  # he gets away
                self.rider[0] -= 3
                self.rider[1] -= 2
            if self.time >= self.CORE_FRAMES + self.AWAY_FRAMES:
                self._enter("gone")


class IronFace(BossBase):
    """The doctor's machine, across the deck. Its head goes up and down and fires straight ahead
    (ROM 0x25280-0x2585C)."""

    name, painter, bar_width = "BOSS", "fortress", 83
    full = 1000  # ROM 0x252A3
    X, Y = 624, 384
    half, box, pushes = 40, (-50, 80, -96, 112), False
    POSES, PART_LIST, PARTS = 33, 0x2ADED, 9
    ENTER, IDLE = 0xB680, 0xB6AA
    ROUND = (0xB6B6, 0xB6B2, 0xB6AE, 0xB6B2, 0xB6AE, 0xB6B2)
    HEAD, SHOT_SPEED = 0x10, 8.0
    AIM_FRAMES, KICK_FRAMES = 24, 8
    DEAD_FRAMES, SHAKE_FRAMES = 190, 50
    COLUMNS, ROWS = range(34, 44), range(17, 24)  # where it is in the map

    def __init__(self, x: float, y: float) -> None:
        super().__init__(self.X, self.Y)
        data = load().data
        self.limbs = Limbs(Movements(data, read_block(data, self.POSES), self.PARTS, 0x20000), self.ENTER)
        self.limbs.play(self.ENTER)
        self.turn, self.shooting = 0, 0
        self.loose: dict[int, list[float]] = {}
        self.blasts: list[tuple[float, float]] = []

    @property
    def solid(self) -> bool:
        return self.state == "wait"

    @property
    def white(self) -> bool:
        return self.flash % 4 > 1

    def place(self, part: int) -> tuple[float, float]:
        if part in self.loose:
            return self.loose[part][0], self.loose[part][1]
        x, y = self.limbs.places[part]
        return self.x - x, self.y + y

    def hit(self, damage: int, direction: int) -> None:
        self.health = max(0, self.health - damage)
        self.flash = 10
        if not self.health:
            self._enter("dead")

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self._tick()
        self.blasts, self.puffs = [], []
        if self.state == "dead":
            self._fall_apart(world)
        elif self.state == "wait":
            if self.shooting:
                self.shooting += 1
                if self.shooting == self.AIM_FRAMES:
                    x, y = self.place(self.HEAD)
                    self.missiles = [Missile("bolt", x - 12, y - 4, -self.SHOT_SPEED, 0.0, 0.0)]
                elif self.shooting > self.AIM_FRAMES + self.KICK_FRAMES:
                    self.shooting = 0
                    self.limbs.play(self.ROUND[self.turn % len(self.ROUND)])
                    self.turn += 1
            else:
                self.limbs.step()
                if self.limbs.over:
                    self.shooting = 1

    def _fall_apart(self, world: World) -> None:
        if self.time % 6 == 1:
            self.puffs = [(self.x + self.time * 13 % 80 - 30, self.y - self.time * 17 % 100)]
        if self.time == self.SHAKE_FRAMES:
            self.loose = {part: [*self.place(part), 0.0] for part in self.limbs.places}
        for number, ball in enumerate(self.loose.values()):
            if self.time > self.SHAKE_FRAMES + number * 8 and ball[1] < self.Y:
                ball[2] += 0.125
                ball[1] = min(float(self.Y), ball[1] + ball[2])
        if self.time == self.DEAD_FRAMES - 20:
            world.opened |= {(column, row) for column in self.COLUMNS for row in self.ROWS}
        if self.time >= self.DEAD_FRAMES:
            self._enter("gone")


class Worm(BossBase):
    """What is left of the doctor: a head of bone in the ground, which sends out its young (ROM 0x25BCE-0x25E00)."""

    name, painter, bar_width = "BOSS", "fortress", 83
    full, ANGRY = 4000, 1000  # ROM 0x25BDA
    X, Y = 1296, 304
    HEAD_X, HEAD_Y = 1264, 336
    half, box, pushes = 24, (-24, 48, -80, 80), False
    LOOKS = (tuple((at, 5) for at in (0xBC, 0xFC, 0x13C, 0x17C, 0x1BC, 0x1FC, 0x23C, 0x27C, 0x2BC, 0x304, 0x34C, 0x394)) * 2
             + ((0x3DC, 4), (0x418, 4), (0x454, 4), (0x494, 4), (0x4D4, 4), (0x51C, 8)))
    CRACK = ((0x77C, 6), (0x790, 4), (0x7AC, 4))  # it breaks out of the rock
    YOUNG, YOUNG_EVERY, YOUNG_AT = 2, 100, (1312, 336)
    DEAD_FRAMES = 170

    def __init__(self, x: float, y: float) -> None:
        super().__init__(self.X + 24, self.Y + 80)
        self.young: list[Spawn] = []
        self.new_enemies: list[Spawn] = []
        self.speed_y, self.drop = 0.0, 0.0
        self.blasts: list[tuple[float, float]] = []

    @property
    def solid(self) -> bool:
        return self.state == "wait"

    @property
    def white(self) -> bool:
        return self.flash % 4 > 1

    @property
    def look(self) -> int:
        time = self.age * (2 if self.health < self.ANGRY else 1)
        return pose(self.LOOKS, time % length(self.LOOKS))

    def hit(self, damage: int, direction: int) -> None:
        self.health = max(0, self.health - damage)
        self.flash = 10
        if not self.health:
            self._enter("dead")

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self._tick()
        self.blasts, self.puffs, self.new_enemies = [], [], []
        self.young = [one for one in self.young if one.state != "gone"]
        if self.state == "dead":
            self.speed_y += 0.094
            self.drop += self.speed_y
            for one in self.young:
                if one.solid:
                    one.hit(one.health, 1)
            if self.time % 6 == 1:
                self.puffs = [(self.x - 30 + self.time * 13 % 90, self.y - self.time * 17 % 80)]
            if self.time == self.DEAD_FRAMES - 20:
                world.opened |= {(column, row) for column in range(78, 90) for row in range(16, 24)}
            if self.time >= self.DEAD_FRAMES:
                self._enter("gone")
        elif self.state == "wait" and self.age % self.YOUNG_EVERY == 0 and len(self.young) < self.YOUNG:
            self.new_enemies = [Spawn(*self.YOUNG_AT)]
            self.young += self.new_enemies


class Gift(Missile):
    """Flies straight at a hero; when it lands or touches one it jumps up, drops and goes off
    (ROM 0x240A6-0x243AF)."""

    FLIGHT, FLOOR, BLINK = 32, 384, 6

    def __init__(self, x: float, y: float, target_x: float, target_y: float) -> None:
        super().__init__("gift", x, y, (target_x - x) / self.FLIGHT, (target_y - 16 - y) / self.FLIGHT, 0.0)
        self.harmless, self.landed = True, 0

    def act(self, world: World, target) -> None:
        if self.landed:
            self.landed += 1
            self.burst = self.landed > self.BLINK
        elif self.kind == "gift":
            touched = target is not None and abs(target.x - self.x) < 16 and -8 < target.y - self.y < 35
            if self.y >= self.FLOOR or touched:
                self.y = min(self.y, float(self.FLOOR))
                self.kind, self.speed_x, self.speed_y, self.gravity = "grenade", 0.0, -5.0, 5 / 16
        elif self.speed_y > 0 and self.y >= self.FLOOR:
            self.y, self.speed_y, self.gravity, self.landed = float(self.FLOOR), 0.0, 0.0, 1


class Moth(Enemy):
    """Made of steel. Flies about, turning slowly to a hero, stops to charge, and fires (ROM 0x234B2-0x23730)."""
    worth = 0
    is_moth, pushes = True, False
    painter = "fortress"
    full, box = 100, (-8, 16, -8, 16)
    half = 8
    APPEAR, FLY_FRAMES, CHARGE_FRAMES, PAUSE = 40, 60, 32, 16
    TOP, TURN, SHOT_SPEED = 176, 2, 2.2

    def __init__(self, x: float, number: int) -> None:
        super().__init__(x, self.TOP)
        self.angle, self.speed = 40.0, 1.0 + number % 8 / 8
        self.awake, self.state = True, "appear"

    @property
    def solid(self) -> bool:
        return self.state in ("fly", "charge", "pause")

    @property
    def white(self) -> bool:
        return self.state == "charge" and self.time > self.CHARGE_FRAMES - 16 and self.time % 2 == 0

    @property
    def harm(self) -> tuple:
        return ((self.x, self.y, 0),) if self.solid else ()

    def _own_frame(self) -> int:
        return 0

    def hit(self, damage: int, direction: int) -> None:
        self.health = 0
        self._enter("lying")
        self.time = LYING_FRAMES - 1

    def _turn(self, gap: float, height: float, times: int) -> None:
        goal = math.atan2(gap, -(height - 15)) * 256 / math.tau % 256
        for _ in range(times):
            off = (goal - self.angle + 128) % 256 - 128
            self.angle = (self.angle + max(-self.TURN, min(self.TURN, off))) % 256

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "appear":
            self.y += 1
            if self.time >= self.APPEAR:
                self._enter("fly")
        elif self.state == "fly":
            self._turn(gap, height, 1)
            turn = math.tau * self.angle / 256
            x, y = math.sin(turn) * self.speed, -math.cos(turn) * self.speed
            if world.kind(self.x + x + math.copysign(8, x), self.y) != SOLID:
                self.x += x
            if world.kind(self.x, self.y + y + math.copysign(8, y)) != SOLID:
                self.y += y
            if self.time >= self.FLY_FRAMES:
                self._enter("charge")
        elif self.state == "charge":
            self._turn(gap, height, 3)
            if self.time >= self.CHARGE_FRAMES:
                self.missiles = [launch("spark", self.x, self.y, self.angle, self.SHOT_SPEED)]
                self._enter("pause")
        elif self.time >= self.PAUSE:
            self._enter("fly")


class Spawn(Enemy):
    """A crooked little thing that the bone worm sends out: creeps up to a hero and goes off (ROM 0x25E0C-0x26100)."""
    worth = 0
    painter, pushes = "fortress", False
    full, half, box = 100, 8, (-8, 16, -24, 24)
    APPEAR, SPEED, TURN = 40, 0.5, 160 / 256
    LASTS, BLINK, NEAR = 512, 28, 20

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.awake, self.state, self.angle = True, "appear", 192.0

    @property
    def solid(self) -> bool:
        return self.state == "creep"

    def _own_frame(self) -> int:
        return 0

    def hit(self, damage: int, direction: int) -> None:
        self.health -= damage
        if self.health <= 0:
            self._enter("lying")
            self.time = LYING_FRAMES - 1

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "appear":
            self.x -= 2
            self.y = min(380.0, self.y + 2)
            if self.time >= self.APPEAR:
                self._enter("creep")
        elif self.state == "creep":
            goal = math.atan2(gap, -(height - 4)) * 256 / math.tau % 256
            off = (goal - self.angle + 128) % 256 - 128
            self.angle = (self.angle + max(-self.TURN, min(self.TURN, off))) % 256
            turn = math.tau * self.angle / 256
            self.x += math.sin(turn) * self.SPEED
            self.y -= math.cos(turn) * self.SPEED
            self._face(gap)
            if self.time >= self.LASTS or abs(gap) < self.NEAR and abs(height) < 32:
                self._enter("swell")
        elif self.time >= self.BLINK:
            self.missiles = [Burst(self.x, self.y - 8)]
            self._enter("gone")


class FortressPainter(Painter):
    MOTH_AT = 0x10  # its 32 pictures, from flying straight up round to the right
    SPAWN_LOOKS = (0x6FC, 0x708, 0x714, 0x720, 0x72C, 0x738)

    def __init__(self, data: bytes, effects: EffectPainter) -> None:
        super().__init__()
        purple, red, blue, bone, fire = (
            decode_palette(data, n) for n in (0x2AA5A, GIFT_PALETTE, MOTH_PALETTE, WORM_PALETTE, EFFECT_PALETTE)
        )
        self.gifts, self.moths, self.bones = (
            Figures(data, table, read_block(data, block), colors)
            for table, block, colors in ((GIFT_FIGURES, GIFT_BLOCK, purple), (MOTH_FIGURES, MOTH_BLOCK, blue),
                                         (BONE_FIGURES, WORM_BLOCK, bone))
        )
        sparks = Figures(data, SPARK_FIGURES, read_block(data, EFFECT_BLOCK), fire)
        self.fires = self.burning(effects)
        self.missiles = {
            "gift": [self.gifts.get(n)[0] for n in (0x00, 0x64, 0x68, 0x6C)],
            "grenade": [self.gifts.get(n)[0] for n in (0x10, 0x14)],
            "spark": [sparks.get(n)[0] for n in (0x60, 0x64, 0x68, 0x6C)],
            "bolt": [self.bones.get(0xB8)[0]],
        }
        self.villain, self.villain_at = self.set_picture(data, VILLAIN, 0, decode_palette(data, VILLAIN_PALETTE))
        self.face_parts = self._parts(data)

    @staticmethod
    def _parts(data: bytes) -> dict[int, int]:
        """Which picture each part of the iron face has: ROM 0x2ADED."""
        found, at = {}, IronFace.PART_LIST
        while data[at + 1] != 0xFF:
            movement = 0x20000 + int.from_bytes(data[at + 4 : at + 6], "little")
            found[data[at]] = int.from_bytes(data[movement + 1 : movement + 3], "little")
            at += 6
        return found

    def _light(self, screen, x: int, y: int, width: int, height: int, warn: bool, time: int) -> None:
        """A see-through blue band; the SNES adds it to the picture."""
        x, width = max(0, x), min(screen.get_width(), x + width) - max(0, x)
        if width <= 0 or height <= 0:
            return
        if warn:
            if time % 8 < 4:
                screen.fill((30, 40, 160), (x, y + height // 2 - 1, width, 3), special_flags=pygame.BLEND_RGB_ADD)
            return
        shade = 150 if time % 4 < 2 else 120
        screen.fill((10, 40, shade), (x, y, width, height), special_flags=pygame.BLEND_RGB_ADD)
        screen.fill((40, 60, 80), (x, y + height // 4, width, max(1, height // 2)), special_flags=pygame.BLEND_RGB_ADD)

    def draw_mover(self, screen, mover, left: int, top: int) -> None:
        pass

    def beam(self, screen, kage: BeamKage, left: int, top: int) -> None:
        if kage.beam:
            far, thick, high = (int(n) for n in kage.beam)
            x = int(kage.x) - left + (16 if kage.facing > 0 else -16 - far)
            self._light(screen, x, int(kage.y) - top - high - thick // 2, far, thick, False, kage.time)

    def draw(self, screen: pygame.Surface, enemy, left: int, top: int) -> None:
        x, y = int(enemy.x) - left, int(enemy.y) - top
        if isinstance(enemy, FireShape):
            for px, py in enemy.points:
                self.put(screen, self.fires[enemy.time // 4 % 3], px - left, py - top)
        elif isinstance(enemy, Cannon):
            if enemy.light:
                start, end = max(0, x - enemy.LENGTH), min(screen.get_width(), x)
                if end > start:
                    self._light(screen, start, y - enemy.light // 2, end - start, enemy.light, False, enemy.time)
            if enemy.white or enemy.state == "dying" and enemy.time % 4 < 2:
                screen.fill((90, 90, 90), (x, y - 32, 56, 60), special_flags=pygame.BLEND_RGB_ADD)
        elif isinstance(enemy, Pillar):
            if enemy.white or enemy.state == "dying" and enemy.time % 2:
                screen.fill((255, 255, 255), (x - 7, y - 112, 14, 112))
        elif isinstance(enemy, Moth):
            if enemy.state != "appear" or enemy.time % 2:
                self.moths.draw(screen, self.MOTH_AT + 4 * (int(enemy.angle + 4) % 256 // 8), x, y, white=enemy.white)
        elif isinstance(enemy, Spawn):
            if enemy.state == "appear":
                looks = (0x754, 0x754, 0x758, 0x764, 0x770)
                self.bones.draw(screen, looks[min(4, enemy.time * 5 // enemy.APPEAR)], x, y)
            elif enemy.state != "swell" or enemy.time % 4 < 2:
                self.bones.draw(screen, self.SPAWN_LOOKS[enemy.time // 4 % 6], x, y, enemy.facing > 0)
        elif isinstance(enemy, Capsule):
            self._draw_capsule(screen, enemy, left, top)
        elif isinstance(enemy, IronFace):
            for part in enemy.limbs.order:
                px, py = enemy.place(part)
                if enemy.time % 2 or part not in enemy.loose:
                    self.bones.draw(screen, self.face_parts[part], px - left, py - top, True, enemy.white)
        elif isinstance(enemy, Worm):
            if enemy.age < 14:
                self.bones.draw(screen, pose(enemy.CRACK, enemy.age), enemy.X - left, enemy.HEAD_Y - top)
            if enemy.state == "wait" or enemy.time % 2:
                self.bones.draw(screen, enemy.look, enemy.HEAD_X - left, enemy.HEAD_Y + enemy.drop - top, white=enemy.white)

    def _draw_capsule(self, screen, boss: Capsule, left: int, top: int) -> None:
        if boss.white:
            x, y, width, height = boss.part
            if boss.wall:  # nothing shows that it is there until it is hit
                screen.fill((176, 180, 208), (x - left, y - top, width, height))
            else:
                screen.fill((110, 60, 60), (x - left, y - top, width, height), special_flags=pygame.BLEND_RGB_ADD)
        x, y = boss.rider
        self.moths.draw(screen, 0, x - left, y - top)
        ax, ay = self.villain_at
        picture = pygame.transform.flip(self.villain, True, False)
        screen.blit(picture, (int(x) - left - picture.get_width() + ax, int(y) - top - ay))
