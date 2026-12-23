"""The enemies, traps and bosses of level 3: the forest and the clockwork castle.

How they look and what they do is from video B, 739-1173 s; see docs/findings.md.
Values marked PLACEHOLDER have not been measured.
"""
from __future__ import annotations

import pygame

from .blocks import read_block
from .effects import EffectPainter
from .enemies import Enemy, Missile, length, pose
from .hero import GRAVITY, SOLID, World
from .movers import Mover
from .museum import Fighter
from .sprites import HEDGEHOG, TWINS
from .tiles import decode_palette

FISH_PALETTE, WOOD_PALETTE, LIFT_PALETTE = 0x2995D, 0x2997D, 0x2999D
BLUE_PALETTE, RED_PALETTE = 0x2A297, 0x2A2B7
CASTLE_BLOCK, POND_BLOCK, BOMB_BLOCK = 7, 8, 25


class Hedgehog(Enemy):
    """Walks up to a hero, curls up, hops, and rolls at them with its blades out (ROM 0x11D43-0x11EA7)."""

    sprites, palette = HEDGEHOG, WOOD_PALETTE
    HURT, FLYING, LYING = 8, 8, 8
    WALK, WALK_POSE_FRAMES = (1, 2, 1, 0), 10
    WALK_SPEED, ROLL_DISTANCE, NOTICE_DISTANCE = 0.75, 90, 288
    STAND_FRAMES, CURL_FRAMES, ROLL_FRAMES = 10, 8, 42
    ROLL_X, HOP_Y = 3.0, -4.0

    @property
    def striking(self) -> bool:
        return self.state in ("hop", "roll")

    @property
    def strikes(self) -> tuple:
        return (0, -17), (0, -2)

    def _own_frame(self) -> int:
        if self.state == "curl":
            return 3
        if self.striking:
            return 5 + self.time // 3 % 2
        return self.WALK[self.time // self.WALK_POSE_FRAMES % 4] if self.state == "walk" else 1

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "curl":
            if self.time >= self.CURL_FRAMES:
                self.speed_x, self.speed_y = 0.0, self.HOP_Y
                self._enter("hop")
        elif self.state == "hop":
            if self._fly(world):
                self._face(gap)
                self._enter("roll")
        elif self.state == "roll":
            if self.time >= self.ROLL_FRAMES or not self._walk(self.ROLL_X, world):
                self._enter("guard")
        elif abs(gap) <= self.NOTICE_DISTANCE and (self.state == "walk" or self.time >= self.STAND_FRAMES):
            self._face(gap)
            if abs(gap) < self.ROLL_DISTANCE or not self._walk(self.WALK_SPEED, world):
                self._enter("curl")
            elif self.state != "walk":
                self._enter("walk")


class Fish(Enemy):
    """Leaps up from below the picture in a wide arc, and puffs up at the top, spikes out (ROM 0x12173-0x123F4)."""
    worth = 100
    painter = "forest"
    half, box, pushes = 15, (-15, 30, -20, 20), False
    full = 50  # ROM 0x1216B
    LEAP_X, LEAP_Y, FALL = 3.0, -6.0, 0.125
    BELOW, ASIDE = 240, 16
    SWELL, SPIKES = 4, 24

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.state = "leap"

    @property
    def strikes(self) -> tuple:
        return ((-10, -8), (10, -8))

    @property
    def striking(self) -> bool:
        return self.state == "puff" and self.SWELL <= self.time < self.SWELL + self.SPIKES

    def _own_frame(self) -> int:
        return 2 if self.striking else 1

    def hit(self, damage: int, direction: int) -> None:
        self.health -= damage
        self.facing = -direction
        self._enter("hurt")

    def _act(self, gap: float, height: float, world: World) -> None:
        if self.state == "guard":
            self._enter("leap")
        if self.state == "puff":
            if self.time >= self.SPIKES + 2 * self.SWELL:
                self._enter("leap")
            return
        before = self.speed_y
        self.speed_y += self.FALL
        self.x += self.speed_x
        self.y += self.speed_y
        if before < 0 <= self.speed_y:
            self._enter("puff")
        elif self.speed_y > 0 and self.y - world.view_top > self.BELOW + 16:
            self.x += self.ASIDE
            self.y, self.speed_y = float(world.view_top + self.BELOW), self.LEAP_Y
            self._face(gap)
            self.speed_x = self.facing * self.LEAP_X


class Trap:
    """Something in the castle that cannot be beaten."""

    is_boss, solid, striking, fist, white, painter = False, False, False, None, False, "forest"
    touching = False
    DAMAGE = 100  # to enemies; a hero always loses one cell
    half, tall = 8, 8

    def __init__(self, x: float, y: float) -> None:
        self.x, self.y = float(x), float(y)
        self.state, self.time, self.facing = "on", 0, -1
        self.missiles: list[Missile] = []

    def hit(self, damage: int, direction: int) -> None:
        pass

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self.time += 1
        self.missiles = []
        self._act(target_x, target_y, world)

    def _act(self, target_x: float, target_y: float, world: World) -> None:
        pass


class Plate(Trap):
    """A blue plate on the floor. Whoever steps on it sets off the spears in a wall or ceiling (ROM 0x136A9-0x13830)."""

    half, tall = 20, 12
    SPEED = 10.0
    UP_FRAMES = 6  # after the last foot has left it

    def __init__(self, x: float, y: float, spears: tuple = ()) -> None:
        super().__init__(x, y)
        self.spears = spears
        self.pressed = False  # it has to be let go before it works again
        self.rest = 0

    def _act(self, target_x: float, target_y: float, world: World) -> None:
        before, on = self.pressed, abs(target_x - self.x) < self.half and abs(target_y - self.y) < self.tall
        self.rest = self.UP_FRAMES if on else max(0, self.rest - 1)
        self.pressed = self.rest > 0
        if self.pressed and not before:
            self.missiles = [
                Missile("spear" if way else "spear down", x, y,
                        way * self.SPEED, down * self.SPEED, 0.0)
                for x, y, way, down in self.spears
            ]

    GLEAM_EVERY, GLEAM_FRAMES = 27, 3  # white at 947.00, 947.22 and 947.66 s; PLACEHOLDER rhythm

    @property
    def gleaming(self) -> bool:
        return self.time % self.GLEAM_EVERY < self.GLEAM_FRAMES


class Saw(Trap):
    """A toothed wheel that rolls to and fro between whatever stands in its way (ROM 0x13356-0x13486)."""

    SPEED, HALF, GRAVITY, MOST = 1.5, 16, 0.3125, 10.0
    DAMAGE = 300

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.facing, self.speed_y = 1, 0.0
        self.sunk = False  # half of it is below the floor; on a beam all of it is seen

    @property
    def harm_box(self) -> tuple:
        return self.x - 8, self.y - 8, 16, 16

    def _act(self, target_x: float, target_y: float, world: World) -> None:
        self.speed_y = min(self.MOST, self.speed_y + self.GRAVITY)
        floor = world.floor(self.x, self.y, self.y + self.speed_y)
        if floor is not None:
            self.y, self.speed_y = float(floor), 0.0
            self.sunk = world.kind(self.x, self.y) == SOLID
        else:
            self.y += self.speed_y
        if world.kind(self.x + self.facing * self.HALF, self.y - 8) & SOLID:
            self.facing = -self.facing
        else:
            self.x += self.facing * self.SPEED


class Twin(Fighter):
    """One of the two robots on the roof: darts about, runs as a hound, and flies as a bird dropping bombs
    (ROM 0x162D8-0x16740)."""
    worth = 3000
    sprites = TWINS
    bar_width = 80
    full = 1400  # ROM 0x161B2 and 0x1621D
    SAFE = 60
    HURT_POSES = {"flinch": 14, "knocked": 11, "beaten": 11, "lying": 13, "gone": 13}
    LAND = ((14, 4), (0, 8))
    WAIT_FRAMES, DART_FRAMES, DART_SPEED, AFTER_FRAMES = 7, 9, 9.0, 5
    HOUND, HOUND_HEIGHT = (10, 70), 30  # changes for a hero this far in front of it
    CHANGE = ((16, 8), (17, 7), (18, 6), (19, 6), (20, 6))
    RUN, RUN_POSE_FRAMES, RUN_SPEED, RUN_FRAMES, RUN_SLOW = (21, 22, 23, 24, 25, 26), 4, 5.0, 32, 0.0859
    BIRD, BIRD_HEIGHT = 100, 60
    CLIMB, OPEN_AT = -9.0, -4.0
    UNFOLD = ((1, 5), (2, 5), (3, 5), (4, 5), (5, 5), (6, 5), (7, 5))
    FLY_SPEED, FLY_FRAMES, BOMB_EVERY = 4.0, 32, 13
    FOLD = ((9, 3), (7, 3), (8, 3))
    FALLING = ((9, 5), (6, 5), (5, 5), (4, 5), (3, 5), (2, 5), (1, 5), (15, 7))

    def __init__(self, x: float, y: float, name: str = "NIN1", palette: int = BLUE_PALETTE) -> None:
        super().__init__(x, y)
        self.name, self.palette = name, palette
        self.beaten_by = 0

    @property
    def striking(self) -> bool:
        return self.state == "hound"

    @property
    def strikes(self) -> tuple:
        return (16, -13), (0, -13)

    @property
    def frame(self) -> int:
        if self.state in self.HURT_POSES:
            return self.HURT_POSES[self.state]
        if self.state == "hound":
            return self.RUN[self.time // self.RUN_POSE_FRAMES % len(self.RUN)]
        if self.state == "change back":
            return pose(self.CHANGE[::-1], self.time)
        moves = {"land": self.LAND, "change": self.CHANGE, "unfold": self.UNFOLD, "fold": self.FOLD, "falling": self.FALLING}
        if self.state in moves:
            return pose(moves[self.state], self.time)
        return {"bird": 7 if self.time < 4 else 8}.get(self.state, 15)

    def update(self, target_x: float, target_y: float, world: World) -> None:
        self._tick()
        self.safe = max(0, self.safe - 1)
        if self._suffer(world):
            return
        gap, height = target_x - self.x, target_y - self.y
        state = self.state
        if state in ("leap", "falling"):
            if self._fly(world):
                self.speed_x = 0.0
                self._enter("land")
        elif state == "land":
            if self.time >= length(self.LAND):
                self._choose(gap, height)
        elif state == "wait":
            if self.time >= self.WAIT_FRAMES:
                self.speed_x = self.facing * self.DART_SPEED
                self._enter("dart")
        elif state == "dart":
            if world.blocked(self.x + self.speed_x, self.y):
                self.facing = -self.facing
                self.speed_x = self.facing * (self.DART_SPEED - 1)
            else:
                self.x += self.speed_x
            if self.time >= self.DART_FRAMES:
                self._enter("after")
        elif state == "after":
            if self.time >= self.AFTER_FRAMES:
                self._enter("land")
        elif state == "change":
            if self.time >= length(self.CHANGE):
                self.speed_x = self.facing * self.RUN_SPEED
                self._enter("hound")
        elif state in ("hound", "change back"):
            if not world.blocked(self.x + self.speed_x, self.y):
                self.x += self.speed_x
            if state == "hound":
                if self.time >= self.RUN_FRAMES:
                    self._enter("change back")
            else:
                self.speed_x = self.facing * max(0.0, abs(self.speed_x) - self.RUN_SLOW)
                if self.time >= length(self.CHANGE):
                    self._enter("land")
        else:
            self._soar(world)

    def _soar(self, world: World) -> None:
        if self.state in ("climb", "unfold"):
            self.speed_x = 0.0
            self.speed_y = min(0.0, self.speed_y + GRAVITY)
            self.y += self.speed_y
            if self.state == "climb" and self.speed_y >= self.OPEN_AT:
                self._enter("unfold")
            elif self.state == "unfold" and self.time >= length(self.UNFOLD):
                self.speed_x = self.facing * self.FLY_SPEED
                self._enter("bird")
            return
        wall = world.blocked(self.x + self.speed_x, self.y)
        if not wall:
            self.x += self.speed_x
        if self.state == "bird":
            if self.time % self.BOMB_EVERY == 1:
                self.missiles = [Missile("bomb", self.x, self.y - 4, 0.0, 0.0, 0.125)]
            if wall or self.time >= self.FLY_FRAMES:
                self._enter("fold")
        elif self.time >= length(self.FOLD):
            self.speed_x, self.speed_y = self.speed_x / 2, -3.0
            self._enter("falling")

    def _choose(self, gap: float, height: float) -> None:
        self._face(gap)
        ahead = gap * self.facing
        if self.HOUND[0] <= ahead <= self.HOUND[1] and abs(height) < self.HOUND_HEIGHT:
            self._enter("change")
        elif 0 <= ahead <= self.BIRD and abs(height) < self.BIRD_HEIGHT + 32:
            self.speed_y = self.CLIMB
            self._enter("climb")
        else:
            self._enter("wait")


class Twins(Twin):
    """NIN1, who brings NIN2 along."""

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.helpers = [Twin(x + 110, y - 90, "NIN2", RED_PALETTE)]


class ForestPainter:
    """Draws what is put together from single tiles."""

    def __init__(self, data: bytes) -> None:
        fish, wood, metal, blue = (
            decode_palette(data, n) for n in (FISH_PALETTE, WOOD_PALETTE, LIFT_PALETTE, BLUE_PALETTE)
        )
        castle, pond, bombs = (read_block(data, n) for n in (CASTLE_BLOCK, POND_BLOCK, BOMB_BLOCK))
        cut = EffectPainter._picture
        self.fish = [cut(pond, fish, 0x08, 3, 2), cut(pond, fish, 0x08, 3, 2), cut(pond, fish, 0x48, 4, 3),
                     cut(pond, fish, 0x4C, 3, 3)]
        self.log = self._log(cut(pond, wood, 0x00, 6, 4))
        self.lift = self._mirrored(cut(castle, metal, 0x2A, 3, 2), 24)
        self.plate = self._mirrored(cut(castle, wood, 0x46, 3, 1), 24)
        self.gleam = pygame.transform.flip(self._mirrored(cut(castle, wood, 0x66, 3, 1), 24), False, True)
        self.wheel = self._mirrored(cut(castle, fish, 0x08, 2, 3), 13)
        self.spear = pygame.Surface((32, 8), pygame.SRCALPHA)
        self.spear.blit(cut(castle, fish, 0x52, 2, 1), (0, 0))
        self.spear.blit(cut(castle, fish, 0x44, 2, 1), (16, 0))
        self.spear_down = pygame.transform.flip(cut(castle, fish, 0x40, 1, 4), False, True)
        self.bomb = cut(bombs, blue, 0x0A, 2, 2)
        self.burst = [cut(bombs, blue, n, 2, 2) for n in (0x00, 0x02, 0x04, 0x06, 0x08, 0x0C)]
        self._white: dict[int, pygame.Surface] = {}

    @staticmethod
    def _mirrored(half: pygame.Surface, middle: int) -> pygame.Surface:
        """The left half is in the ROM; the right half is the same, turned round."""
        whole = pygame.Surface((middle * 2, half.get_height()), pygame.SRCALPHA)
        whole.blit(half, (0, 0), (0, 0, middle, half.get_height()))
        whole.blit(pygame.transform.flip(whole.subsurface((0, 0, middle, half.get_height())), True, False), (middle, 0))
        return whole

    @staticmethod
    def _log(short: pygame.Surface) -> pygame.Surface:
        """In the game it is 64 px long, with the knot on the left."""
        whole = pygame.Surface((64, 32), pygame.SRCALPHA)
        whole.blit(short, (16, 0))
        whole.blit(short, (0, 0), (0, 0, 24, 32))
        return pygame.transform.flip(whole, True, False)

    def _bleached(self, picture: pygame.Surface) -> pygame.Surface:
        if id(picture) not in self._white:
            white = picture.copy()
            white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
            self._white[id(picture)] = white
        return self._white[id(picture)]

    def draw_mover(self, screen: pygame.Surface, mover: Mover, left: int, top: int) -> None:
        picture = self.log if mover.kind == "log" else self.lift
        screen.blit(picture, (int(mover.x) - left, mover.top - top))

    def draw(self, screen: pygame.Surface, enemy, left: int, top: int) -> None:
        x, y = int(enemy.x) - left, int(enemy.y) - top
        if isinstance(enemy, Fish):
            picture = self.fish[3 if enemy.state in ("hurt", "flying", "lying") else enemy.frame]
            if enemy.white:
                picture = self._bleached(picture)
            picture = pygame.transform.flip(picture, enemy.facing < 0, False)
            screen.blit(picture, (x - picture.get_width() // 2, y - picture.get_height()))
        elif isinstance(enemy, Plate):
            screen.blit(self.gleam if enemy.gleaming else self.plate, (x - 24, y - 8))
        elif isinstance(enemy, Saw):
            screen.blit(self.wheel, (x - 13, y - 12), (0, 0, 26, 12 if enemy.sunk else self.wheel.get_height()))

    def draw_missile(self, screen: pygame.Surface, missile: Missile, left: int, top: int) -> bool:
        """False if it is not one of these."""
        if missile.kind == "spear":
            picture = pygame.transform.flip(self.spear, missile.speed_x < 0 or missile.leftward, False)
        elif missile.kind == "spear down":
            picture = self.spear_down
        elif missile.kind == "bomb":
            picture = self.bomb
        elif missile.kind == "burst":
            picture = self.burst[min(5, missile.time // 5)]
        else:
            return False
        width, height = picture.get_size()
        screen.blit(picture, (int(missile.x) - left - width // 2, int(missile.y) - top - height // 2))
        return True
