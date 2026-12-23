"""The enemies, traps and bosses of level 4: the lava cave, the train and the factory.

How they look and what they do is from the longplay in docs/findings.md, 1084-1420 s.
Values marked PLACEHOLDER have not been measured.
"""
from __future__ import annotations

import math

import pygame

from .blocks import read_block
from .effects import EffectPainter
from .enemies import Enemy, Missile, length, pose
from .forest import Trap
from .hero import PLATFORM, SOLID, World
from .movers import Mover
from .museum import BossBase, Ninja
from .pieces import Figures
from .sprites import CLOWN, MINER
from .tiles import decode_palette

DRAGON_PALETTE, ARM_PALETTE, MINER_PALETTE = 0x29B09, 0x29B29, 0x29B49
MASTER_PALETTE, CLOWN_PALETTE = 0x1E5BB, 0x1E5DB
CAVE_BLOCK, MASTER_BLOCK = 9, 26
DRAGON_FIGURES, CHUTE_FIGURES, BALL_FIGURES = 0x1A831, 0x1E30B, 0x1E53B
CHAIN_PLACES, HAMMER_PLACES = 0x1E1FA, 0x1E23A  # which figure for which angle


class ArmRobot(Enemy):
    """A heavy robot whose arm shoots out a long way, forwards or straight up."""
    worth = 700
    sprites, palette = MINER, ARM_PALETTE
    box = (-8, 16, -30, 30)
    HURT, FLYING, LYING = 10, 11, 12
    ARM = ((2, 8), (3, 8), (4, 8), (5, 40), (4, 4), (3, 4), (2, 4))  # out in about half a second
    REACH = {2: 23, 3: 39, 4: 55, 5: 54}  # from the drawings
    HEIGHT = {6: 55, 7: 71, 8: 87, 9: 86}
    NOTICE_DISTANCE, ARM_DISTANCE, REST_FRAMES = 288, 85, 8  # ROM 0x12555-0x12587; it never walks

    def _own_frame(self) -> int:
        if self.state == "arm":
            return pose(self.ARM, self.time)
        if self.state == "up":
            return pose(self.ARM, self.time) + 4
        return 0

    @property
    def harm(self) -> tuple:
        if self.state == "arm":
            return ((self.x + self.facing * (self.REACH[self.frame] - 6), self.y - 22, 6),)
        if self.state == "up":
            return ((self.x - self.facing * 8, self.y - self.HEIGHT[self.frame] + 8, 6),)
        return ()

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state in ("arm", "up"):
            if self.time >= length(self.ARM):
                self.rest = self.REST_FRAMES
                self._enter("guard")
            return
        near = abs(gap) <= self.NOTICE_DISTANCE and abs(height) < 120
        if near:
            self._face(gap)
        if near and not self.rest and abs(gap) < self.ARM_DISTANCE and abs(height) < 24:
            self._enter("arm")
        elif near and not self.rest and abs(gap) < 30 and -100 < height < -24:
            self._enter("up")


class Miner(Enemy):
    """A bearded miner. He only stands there with his pick (ROM 0x22E9D-0x22F20)."""
    worth = 700
    sprites, palette = MINER, MINER_PALETTE
    HURT, FLYING, LYING = 17, 17, 18
    box = (-8, 16, -30, 30)

    def _own_frame(self) -> int:
        return 13 + self.time // 7 % 2

    def _act(self, gap: float, height: float, world: World) -> None:
        pass


class Machine(Trap):
    """Something fixed in place that can be shot to pieces."""

    full, worth = 600, 1200
    painter = "cave"
    high = 24
    DYING_FRAMES = 1

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.health, self.flash, self.beaten_by = self.full, 0, 0
        self.blasts: list[tuple[float, float]] = []  # explosions on this frame

    @property
    def solid(self) -> bool:
        return self.state == "on"

    @property
    def white(self) -> bool:
        return self.flash % 4 > 1

    def hit(self, damage: int, direction: int) -> None:
        self.health = max(0, self.health - damage)
        self.flash = 10
        if not self.health:
            self.state, self.time = "dying", 0

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self.time += 1
        self.flash = max(0, self.flash - 1)
        self.missiles, self.blasts, self.puffs = [], [], []
        if self.state == "dying":
            self._die()
            if self.time >= self.DYING_FRAMES:
                self.state = "gone"
        elif self.state != "gone":
            self._act(target_x, target_y, world)

    def _die(self) -> None:
        if self.time == 1:
            self.blasts = [(self.x, self.y - 16)]


class Dragon(Machine):
    """A head on a chain that sways. A spark runs up the chain, and then it spits fire (ROM 0x0B28B-0x0B97A)."""

    full, half, box = 300, 15, (-15, 30, -15, 30)  # health: ROM 0x0B29D
    LINKS, LINK = 5, 12  # the balls between its foot and the head, and how far apart
    LEAN, SWAY = 208, ((32, 384), (16, 512))  # 256ths of a turn from straight up; how much, and in how many /256 of a turn
    SPARK_FRAMES, WAIT_FRAMES, MOUTH_FRAMES, FIRE_AT = 7, 30, 30, 17
    FIRE_SPEED = 4.0
    DYING_FRAMES = 110
    pushes = False

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.angles = [float(self.LEAN)] * (self.LINKS + 1)
        self.shock = 0
        self.loose: list[list[float]] = []  # what falls when it is beaten: x, y, speed, times it landed

    @property
    def neck(self) -> list[tuple[float, float]]:
        """The middle of its foot, of each ball, and of the head."""
        x, y = self.x, self.y
        points = [(x, y)]
        for angle in self.angles:
            turn = math.tau * angle / 256
            x, y = x + math.sin(turn) * self.LINK, y - math.cos(turn) * self.LINK
            points.append((x, y))
        return points

    @property
    def round(self) -> int:
        """Frames since the spark set out."""
        return self.time % (self.WAIT_FRAMES + self.SPARK_FRAMES * (self.LINKS + 1)) - self.WAIT_FRAMES

    @property
    def spark(self) -> int | None:
        """Which ball flashes."""
        return self.round // self.SPARK_FRAMES if self.round >= 0 else None

    @property
    def breathing(self) -> bool:
        return self.state == "on" and self.time > 90 and -self.WAIT_FRAMES <= self.round < self.MOUTH_FRAMES - self.WAIT_FRAMES

    def boxes(self) -> list[tuple[float, float, float, float]]:
        """Everywhere it can be hit; the balls and the head pass it on."""
        return [(self.x - 15, self.y - 15, 30, 30)] + [(x - 10, y - 10, 20, 20) for x, y in self.neck[1:]]

    @property
    def harm(self) -> tuple:
        return tuple((x, y, 0) for x, y in self.neck[1:]) if self.state == "on" else ()

    def hit(self, damage: int, direction: int) -> None:
        super().hit(damage, direction)
        self.shock = 20

    def _act(self, target_x: float, target_y: float, world: World) -> None:
        if self.shock:  # it stops while it is hurt
            self.shock -= 1
            self.time -= 1
            return
        goal = self.LEAN + sum(size * math.sin(math.tau * self.time * (3 - 2 * i) / 512) for i, (size, _) in enumerate(self.SWAY))
        for i, angle in enumerate(self.angles):  # each follows the one before it
            self.angles[i] += (goal - angle) / 16
            goal = self.angles[i]
        if self.breathing and self.round == self.FIRE_AT - self.WAIT_FRAMES:
            x, y = self.neck[-1]
            self.missiles = [Missile("fire", x + self.facing * 8, y, self.facing * self.FIRE_SPEED, 0.0, 0.0)]

    def _die(self) -> None:
        if self.time == 1:
            self.loose = [[x, y, 0.0, 0] for x, y in self.neck]
        elif self.time > 10:
            for ball in self.loose:
                ball[2] += 21 / 256
                ball[1] += ball[2]
                if ball[2] > 0 and ball[1] >= self.y + 6:
                    ball[1], ball[2], ball[3] = self.y + 6, -2.0, ball[3] + 1
            self.loose = [ball for ball in self.loose if ball[3] < 2]
        if self.time % 8 == 1 and self.loose:
            x, y = self.loose[self.time // 8 % len(self.loose)][:2]
            self.puffs = [(x, y)]


class Orb(Trap):
    """A ball of fire that goes straight on and turns back at whatever is solid (ROM 0x26936-0x26B67)."""

    painter = "cave"
    TURN_FRAMES = 10

    def __init__(self, x: float, y: float, speed: tuple[int, int] = (0, -2)) -> None:
        super().__init__(x, y)
        self.speed_x, self.speed_y = speed
        self.rest = 0

    @property
    def harm(self) -> tuple:
        return ((self.x, self.y, 0),)

    def _act(self, target_x: float, target_y: float, world: World) -> None:
        if self.rest:
            self.rest -= 1
            return
        ahead = self.x + math.copysign(8, self.speed_x) * bool(self.speed_x), self.y + math.copysign(8, self.speed_y) * bool(self.speed_y)
        if world.kind(*ahead) == SOLID or not 0 < ahead[1] < world.height:
            self.speed_x, self.speed_y, self.rest = -self.speed_x, -self.speed_y, self.TURN_FRAMES
        else:
            self.x += self.speed_x
            self.y += self.speed_y


class Lamp(Trap):
    """A lamp that glows, then sends lightning 80 px down. All of them go by one clock (ROM 0x138B3-0x1392C)."""

    painter = "cave"
    ROUND, GLOW_AT, BOLT_AT, DOWN = 128, 64, 80, 80
    phase = ""

    @property
    def harm_box(self) -> tuple | None:
        return (self.x + 6, self.y, 4, self.DOWN) if self.phase == "bolt" else None

    def _act(self, target_x: float, target_y: float, world: World) -> None:
        clock = world.clock % self.ROUND
        self.phase = "bolt" if clock >= self.BOLT_AT else "glow" if clock >= self.GLOW_AT else ""


class Kage(Ninja):
    """Kagemaru again, without his mask: a hail of fists from close up, and after a fall he flits to a hero
    (ROM 0x14A5F-0x15400)."""
    worth = 10000
    RUN, LAND, STANCE, LEAP = (3, 4, 5, 4), ((2, 4), (0, 7)), 0, 7
    HURT_POSES = {"flinch": 4, "knocked": 10, "beaten": 10, "lying": 9, "gone": 9}
    full, SAFE, FLIT_SAFE = 2500, 100, 20  # ROM 0x149CF
    LUNGES_OFF = False  # ROM 0x14BFC
    RUN_SPEED, NEAR = 2.25, 25
    WIND, FISTS, FIST_FRAMES = ((15, 6),), 8, 4
    FINISH = ((20, 5), (21, 3), (22, 5))
    GATHER_FRAMES = 20
    reach, strikes = 26, ((26, -16),)

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.goal = (0.0, 0.0)
        self.landed = False

    @property
    def solid(self) -> bool:
        return self.state != "flit" and super().solid

    @property
    def striking(self) -> bool:
        return self.state == "fists" or self.state == "finish" and self.time >= 5

    def _own_frame(self) -> int:
        if self.state == "fists":
            return 15 if self.time % 4 > 1 else 13 + self.time // 4 % 2
        if self.state == "finish":
            return pose(self.FINISH, self.time)
        if self.state in ("gather", "flit"):
            return 18 + self.time // 5 % 2
        return super()._own_frame()

    def _get_up(self) -> None:
        self._enter("gather")

    def update(self, target_x: float, target_y: float, world: World) -> None:
        if self.state == "gather" and self.time + 1 >= self.GATHER_FRAMES:
            self.goal = target_x, target_y
            self._enter("flit")
        if self.state == "flit":  # half of the way that is left, every frame
            self._tick()
            self.x, self.y = (self.x + self.goal[0]) / 2, (self.y + self.goal[1]) / 2
            if abs(self.x - self.goal[0]) < 1 and abs(self.y - self.goal[1]) < 1:
                self.x, self.y = self.goal
                self.safe, self.speed_x, self.speed_y, self.pace = self.FLIT_SAFE, 0.0, 0.0, 0.0
                self._face(target_x - self.x)
                self._enter("leap")
            return
        super().update(target_x, target_y, world)

    def _strike(self, gap: float, height: float, world: World) -> None:
        if self.state == "wind":
            if self.time >= length(self.WIND):
                self.landed = False
                self._enter("fists")
        elif self.state == "fists":
            self.landed |= self._close(gap, height, self.reach + 8)
            if self.time >= self.FISTS * self.FIST_FRAMES:
                self._enter("finish" if self.landed else "recover")
        elif self.state == "finish":
            if self.time >= length(self.FINISH):
                self._enter("recover")
        elif self.state != "gather":
            self._face(gap)
            self._enter("land")


class Nore(Mover):
    """A small ball that drops to the floor and swells up into a balloon. It rises, and sinks under whoever rides it
    (ROM 0x1716B-0x17306)."""

    width, kind, painter = 32, "nore", "cave"
    TALL = 20  # its top above its middle
    DROP_Y, LIFT, FASTEST, SINK = -3.0, 1 / 64, -1.0, 0.5
    LASTS, BLINK, POP_FRAMES = 500, 24, 5

    def __init__(self, x: float, y: float) -> None:
        self.middle, self.speed_y = float(y), self.DROP_Y
        self.grown = -1  # frames since it swelled up
        self.squashed = False
        super().__init__(x - 16, y)

    def _height(self) -> int:
        return round(self.middle) - self.TALL

    def under(self, x: float, half: int = 8) -> bool:
        return 0 <= self.grown < self.LASTS and super().under(x, half)

    def bounce(self, world: World) -> None:
        """Called by its boss, which knows the room."""
        x = self.x + 16
        if self.grown < 0:
            self.speed_y = min(10.0, self.speed_y + 5 / 16)
            floor = world.floor(x, self.middle, self.middle + self.speed_y) if self.speed_y > 0 else None
            if floor is None:
                self.middle += self.speed_y
            elif self.speed_y < 1:
                self.middle, self.speed_y, self.grown = float(floor), 0.0, 0
            else:
                self.middle, self.speed_y = float(floor), -self.speed_y / 2
            return
        self.grown += 1
        self.over = self.grown > self.LASTS + self.POP_FRAMES or self.middle < 100
        if self.squashed:
            self.speed_y = self.SINK
            if world.floor(x, self.middle, self.middle + 1) is not None:
                self.speed_y = 0.0
        self.speed_y = max(self.FASTEST, self.speed_y - self.LIFT)
        self.middle += self.speed_y

    def step(self, ridden: bool) -> None:
        self.squashed = ridden
        super().step(ridden)


class Master(BossBase):
    """The clown in a flying cup, behind three turning hammers (ROM 0x16990-0x16CF1)."""

    name, painter, bar_width = "MASTER", "cave", 195
    full = 1800  # ROM 0x169C4
    half, box, pushes = 16, (-16, 32, -16, 32), False
    START_X, BOTTOM, HOVER, CLIMB = 256, 512, 256, 2
    BOB, WALL, ACT_EVERY = 19, 48, 32
    CHUTES = ((-1, -6), (1, -6), (-3, -7), (3, -7))
    BALLS, BALL_FRAMES, THROW_FRAMES = 4, 24, 40
    IDLE, SHAKEN, HIT, THROW, DUCK = (14, 15), (12, 13), (8, 11), (21, 20), (16, 17, 18)  # poses

    def __init__(self, x: float, y: float) -> None:
        super().__init__(self.START_X, self.BOTTOM)
        self.level = float(self.BOTTOM)
        self.state, self.way = "rise", 1
        self.speed_y, self.waves, self.count, self.action = 0.0, 0, 0, 0
        self.shock, self.shook = 0, 0
        self.new_movers: list[Mover] = []
        self.balls: list[Nore] = []
        self.blasts: list[tuple[float, float]] = []
        self.helpers = [Hammer(self, angle) for angle in (0, 85, 170)]

    @property
    def solid(self) -> bool:
        return self.state not in ("dead", "gone")

    @property
    def white(self) -> bool:
        return self.flash % 4 > 1

    @property
    def face(self) -> int:
        poses = self.IDLE
        if self.state == "dead" or self.shook:
            poses = self.SHAKEN
        elif self.shock:
            poses = self.HIT
        elif self.state == "throw":
            poses = self.THROW
        elif self.state == "drop":
            poses = self.DUCK
        return poses[self.age // 8 % len(poses)]

    def shaken(self, damage: int) -> None:
        """A hammer was hit."""
        if self.solid:
            self.shook = 24
            self._lose(damage)

    def hit(self, damage: int, direction: int) -> None:
        self.shock, self.flash = 48, 9
        self._lose(damage)

    def _lose(self, damage: int) -> None:
        self.health = max(0, self.health - damage)
        if not self.health:
            self.speed_y = -2.0
            self._enter("dead")

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self._tick()
        self.shock, self.shook = max(0, self.shock - 1), max(0, self.shook - 1)
        self.new_movers, self.blasts, self.puffs = [], [], []
        for nore in self.balls:
            nore.bounce(world)
        self.balls = [nore for nore in self.balls if not nore.over]
        if self.state == "dead":
            self._crash(world)
        elif self.state == "rise":
            self.level -= self.CLIMB
            self.y = self.level
            if self.level <= self.HOVER:
                self._enter("wait")
        elif self.state != "gone":
            self.waves += 1
            self.y = self.level + self.BOB * math.sin(math.tau * self.waves * 2 / 256)
            if world.kind(self.x + self.way * self.WALL, self.y) == SOLID:
                self.way = -self.way
            self.x += self.way
            self._do(world)

    def _do(self, world: World) -> None:
        if self.state == "wait":
            if self.time >= self.ACT_EVERY:
                self.count += 1
                self._enter("throw" if self.count % 4 else "drop")
        elif self.state == "throw":
            if self.time == self.THROW_FRAMES // 2:
                self.missiles = [Chute(self.x, self.y, *speed) for speed in self.CHUTES]
            if self.time >= self.THROW_FRAMES:
                self._enter("wait")
        elif self.time % self.BALL_FRAMES == 0:
            self.balls.append(Nore(self.x, self.y))
            self.new_movers = [self.balls[-1]]
            if self.time >= self.BALLS * self.BALL_FRAMES:
                self._enter("wait")

    def _crash(self, world: World) -> None:
        for nore in self.balls:
            nore.over = True
        self.speed_y = min(10.0, self.speed_y + 1 / 16)
        self.y += self.speed_y
        if self.time % 8 == 1:
            self.puffs = [(self.x + self.time * 7 % 40 - 20, self.y - self.time * 5 % 32 + 16)]
        if self.speed_y > 0 and world.kind(self.x, self.y + 16) & PLATFORM or self.y > world.height:
            self.blasts = [(self.x - 12, self.y), (self.x + 12, self.y), (self.x, self.y - 14)]
            self._enter("gone")


class Chute(Missile):
    """Thrown up high; at the top its parachute opens, and it goes off on the floor (ROM 0x17043-0x1715D)."""

    def __init__(self, x: float, y: float, speed_x: float, speed_y: float) -> None:
        super().__init__("thrown", x, y, speed_x, speed_y, 5 / 16)

    def act(self, world: World, target) -> None:
        if self.kind == "thrown":
            wall = world.kind(self.x - 8, self.y) & PLATFORM or world.kind(self.x + 8, self.y) & PLATFORM
            if self.speed_y >= 0 or wall:
                self.kind, self.time = "chute", 0
                self.speed_x, self.speed_y, self.gravity = 0.0, 1.0, 0.0
        elif world.kind(self.x, self.y + 8) & PLATFORM:
            self.burst = True


class Hammer:
    """One of the clown's three arms. It keeps blows off him, but what it takes hurts him too (ROM 0x16E71-0x1700D)."""

    is_boss, striking, fist, painter, pushes = False, False, None, "none", False
    half, box = 13, (-13, 26, -13, 26)
    full, WEAK, FAR = 500, 300, 48
    worth = 2000

    def __init__(self, boss: Master, angle: int) -> None:
        self.boss, self.start = boss, angle
        self.x, self.y = boss.x, boss.y
        self.health, self.state, self.time, self.flash = self.full, "on", 0, 0
        self.facing, self.beaten_by = 1, 0
        self.speed_x = self.speed_y = 0.0
        self.missiles: list[Missile] = []
        self.blasts: list[tuple[float, float]] = []

    @property
    def solid(self) -> bool:
        return self.state == "on" and self.boss.state != "dead"

    @property
    def angle(self) -> float:
        """In 256ths of a turn, from straight up."""
        return (self.start + (self.time * 6 if self.state == "falling" else self.boss.age)) % 256

    def hit(self, damage: int, direction: int) -> None:
        self.health, self.flash = max(0, self.health - damage), 8
        self.boss.beaten_by = self.beaten_by
        self.boss.shaken(damage)
        if not self.health:
            self.state, self.time, self.start = "falling", 0, self.boss.age + self.start

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self.time += 1
        self.flash = max(0, self.flash - 1)
        self.missiles, self.blasts, self.puffs = [], [], []
        if self.state == "on":
            turn = math.tau * self.angle / 256
            x, y = self.boss.x + math.sin(turn) * self.FAR, self.boss.y - math.cos(turn) * self.FAR
            self.speed_x, self.speed_y = x - self.x, y - self.y
            self.x, self.y = x, y
            if self.boss.state in ("dead", "gone"):
                self.state = "falling"
        elif self.state == "falling":
            self.speed_y = min(10.0, self.speed_y + 0.125)
            self.x += self.speed_x if abs(self.speed_x) < 4 else 0
            self.y += self.speed_y
            if self.speed_y > 0 and world.kind(self.x, self.y + 16) & PLATFORM or self.y > world.height:
                self.blasts = [(self.x, self.y)]
                self.state = "gone"


class Painter:
    """Draws what is put together from single tiles; the later levels' painters build on it."""

    missiles: dict[str, list[pygame.Surface]] = {}
    POSE_FRAMES = 4

    def __init__(self) -> None:
        self._white: dict[int, pygame.Surface] = {}

    def bleached(self, picture: pygame.Surface) -> pygame.Surface:
        if id(picture) not in self._white:
            white = picture.copy()
            white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
            self._white[id(picture)] = white
        return self._white[id(picture)]

    @staticmethod
    def put(screen: pygame.Surface, picture: pygame.Surface, x: float, y: float) -> None:
        """With its middle at x, y."""
        screen.blit(picture, (int(x) - picture.get_width() // 2, int(y) - picture.get_height() // 2))

    @staticmethod
    def burning(effects: EffectPainter) -> list[pygame.Surface]:
        """A ball of fire in the shades it flickers through, by eye."""
        shades = []
        for color in ((255, 200, 120), (255, 130, 60), (220, 60, 45)):
            picture = effects.pictures["fire0"].copy()
            picture.fill((*color, 255), special_flags=pygame.BLEND_RGBA_MULT)
            shades.append(picture)
        return shades

    @staticmethod
    def set_picture(data: bytes, sprites, number: int, palette) -> tuple[pygame.Surface, tuple[int, int]]:
        from .viewer import frame_surface

        return frame_surface(data, sprites, number, palette)

    def draw_missile(self, screen: pygame.Surface, missile: Missile, left: int, top: int) -> bool:
        """False if it is not one of these."""
        pictures = self.missiles.get(missile.kind)
        if not pictures:
            return False
        picture = pictures[missile.time // self.POSE_FRAMES % len(pictures)]
        self.put(screen, pygame.transform.flip(picture, missile.speed_x > 0, False), missile.x - left, missile.y - top)
        return True


class CavePainter(Painter):
    def __init__(self, data: bytes, effects: EffectPainter) -> None:
        super().__init__()
        red, blue, gold, clown = (
            decode_palette(data, n)
            for n in (DRAGON_PALETTE, ARM_PALETTE, MASTER_PALETTE, CLOWN_PALETTE)
        )
        cave, master = read_block(data, CAVE_BLOCK), read_block(data, MASTER_BLOCK)
        cut = EffectPainter._picture
        self.dragon = Figures(data, DRAGON_FIGURES, cave, red)
        self.arms, self.balls = Figures(data, 0x10000, master, gold), Figures(data, BALL_FIGURES, master, clown)
        self.places = [[int.from_bytes(data[at + 2 * i : at + 2 * i + 2], "little") for i in range(n)]
                       for at, n in ((CHAIN_PLACES, 32), (HAMMER_PLACES, 16))]
        self.missiles = {
            "fire": [self.dragon.get(n)[0] for n in (0x124, 0x13C, 0x16C, 0x184)],
            "chute": [Figures(data, CHUTE_FIGURES, master, gold).get(n)[0] for n in (0x234, 0x244, 0x234, 0x254)],
            "thrown": [self.balls.get(0)[0]],
        }
        self.lava = self.burning(effects)
        self.glow = cut(cave, blue, 0x44, 2, 2)
        bolt = cut(cave, blue, 0x60, 2, 2)
        self.bolts = [bolt, pygame.transform.flip(bolt, True, False)]
        self.cups = {n: self.set_picture(data, CLOWN, n, clown) for n in range(CLOWN.count)}

    def draw_mover(self, screen: pygame.Surface, mover: Nore, left: int, top: int) -> None:
        picture = 0x34 if mover.grown < 0 else 0x60 if mover.grown > mover.LASTS else 0x48 if mover.squashed else 0x38
        if mover.grown > mover.LASTS - mover.BLINK and mover.grown % 2:
            return
        self.balls.draw(screen, picture, mover.x + 16 - left, mover.middle - top)

    def draw(self, screen: pygame.Surface, enemy, left: int, top: int) -> None:
        if isinstance(enemy, Dragon):
            self._draw_dragon(screen, enemy, left, top)
        elif isinstance(enemy, Orb):
            self.put(screen, self.lava[enemy.time // 3 % 3], enemy.x - left, enemy.y - top)
        elif isinstance(enemy, Lamp):
            if enemy.phase == "glow":
                self.put(screen, self.glow, enemy.x + 8 - left, enemy.y + 8 - top)
            elif enemy.phase == "bolt":
                for i, y in enumerate(range(int(enemy.y) + 8, int(enemy.y) + enemy.DOWN, 16)):
                    picture = self.bolts[(i + enemy.time // 3) % 2]
                    if enemy.time // 3 % 3 == 0:
                        picture = self.bleached(picture)
                    self.put(screen, picture, enemy.x + 8 - left, y - top)
        elif isinstance(enemy, Master):
            self._draw_master(screen, enemy, left, top)

    def _draw_dragon(self, screen, dragon: Dragon, left: int, top: int) -> None:
        turned = dragon.facing < 0
        if dragon.state == "dying":
            for x, y, *_ in dragon.loose:
                if dragon.time < 12 or dragon.time % 2:
                    self.dragon.draw(screen, 0xFC, x - left, y - top, turned)
            return
        points = dragon.neck
        for i, (x, y) in enumerate(points):
            picture = 0xFC
            if i == len(points) - 1:
                picture = 0x154 if dragon.shock else 0x10C if dragon.breathing else 0xE4
            white = dragon.white or i == dragon.spark and dragon.time % 2 == 0
            self.dragon.draw(screen, picture, x - left, y - top, turned, white)

    def _draw_master(self, screen, boss: Master, left: int, top: int) -> None:
        for hammer in boss.helpers:
            if hammer.state == "gone":
                continue
            place = int(hammer.angle + 4) % 256 // 8
            white = hammer.flash % 4 > 1 or hammer.health < hammer.WEAK and boss.age % 16 == 0
            if hammer.state == "on":
                turn = math.tau * hammer.angle / 256
                for far in (12, 24):
                    self.arms.draw(screen, self.places[0][place], boss.x + math.sin(turn) * far - left,
                                   boss.y - math.cos(turn) * far - top, white=white)
            self.arms.draw(screen, self.places[1][place % 16], hammer.x - left, hammer.y - top, white=white)
        if boss.state == "gone":
            return
        picture, (across, down) = self.cups[boss.face]
        if boss.white:
            picture = self.bleached(picture)
        screen.blit(picture, (int(boss.x) - left - across, int(boss.y) - top - down))
