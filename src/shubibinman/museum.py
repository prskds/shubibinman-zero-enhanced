"""The enemies and bosses of level 2: the museum and the aquarium.

How they look and what they do is from video B, 347-670 s; see docs/findings.md.
"""
from __future__ import annotations

import math

import pygame

from .blocks import read_block
from .effects import EFFECT_BLOCK, EFFECT_PALETTE, EffectPainter
from .enemies import HEAVY, LYING_FRAMES, Enemy, Missile, launch, length, pose
from .hero import PLATFORM, SOLID, World
from .pieces import Figures
from .sprites import DINOSAUR, HERO_PALETTE, NINJA
from .tiles import decode_palette

DINOSAUR_PALETTE, IDOL_PALETTE, NINJA_PALETTE = 0x29795, 0x29775, 0xC58CB
POT_BLOCK, OCTOPUS_BLOCK = 6, 23
OCTOPUS_PALETTE, WATER_PALETTE = 0x1DCEA, 0x1DCCA
OCTOPUS_FIGURES = 0x1DA46


class Flame(Missile):
    """Sinks to the ground and creeps along it, each a little differently: ROM 0x0AA9E-0x0AC72."""

    SLOWING, LIFT, TURN = 1 / 32, 1 / 64, 43 / 512 * math.tau

    def __init__(self, x: float, y: float, way: int, number: int) -> None:
        angle = number * self.TURN
        super().__init__("flame", x, y, 2 * way + math.sin(angle) / 4, 1 - math.cos(angle) / 4, -self.LIFT)

    def update(self) -> None:
        self.speed_x = max(0.0, abs(self.speed_x) - self.SLOWING) * (1 if self.speed_x > 0 else -1)
        super().update()

    def act(self, world: World, target) -> None:
        if world.kind(self.x, self.y + 1) & PLATFORM:
            self.y, self.speed_y = self.y - 1, 0.0


class Dinosaur(Enemy):
    """Walks up to a hero, stops, and breathes fire that dies down a short way in front of it (ROM 0x0A9AD-0x0AC7B)."""
    worth = 700
    full = 600  # ROM 0x0A8BF
    sprites, palette = DINOSAUR, DINOSAUR_PALETTE
    HURT, FLYING, LYING = 8, 6, 9
    WALK_SPEED, FIRE_DISTANCE, NOTICE_DISTANCE = 1.19, 60, 288
    WALK, WALK_POSE_FRAMES = (1, 2, 1, 0), 10
    WARM_UP = ((6, 10), (3, 13)) + ((4, 3), (3, 3)) * 4 + ((4, 3),)  # its throat glows first
    FIRE_FRAMES, COOL_FRAMES = 100, 50
    FLAME_FRAMES = 4  # a new flame this often
    flames = 0  # breathed so far

    def _own_frame(self) -> int:
        if self.state == "warm":
            return pose(self.WARM_UP, self.time)
        if self.state in ("fire", "cool"):
            return 5
        return self.WALK[self.time // self.WALK_POSE_FRAMES % 4] if self.state == "walk" else 1

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "warm":
            if self.time >= length(self.WARM_UP):
                self._enter("fire")
        elif self.state == "fire":
            if self.time % self.FLAME_FRAMES == 0:
                self.flames += 1
                self.missiles = [Flame(self.x + self.facing * 8, self.y - 16, self.facing, self.flames)]
            if self.time >= self.FIRE_FRAMES:
                self._enter("cool")
        elif self.state == "cool":
            if self.time >= self.COOL_FRAMES:
                self._enter("guard")
        elif abs(gap) <= self.NOTICE_DISTANCE:
            self._face(gap)
            if abs(gap) < self.FIRE_DISTANCE or not self._walk(self.WALK_SPEED, world):
                self._enter("warm")
            elif self.state != "walk":
                self._enter("walk")


class Idol(Enemy):
    """A clay figure that floats to and fro, turning, and whirls (ROM 0x0A44F-0x0A6BA)."""

    sprites, palette = DINOSAUR, IDOL_PALETTE  # its frames are in the dinosaur's set
    HURT, FLYING, LYING = 10, 14, 10
    full = 100  # ROM 0x0A3B9
    box = (-8, 16, -30, 30)
    TURN = tuple(range(10, 19))
    TURNING, WHIRL_FRAMES, SPEEDING = 40, 56, 36
    SPEED, START = 2.0, 0.1875
    strikes = ((0, -24), (0, -8))
    leaves_body = False

    def _own_frame(self) -> int:
        if self.state == "whirl":
            return 19 + self.time // 3 % 2
        return self.TURN[self.time // (4 if self.state == "guard" else 2) % len(self.TURN)]

    @property
    def striking(self) -> bool:
        return self.state == "whirl"

    def hit(self, damage: int, direction: int) -> None:
        self.health -= damage
        self.speed_x = 0.0
        if self.health <= 0:  # it breaks to pieces where it is
            self._enter("lying")
            self.time = LYING_FRAMES - 1

    def _act(self, gap: float, height: float, world: World) -> None:
        self.speed_x += self.facing * self.START
        self.speed_x = max(-self.SPEED, min(self.SPEED, self.speed_x))
        if world.kind(self.x + self.speed_x + self.facing * 8, self.y - 15) == SOLID:
            self.facing, self.speed_x = -self.facing, 0.0
        else:
            self.x += self.speed_x
        lasts, then = {"guard": (self.TURNING, "faster"), "faster": (self.SPEEDING, "whirl"),
                       "whirl": (self.WHIRL_FRAMES, "slower"), "slower": (self.SPEEDING, "guard")}[self.state]
        if self.time >= lasts:
            self._enter(then)


class Pot(Enemy):
    """Comes up out of a metal plate in the floor and spits bubbles."""
    worth = 300
    painter = "museum"
    box = (-10, 20, -32, 32)
    PERIOD, SHUT_FRAMES, SPIT_AFTER = 102, 51, 30  # ROM 0x0AFC0-0x0B006, whether anybody is near or not
    RISE_FRAMES = 10
    BUBBLE_X, BUBBLE_Y, BUBBLE_GRAVITY = 1.0, -3.0, 0.082  # one each way
    RISE = 16  # how far it goes up

    @property
    def up(self) -> int:
        """How far it has come out, in pixels, beyond its lid."""
        if self.state != "guard":
            return self.RISE
        time = self.time % self.PERIOD - self.SHUT_FRAMES
        if time < 0:
            return 0
        return max(0, min(self.RISE, time * self.RISE // self.RISE_FRAMES,
                          (self.PERIOD - self.SHUT_FRAMES - time) * self.RISE // self.RISE_FRAMES))

    @property
    def open(self) -> bool:
        return self.state == "guard" and 0 <= self.time % self.PERIOD - self.SHUT_FRAMES - self.SPIT_AFTER + 6 < 14

    def _own_frame(self) -> int:
        return 0

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.time % self.PERIOD == self.SHUT_FRAMES + self.SPIT_AFTER:
            self.missiles = [Missile("bubble", self.x, self.y - 32, way * self.BUBBLE_X, self.BUBBLE_Y, self.BUBBLE_GRAVITY)
                             for way in (-1, 1)]


class Door:
    """A green door across a tunnel. It has to be broken down (589-592 s)."""

    is_boss, striking, fist, white, painter = False, False, None, False, "map"
    half, high, tall = 8, 24, 48

    def __init__(self, x: float, y: float) -> None:
        self.x, self.y = float(x), float(y)
        self.health = 300  # ROM 0x1D071
        self.state = "shut"  # shut, breaking, gone
        self.missiles: list[Missile] = []

    @property
    def solid(self) -> bool:
        return self.state == "shut"

    def cells(self, world: World) -> set[tuple[int, int]]:
        """The map cells it fills: up from the floor to the ceiling."""
        column, row = int(self.x // 16), int(self.y // 16) - 1
        found = set()
        while world.kind(column * 16, row * 16) == SOLID and world.kind(column * 16 - 16, row * 16) != SOLID:
            found.add((column, row))
            row -= 1
        return found

    def hit(self, damage: int, direction: int) -> None:
        self.health -= damage
        if self.health <= 0:
            self.state = "breaking"

    def update(self, target_x: float, target_y: float, world: World) -> None:
        if self.state == "breaking":
            world.opened |= self.cells(world)
            self.state = "gone"


class Post(Door):
    """A cracked pillar in the castle that can be broken through (ROM 0x13B89, kinds 2 to 5)."""

    half = 16

    def cells(self, world: World) -> set[tuple[int, int]]:
        column, row = int(self.x // 16) - 1, int(self.y // 16) - 3
        return {(column + x, row + y) for x in range(2) for y in range(3)}


class BossBase:
    """What the scene needs to know about a boss."""

    is_boss, white, striking, fist = True, False, False, None
    worth = 0  # points for whoever beats it; most give something to both heroes instead, see demo.py
    name, bar_width = "", 80  # one for every step of the bar: ROM 0x1D43F-0x1ED01
    health = full = 1

    def __init__(self, x: float, y: float) -> None:
        self.x, self.y = float(x), float(y)
        self.facing = -1
        self.health = self.full
        self.state, self.time, self.age, self.flash = "wait", 0, 0, 0
        self.missiles: list[Missile] = []

    @property
    def bar(self) -> float:
        return min(self.health / self.full, self.age / self.bar_width)

    def _enter(self, state: str) -> None:
        self.state, self.time = state, 0

    def _tick(self) -> None:
        self.time += 1
        self.age += 1
        self.flash = max(0, self.flash - 1)
        self.missiles = []


class Fighter(BossBase, Enemy):
    """A boss who fights like the heroes: what being hit does to him (ROM 0x146D4-0x14870, the same for all four)."""

    KNOCK_X, KNOCK_Y, BOUNCE_Y, SLOW = 2.0, -5.0, -2.0, 0.125
    FLINCH_FRAMES, LYING_FRAMES, DYING_FRAMES = 11, 10, 1  # the fight is over as soon as he lies still: ROM 0x1486E
    SAFE = 30  # nothing hurts him for so long after getting up
    HURT_POSES = {"flinch": 27, "knocked": 32, "beaten": 32, "lying": 31, "gone": 31}

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.speed_x = self.speed_y = 0.0
        self.state = "leap"
        self.safe, self.bounces = 0, 0

    @property
    def solid(self) -> bool:
        return not self.safe and self.state not in ("knocked", "beaten", "lying", "gone")

    @property
    def white(self) -> bool:
        return self.state == "lying" and not self.health and self.time % 4 < 2

    def hit(self, damage: int, direction: int) -> None:
        self.health = max(0, self.health - damage)
        self.facing = -direction
        self.speed_x = self.speed_y = 0.0
        if self.health and not (damage >= HEAVY if self.heavy is None else self.heavy):
            self._enter("flinch")
            return
        self.speed_x, self.speed_y, self.bounces = direction * self.KNOCK_X, self.KNOCK_Y, 0
        self._enter("knocked" if self.health else "beaten")

    def _suffer(self, world: World) -> bool:
        """Goes on being hurt; True while he is."""
        if self.state == "flinch":
            if self.time >= self.FLINCH_FRAMES:
                self._recover()
        elif self.state in ("knocked", "beaten"):
            if self.bounces < 2:
                if self._fly(world):
                    self.bounces += 1
                    self.speed_x, self.speed_y = self.speed_x / 2, self.BOUNCE_Y
            else:
                way = 1 if self.speed_x > 0 else -1
                self.speed_x = way * max(0.0, abs(self.speed_x) - self.SLOW)
                if not world.blocked(self.x + self.speed_x, self.y):
                    self.x += self.speed_x
                if not self.speed_x:
                    self._enter("lying")
        elif self.state == "lying":
            if self.health and self.time >= self.LYING_FRAMES:
                self.safe = self.SAFE
                self._get_up()
            elif not self.health and self.time >= self.DYING_FRAMES:
                self._enter("gone")
        else:
            return self.state == "gone"
        return True

    def _recover(self) -> None:
        self._enter("land")

    def _get_up(self) -> None:
        self._enter("land")

    @staticmethod
    def _stands(world: World, x: float, y: float) -> bool:
        return world.floor(x, y, y) is not None


class Ninja(Fighter):
    """The fighter in the big hall: runs at a hero and lunges, or leaps after them (ROM 0x141B3-0x146D0).

    The translation in video B calls him Kagemaru.
    """
    worth = 3000
    name = "KAGE"
    sprites, palette = NINJA, NINJA_PALETTE
    full = 2000  # ROM 0x1413A
    RUN, RUN_POSE_FRAMES = (26, 27, 28, 27), 7
    RUN_SPEED, START_SPEED, LEAP_Y = 2.5, 0.3125, -6.0
    LEAP_SPEED, SHORT_SPEED = 2.0, 1.0  # the second beside a wall
    LAND, STANCE, LEAP = ((25, 4), (24, 7)), 24, 29
    STANCE_FRAMES = 9
    NEAR, NEAR_HEIGHT = 54, (-20, 22)  # he strikes at a hero this close
    WIND = ((33, 5), (35, 2), (33, 4))
    LUNGE, LUNGE_SPEED, LUNGE_SLOW, RECOVER_FRAMES = 34, 5.0, 0.25, 8
    strikes = ((27, -20),)
    LUNGES_OFF = True  # at an edge, with a hero below: strikes and flies off it (ROM 0x1435F), or just runs on

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.pace = 0.0  # how fast he keeps moving in the air
        self.kick = False  # jumps again off the wall behind him
        self.seeks = False  # turns to a hero when he has landed
        self.tried: float | None = None  # where he last leapt from: he does not try twice

    @property
    def striking(self) -> bool:
        return self.state == "lunge"

    @property
    def frame(self) -> int:
        if self.state in self.HURT_POSES:
            return self.HURT_POSES[self.state]
        if self.state == "run":
            return self.RUN[self.time // self.RUN_POSE_FRAMES % 4]
        if self.state == "land":
            return pose(self.LAND, self.time)
        return self._own_frame()

    def _own_frame(self) -> int:
        if self.state == "wind":
            return pose(self.WIND, self.time)
        return {"leap": self.LEAP, "lunge": self.LUNGE}.get(self.state, self.STANCE)

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self._tick()
        self.safe = max(0, self.safe - 1)
        if self._suffer(world):
            return
        gap, height = target_x - self.x, target_y - self.y
        if self.state == "leap":
            self._leap(world)
        elif not self._stands(world, self.x, self.y):
            self.pace, self.speed_y = self.speed_x, 0.0
            self._enter("leap")
        elif self.state == "land":
            if self.seeks:
                self._face(gap)
                self.seeks = False
            if self.time >= length(self.LAND):
                self.speed_x = 0.0
                self._enter("run")
        elif self.state == "run":
            self._run(gap, height, world)
        elif self.state == "stance":
            if self.time >= self.STANCE_FRAMES:
                self._enter("land")
        else:
            self._strike(gap, height, world)

    def _leap(self, world: World) -> None:
        if self.pace:
            self.speed_x = self.pace
        if self.speed_y < 0 and world.kind(self.x, self.y - 36) == SOLID:
            self.speed_y = 0.0  # the ceiling
        if self.kick and self.speed_y >= 0 and world.blocked(self.x + self.pace * 4, self.y):
            self.kick, self.pace, self.speed_y = False, self.facing * self.LEAP_SPEED, self.LEAP_Y
        if self._fly(world):
            self.kick, self.pace, self.speed_x = False, 0.0, 0.0
            self._enter("land")

    def _close(self, gap: float, height: float, far: float) -> bool:
        return 0 <= gap * self.facing <= far and self.NEAR_HEIGHT[0] < height < self.NEAR_HEIGHT[1]

    def _run(self, gap: float, height: float, world: World) -> None:
        if self._close(gap, height, self.NEAR):
            if not self._wall(world, 22):
                self._attack(gap, height)
            elif self.tried == self.x:
                self._turn()
            else:
                self._jump(self.SHORT_SPEED)
            return
        goal = self.facing * self.RUN_SPEED
        self.speed_x += max(-self.START_SPEED, min(self.START_SPEED, goal - self.speed_x))
        step = self.x + self.speed_x
        if not world.blocked(step, self.y):
            self.x = step
        if world.blocked(step, self.y) or not self._stands(world, self.x + self.facing * 12, self.y):
            self._choose(gap, height, world)

    def _wall(self, world: World, far: float) -> bool:
        return world.kind(self.x + self.facing * far, self.y - 8) == SOLID

    def _choose(self, gap: float, height: float, world: World) -> None:
        """At a wall or an edge: which way now?"""
        ahead, below, above = gap * self.facing > 0, height > 20, height < -20
        touching, fresh = world.blocked(self.x + self.facing * 3, self.y), self.tried != self.x
        if ahead and below and not self._wall(world, 22):
            self.seeks = True
            if self.LUNGES_OFF:
                self._enter("wind")
        elif ahead and not below and fresh:
            self._jump(self.SHORT_SPEED if touching and not above else self.LEAP_SPEED)
        elif not ahead and below and not touching:
            self.seeks = True
        elif not ahead and above and fresh:
            self.facing = -self.facing
            if world.kind(self.x - self.facing * 22, self.y - 8) == SOLID:
                self._jump(-self.SHORT_SPEED)
                self.kick = True
            else:
                self._jump(self.LEAP_SPEED)
        else:
            self._turn()

    def _turn(self) -> None:
        self.tried = None
        self.facing = -self.facing
        self.speed_x = 0.0
        self._enter("stance")

    def _jump(self, speed: float) -> None:
        self.tried, self.pace, self.speed_y = self.x, self.facing * speed, self.LEAP_Y
        self._enter("leap")

    def _attack(self, gap: float, height: float) -> None:
        self.speed_x = 0.0
        self._enter("wind")

    def _strike(self, gap: float, height: float, world: World) -> None:
        if self.state == "wind":
            self.speed_x = 0.0
            if self.time >= length(self.WIND):
                self.speed_x = self.facing * self.LUNGE_SPEED
                self._enter("lunge")
        elif self.state == "lunge":
            if not world.blocked(self.x + self.speed_x, self.y):
                self.x += self.speed_x
            self.speed_x -= self.facing * self.LUNGE_SLOW
            if self.speed_x * self.facing <= 0:
                self.speed_x = 0.0
                self._enter("recover")
        elif self.time >= self.RECOVER_FRAMES:
            self._face(gap)
            self._enter("land")


class Octopus(BossBase):
    """A machine that comes up out of the water, here and there, between two long necks (ROM 0x15826-0x15A69)."""

    name = "TAKO"  # octopus
    painter, bar_width = "museum", 104
    full = 2000  # ROM 0x15865
    half, box = 24, (-24, 48, -44, 88)
    TOP, BOTTOM = 384, 432
    UP_FRAMES, HIDDEN_FRAMES, SWIM = 180, 130, 3
    HURT_FRAMES = 2
    LOOKS = ((0x00, 100), (0x4C, 2), (0x78, 5), (0x4C, 2))
    SHOCKED = 0x24

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.surface, self.y = float(y), float(self.BOTTOM)
        self.state, self.shock = "rise", 0
        self.blasts: list[tuple[float, float]] = []
        self.helpers = [Neck(self, 1), Neck(self, -1)]

    @property
    def solid(self) -> bool:
        return self.state in ("rise", "up", "sink")

    @property
    def look(self) -> int:
        return self.SHOCKED if self.shock or self.state == "dead" else pose(self.LOOKS, self.age % length(self.LOOKS))

    def hit(self, damage: int, direction: int) -> None:
        self.health = max(0, self.health - damage)
        self.shock = self.flash = self.HURT_FRAMES + 6
        self._enter("sink" if self.health else "dead")

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self._tick()
        self.blasts, self.puffs, self.shock = [], [], max(0, self.shock - 1)
        if self.state == "rise":
            self.y -= 1
            if self.y <= self.TOP:
                self._enter("up")
        elif self.state == "up":
            if self.time >= self.UP_FRAMES:
                self._enter("sink")
        elif self.state in ("sink", "dead"):
            self.y += 1
            if self.state == "dead" and self.time % 8 == 1:
                self.puffs = [(self.x + self.time * 13 % 48 - 24, self.y - 8 - self.time * 7 % 36)]
            if self.y >= self.BOTTOM:
                self._enter("hidden" if self.state == "sink" else "gone")
        elif self.state == "hidden":
            if world.kind(self.x + self.facing * 32, self.surface - 8) == SOLID:
                self.facing = -self.facing
            self.x += self.facing * self.SWIM
            if self.time >= self.HIDDEN_FRAMES:
                self._enter("rise")


class Neck:
    """One of the necks beside the octopus: a dragon that shoots, then a drill, then a sign (ROM 0x15A8B-0x15F30)."""

    is_boss, striking, fist, painter = False, False, None, "museum"
    half, box = 10, (-10, 20, 16, 88)
    full = 2000
    DRAGON, DRILL, SIGN = "dragon", "drill", "sign"
    NEXT = {DRAGON: DRILL, DRILL: SIGN, SIGN: None}
    SPLASH = {DRILL: 13, DRAGON: 32, SIGN: 57}  # frames that the water foams before it leaps
    WALK, SPEED = {DRAGON: 13, SIGN: 25}, {DRAGON: 1, DRILL: 2, SIGN: 2}
    LEAP, GRAVITY = -4.0, 27 / 256
    OPEN_AT, SHOOT_AT, CLOSE_AT, DONE_AT, SIGN_FRAMES = 10, 60, 90, 120, 100
    ANGLES, SHOT_SPEED = (72, 79, 86, 93), 2.0
    PICTURES = {DRAGON: 0xAC, DRILL: 0x124, SIGN: 0x16C}
    HURT_PICTURES = {DRAGON: 0xFC, DRILL: 0x154, SIGN: 0x18C}
    worth = 1000

    def __init__(self, boss: Octopus, way: int) -> None:
        self.boss, self.facing = boss, way
        self.x, self.y = boss.x, boss.surface
        self.surface = boss.surface
        self.kind, self.health = self.DRAGON, self.full
        self.state, self.time, self.age, self.shock = "walk", 0, 0, 0
        self.speed_y = 0.0
        self.pause = 13 if way > 0 else 90
        self.foam = -1  # frames since the water began to foam
        self.missiles: list[Missile] = []
        self.blasts: list[tuple[float, float]] = []
        self.beaten_by = 0

    @property
    def solid(self) -> bool:
        return self.state in ("leap", "top", "fall")

    @property
    def picture(self) -> int:
        if self.shock or self.state == "dead":
            return self.HURT_PICTURES[self.kind]
        if self.kind == self.DRAGON and self.state == "top" and self.OPEN_AT <= self.time < self.CLOSE_AT:
            return 0xD4
        if self.kind == self.DRILL:
            return (0x124, 0x13C, 0x1AC)[self.age // 2 % 3]
        return self.PICTURES[self.kind]

    @property
    def harm(self) -> tuple:
        return ((self.x, self.y, 0),) if self.kind == self.DRILL and self.state in ("leap", "fall") else ()

    def hit(self, damage: int, direction: int) -> None:
        self.health = max(0, self.health - damage)
        self.speed_y, self.shock = 0.0, 8
        self._enter("fall" if self.health else "dead")

    def _enter(self, state: str) -> None:
        self.state, self.time = state, 0

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self.time += 1
        self.age += 1
        self.shock = max(0, self.shock - 1)
        self.missiles, self.blasts, self.puffs = [], [], []
        if self.foam >= 0:
            self.foam = self.foam + 1 if self.foam < 76 else -1
        if self.state == "gone":
            return
        if self.boss.state in ("dead", "gone") and self.state in ("walk", "foam"):
            self.state = "gone"
        elif self.state == "walk":
            self._walk(target_x, world)
        elif self.state == "foam":
            if self.time >= self.SPLASH[self.kind]:
                self.speed_y = self.LEAP
                self._enter("leap")
        elif self.state == "top":
            self._stay()
        elif self.state == "dead":
            self.y += 1
            if self.time % 8 == 1:
                self.puffs = [(self.x, self.y + self.time * 11 % 70)]
            if self.y >= self.surface:
                self._replace()
        else:
            self.speed_y += self.GRAVITY
            self.y += self.speed_y
            if self.state == "leap" and self.speed_y >= 0:
                self._enter("fall" if self.kind == self.DRILL else "top")
            elif self.y >= self.surface and self.speed_y > 0:
                self.y, self.speed_y = self.surface, 0.0
                self.pause = self.WALK.get(self.kind, 0) + self.age * 4 % 256
                self._enter("walk")

    def _walk(self, target_x: float, world: World) -> None:
        if world.kind(self.x + self.facing * 10, self.surface - 8) == SOLID:
            self.facing = -self.facing
        self.x += self.facing * self.SPEED[self.kind]
        if self.kind == self.DRILL:
            ready = abs(target_x - self.x) < 10  # right under a hero
        else:
            ready = self.time > self.pause
        if ready:
            if self.kind == self.DRAGON:
                self.facing = 1 if target_x > self.x else -1
            self.foam = 0
            self._enter("foam")

    def _stay(self) -> None:
        if self.kind == self.SIGN:
            if self.time >= self.SIGN_FRAMES:
                self._enter("fall")
            return
        if self.time == self.SHOOT_AT:
            self.missiles = [launch("white", self.x, self.y + 20, self.facing * angle, self.SHOT_SPEED)
                             for angle in self.ANGLES]
        if self.time >= self.DONE_AT:
            self._enter("fall")

    def _replace(self) -> None:
        kind = self.NEXT[self.kind]
        if kind is None or self.boss.state in ("dead", "gone"):
            self.state = "gone"
            return
        self.kind, self.health, self.y, self.speed_y = kind, self.full, self.surface, 0.0
        self.pause = 60
        self._enter("walk")


class MuseumPainter:
    """Draws what is put together from single tiles."""

    def __init__(self, data: bytes) -> None:
        hero, water = decode_palette(data, HERO_PALETTE), decode_palette(data, WATER_PALETTE)
        red, fire = decode_palette(data, OCTOPUS_PALETTE), decode_palette(data, EFFECT_PALETTE)
        pots, parts, effects = (read_block(data, n) for n in (POT_BLOCK, OCTOPUS_BLOCK, EFFECT_BLOCK))
        cut = EffectPainter._picture
        self.crowns = [cut(pots, hero, 0x00, 3, 2), cut(pots, hero, 0x03, 3, 2)]
        self.body, self.lid = cut(pots, hero, 0x20, 2, 2), cut(pots, hero, 0x22, 2, 2)
        self.bubbles = [cut(pots, hero, 0x4A, 1, 1), cut(pots, hero, 0x4B, 1, 1)]
        self.flames = [cut(effects, fire, 0x67, 1, 1), cut(effects, fire, 0x77, 1, 1)]  # ROM 0x1C2F1
        self.flames += [cut(effects, fire, tile, 1, 2) for tile in (0x66, 0x65, 0x62, 0x61, 0x60)]
        self.white_ball = cut(parts, red, 0xB8, 1, 1)
        self.octopus, self.foam = (Figures(data, OCTOPUS_FIGURES, parts, colors) for colors in (red, water))
        self._white: dict[int, pygame.Surface] = {}

    def _bleached(self, picture: pygame.Surface) -> pygame.Surface:
        if id(picture) not in self._white:
            white = picture.copy()
            white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
            self._white[id(picture)] = white
        return self._white[id(picture)]

    def draw(self, screen: pygame.Surface, enemy, left: int, top: int) -> None:
        x, y = int(enemy.x) - left, int(enemy.y) - top
        if isinstance(enemy, Pot):
            self._draw_pot(screen, enemy, x, y)
        else:
            clip = screen.get_clip()
            screen.set_clip((0, 0, screen.get_width(), max(0, int(enemy.surface) - top)))  # the rest is under water
            white = enemy.shock % 4 > 1
            if isinstance(enemy, Octopus):
                self.octopus.draw(screen, enemy.look, x, y, enemy.facing < 0, white)
            else:
                self.octopus.draw(screen, enemy.picture, x, y, enemy.facing < 0, white)
                if enemy.foam >= 0:
                    rise = 4 * enemy.foam - enemy.foam * enemy.foam * Neck.GRAVITY / 2
                    foam = 0x25C if enemy.foam // 4 % 2 else 0x26C
                    self.foam.draw(screen, foam, x, enemy.surface - top - rise)
            screen.set_clip(clip)

    @staticmethod
    def _emerge(screen, picture, x: int, y: int, up: int) -> None:
        """Show the upper part of a picture that is coming out of the floor."""
        width, height = picture.get_size()
        up = min(up, height)
        screen.blit(picture, (x - width // 2, y - up), (0, 0, width, up))

    def _draw_pot(self, screen, pot: Pot, x: int, y: int) -> None:
        if pot.state == "guard":
            self._emerge(screen, self.lid, x, y, 14)
            return
        body, crown = self.body, self.crowns[pot.open]
        if pot.white or pot.state == "hurt" and pot.time % 4 < 2:
            body, crown = self._bleached(body), self._bleached(crown)
        self._emerge(screen, body, x, y, pot.up)
        screen.blit(crown, (x - 10, y - pot.up - 16))

    def draw_missile(self, screen: pygame.Surface, missile: Missile, left: int, top: int) -> bool:
        """False if it is not one of these."""
        if missile.kind == "flame":
            picture = self.flames[min(len(self.flames) - 1, missile.time // 4)]
        elif missile.kind == "bubble":
            picture = self.bubbles[missile.time // 5 % 2]
        elif missile.kind == "white":
            picture = self.white_ball
        else:
            return False
        width, height = picture.get_size()
        screen.blit(picture, (int(missile.x) - left - width // 2, int(missile.y) - top - height // 2))
        return True
