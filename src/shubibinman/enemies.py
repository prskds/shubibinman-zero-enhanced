"""The enemies of stage 1. Measurements are in docs/findings.md.

Values marked PLACEHOLDER have not been measured. Health is counted as in the ROM (0x10B66 for the robot).
"""
from __future__ import annotations

import math

from .hero import GRAVITY, MAX_FALL, World
from .sprites import GUNNER, ROBOT, ROBOT_PALETTE, SOLDIER

HEALTH = 300  # nearly everybody
HURT_FRAMES = 8
LAUNCH_X, LAUNCH_Y = 2.0, -6.0
KNOCK_Y = -5.0  # knocked down but not beaten (ROM 0x10EF6)
HEAVY = 100  # a blow at least this strong knocks down, unless the hero says otherwise
UP_FRAMES = 10  # lies this long before getting up again
LYING_FRAMES = 32  # then it explodes
FLASH_FRAMES = 16  # it turns white for the last part of that
NOTICE_HEIGHT = 48  # PLACEHOLDER: ignores heroes further above or below than this


def pose(sequence: tuple[tuple[int, int], ...], time: int) -> int:
    """The frame shown at this time in ((frame, duration), ...); the last one stays."""
    for frame, duration in sequence:
        if time < duration:
            return frame
        time -= duration
    return sequence[-1][0]


def length(sequence: tuple[tuple[int, int], ...]) -> int:
    return sum(duration for _, duration in sequence)


LASTS = {"flame": 36, "bubble": 130, "burst": 30, "spear": 600, "spear down": 600}  # frames; the others fly on. PLACEHOLDER for bubbles
STICKS = 16  # a spear in a wall: ROM 0x1368F-0x136A8
BOMBS = ("bomb",)  # go off when they touch the ground


class Missile:
    """Something thrown or fired by an enemy; x, y is its middle."""

    burst = False  # goes off now
    harmless = False  # touching it does nothing
    leftward = False  # which way it was going when it got stuck

    def __init__(self, kind: str, x: float, y: float, speed_x: float, speed_y: float, gravity: float) -> None:
        self.kind, self.x, self.y = kind, x, y
        self.speed_x, self.speed_y, self.gravity = speed_x, speed_y, gravity
        self.time = 0
        self.wide = 0  # reaches this much further, and is not used up by hitting somebody

    @property
    def over(self) -> bool:
        return self.time < 0 or self.time > LASTS.get(self.kind, self.time)

    def update(self) -> None:
        self.time += 1
        self.speed_y += self.gravity
        self.x += self.speed_x
        self.y += self.speed_y

    def stick(self) -> None:
        self.leftward = self.speed_x < 0
        self.harmless, self.speed_x, self.speed_y, self.gravity = True, 0.0, 0.0, 0.0
        self.time = LASTS[self.kind] - STICKS

    def act(self, world: World, target) -> None:
        """What it does by itself, after moving."""


class Enemy:
    """What they share: being hit, thrown back, lying down and exploding."""

    is_boss, fist = False, None
    painter = "sprites"  # what draws it
    sprites, palette = ROBOT, ROBOT_PALETTE
    HURT, FLYING, LYING = 6, 7, 8  # frames
    reach = 0  # of a blow, while striking
    box = (-10, 20, -30, 30)  # where it can be hit: left, width, top, height
    pushes = True  # bodies do not pass through each other
    full = HEALTH
    awake = False  # nobody does anything before coming into view
    beaten_by = 0  # which hero landed the last blow
    worth = 200  # points; where each amount is in the ROM: docs/findings.md
    heavy: bool | None = None  # does the blow about to land knock down? None: judge by its strength
    leaves: int | None = None  # number of the thing it leaves behind

    def __init__(self, x: float, y: float) -> None:
        self.x, self.y = float(x), float(y)
        self.speed_x = self.speed_y = 0.0
        self.facing = -1
        self.health = self.full
        self.state = "guard"  # guard, hurt, flying, lying, gone, and each enemy's own
        self.time = 0
        self.rest = 0
        self.missiles: list[Missile] = []  # launched on this frame

    @property
    def solid(self) -> bool:
        """Can it be hit?"""
        return self.state not in ("flying", "lying", "gone")

    @property
    def white(self) -> bool:
        return self.state == "lying" and self.health <= 0 and self.time >= LYING_FRAMES - FLASH_FRAMES and self.time % 4 < 2

    @property
    def frame(self) -> int:
        fixed = {"hurt": self.HURT, "flying": self.FLYING, "lying": self.LYING, "gone": self.LYING}
        return fixed[self.state] if self.state in fixed else self._own_frame()

    @property
    def striking(self) -> bool:
        return False

    @property
    def strikes(self) -> tuple:
        """The points where its blow hurts, forwards and down from where it stands."""
        return ((self.reach, -17),)

    def _enter(self, state: str) -> None:
        self.state, self.time = state, 0

    def hit(self, damage: int, direction: int) -> None:
        self.health -= damage
        self.facing = -direction
        if self.health > 0 and (damage >= HEAVY if self.heavy is None else self.heavy):
            self.speed_x, self.speed_y = direction * LAUNCH_X, KNOCK_Y
            self._enter("flying")
        else:
            self._enter("hurt")

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self.time += 1
        self.rest = max(0, self.rest - 1)
        self.missiles = []
        if self.state == "hurt":
            if self.time >= HURT_FRAMES:
                if self.health > 0:
                    self._enter("guard")
                else:
                    self.speed_x, self.speed_y = -self.facing * LAUNCH_X, LAUNCH_Y
                    self._enter("flying")
        elif self.state == "flying":
            if self._fly(world):
                self._enter("lying")
        elif self.state == "lying":
            if self.health > 0:
                if self.time >= UP_FRAMES:
                    self._enter("guard")
            elif self.time >= LYING_FRAMES:
                self._enter("gone")
        elif self.state != "gone":
            self._act(target_x - self.x, target_y - self.y, world)
        if self.y > world.height + 64:
            self._enter("gone")

    def _own_frame(self) -> int:
        raise NotImplementedError

    def _act(self, gap: float, height: float, world: World) -> None:
        raise NotImplementedError

    def _face(self, gap: float) -> None:
        if gap:
            self.facing = 1 if gap > 0 else -1

    def _walk(self, speed: float, world: World) -> bool:
        """One step forwards, unless there is a wall or an edge (PLACEHOLDER: stays on its ledge)."""
        step = self.x + self.facing * speed
        if world.floor(step + self.facing * 8, self.y, self.y) is None or world.blocked(step, self.y):
            return False
        self.x = step
        return True

    def _fly(self, world: World) -> bool:
        """One frame through the air. True on landing."""
        self.speed_y = min(MAX_FALL, self.speed_y + GRAVITY)
        if not world.blocked(self.x + self.speed_x, self.y):
            self.x += self.speed_x
        new = self.y + self.speed_y
        floor = world.floor(self.x, self.y, new) if self.speed_y > 0 else None
        self.y = new if floor is None else float(floor)
        return floor is not None


class Robot(Enemy):
    """Orange suit, grey helmet: walks to and fro, and punches a hero right in front of it (ROM 0x10C81-0x10E9F)."""

    WALK_SPEED = 1.65
    STAND_FRAMES = 17
    ATTACK_DISTANCE = 28  # 20 in front of it, to the side of a hero
    WALK, WALK_POSE_FRAMES = (2, 3, 4, 3), 8
    PUNCH, STRIKE = ((9, 15), (10, 23), (0, 27)), (15, 33)  # it can hit between these two
    TURN, TURN_AFTER = ((0, 9), (12, 5)), 360  # it turns at walls and edges, and after a while anyway
    reach = 21

    def _own_frame(self) -> int:
        if self.state == "walk":
            return self.WALK[self.time // self.WALK_POSE_FRAMES % len(self.WALK)]
        moves = {"punch": self.PUNCH, "turn": self.TURN}.get(self.state)
        return pose(moves, self.time) if moves else 0

    @property
    def striking(self) -> bool:
        return self.state == "punch" and self.STRIKE[0] <= self.time < self.STRIKE[1]

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "punch":
            if self.time >= length(self.PUNCH):
                self._enter("walk")
        elif self.state == "turn":
            if self.time >= length(self.TURN):
                self.facing = -self.facing
                self._enter("walk")
        elif 0 <= gap * self.facing <= self.ATTACK_DISTANCE and abs(height) < 24:
            self._enter("punch")
        elif self.state == "guard":
            if self.time >= self.STAND_FRAMES:
                self._enter("walk")
        elif self.time >= self.TURN_AFTER or not self._walk(self.WALK_SPEED, world):
            self._enter("turn")


class Ambush(Robot):
    """A robot that hides until a hero is near, then bursts out (ROM 0x1392D-0x139B9)."""

    NEAR = 64

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x + 16, y + 32)
        self.state = "hidden"
        self.blasts: tuple = ()

    @property
    def painter(self) -> str:
        return "none" if self.state == "hidden" else "sprites"

    @property
    def solid(self) -> bool:
        return self.state != "hidden" and super().solid

    def _own_frame(self) -> int:
        return 0 if self.state in ("hidden", "burst") else super()._own_frame()

    def _act(self, gap: float, height: float, world: World) -> None:
        self.blasts = ()
        if self.state == "hidden":
            if abs(gap) < self.NEAR and abs(height) < 96:
                self._face(gap)
                self.speed_x, self.speed_y = 0.0, -2.0
                self.blasts = ((self.x, self.y - 16),)
                self._enter("burst")
        elif self.state == "burst":
            if self._fly(world):
                self._enter("guard")
        else:
            super()._act(gap, height, world)


class Spring(Enemy):
    """The robot on a spring: hops at a hero and punches after every landing (ROM 0x11830-0x11985)."""

    sprites = SOLDIER  # its frames are in the same set
    HURT, FLYING, LYING = 13, 13, 14
    HOP_X, HOP_Y, TURN_Y = 2.5, -7.0, -2.0  # it turns round with a small hop on the spot
    STAND_FRAMES = 8
    PUNCH = ((11, 15), (12, 18), (11, 5), (9, 10))  # from landing on
    NOTICE_DISTANCE = 288
    reach = 24  # from the drawing

    def _own_frame(self) -> int:
        if self.state == "hop":
            return 10 if self.speed_y < 0 else 9
        return pose(self.PUNCH, self.time) if self.state == "punch" else 9

    @property
    def striking(self) -> bool:
        return self.state == "punch" and self.frame == 12

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "hop":
            if self._fly(world):
                self._enter("punch" if self.speed_x else "guard")
        elif self.state == "punch":
            if self.time >= length(self.PUNCH):
                self._enter("guard")
        elif world.floor(self.x, self.y, self.y) is None:
            self.speed_x = self.speed_y = 0.0
            self._enter("hop")
        elif self.time >= self.STAND_FRAMES and abs(gap) < self.NOTICE_DISTANCE:
            ahead = gap * self.facing >= 0
            self._face(gap)
            self.speed_x, self.speed_y = (self.facing * self.HOP_X, self.HOP_Y) if ahead else (0.0, self.TURN_Y)
            self._enter("hop")


class Soldier(Enemy):
    """Yellow helmet: throws pickaxes in an arc that ends where the hero stood (ROM 0x09DDE-0x09F3D)."""

    sprites = SOLDIER
    HURT, FLYING, LYING = 6, 7, 7
    ARM_FRAMES = 15
    THROW = ((2, 10), (3, 5), (4, 13))  # arm back, then thrown
    REST_FRAMES = 20
    NOTICE_DISTANCE = 256
    PICK_HEIGHT = 31  # of its middle; fits what was read from video B, 141.6 s
    PICK_Y, PICK_GRAVITY, PICK_TIME = -4.0, 0.125, 64  # it is back at the same height after this many frames

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.aim = 0.0

    def _own_frame(self) -> int:
        return pose(self.THROW, self.time) if self.state == "throw" else self.time // 10 % 2

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "throw":
            if self.time == self.ARM_FRAMES:
                self.missiles = [Missile("pick", self.x + self.facing * 8, self.y - self.PICK_HEIGHT,
                                         self.aim / self.PICK_TIME, self.PICK_Y, self.PICK_GRAVITY)]
            if self.time >= length(self.THROW):
                self.rest = self.REST_FRAMES
                self._enter("guard")
            return
        if abs(gap) <= self.NOTICE_DISTANCE:
            self._face(gap)
            if not self.rest:
                self.aim = gap
                self._enter("throw")


class Gunner(Enemy):
    """Red helmet: takes aim and fires a slow ball, over and over (ROM 0x112D5-0x113DA; times 0x1C62B-0x1C64E)."""
    worth = 300
    sprites = GUNNER
    HURT, FLYING, LYING = 10, 12, 11
    AIM_FRAMES = 26
    FIRE = ((4, 8), (5, 18), (6, 2), (5, 3), (4, 10), (0, 10))  # aiming, then the gun kicks up
    REST_FRAMES = 20
    NOTICE_DISTANCE = 256  # however high or low the hero is
    BALL_SPEED, BALL_HEIGHT, MUZZLE = 3.0, 20, 16

    def _own_frame(self) -> int:
        return pose(self.FIRE, self.time) if self.state == "fire" else 0

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "fire":
            if self.time == self.AIM_FRAMES:
                self.missiles = [Missile("ball", self.x + self.facing * self.MUZZLE, self.y - self.BALL_HEIGHT,
                                         self.facing * self.BALL_SPEED, 0.0, 0.0)]
            if self.time >= length(self.FIRE):
                self.rest = self.REST_FRAMES
                self._enter("guard")
            return
        if abs(gap) <= self.NOTICE_DISTANCE:
            self._face(gap)
            if not self.rest:
                self._enter("fire")
class Burst(Missile):
    """An explosion that hurts: 22 px every way, for 8 frames (ROM 0x1CD0D, 0x1EC65)."""

    def __init__(self, x: float, y: float) -> None:
        super().__init__("burst", x, y, 0.0, 0.0, 0.0)
        self.wide = 14

    @property
    def harmless(self) -> bool:
        return self.time > 8


def launch(kind: str, x: float, y: float, angle: float, speed: float) -> Missile:
    """Straight on at this angle: 256 make a turn, 0 is up, and it goes round to the right."""
    turn = math.tau * angle / 256
    return Missile(kind, x, y, math.sin(turn) * speed, -math.cos(turn) * speed, 0.0)


