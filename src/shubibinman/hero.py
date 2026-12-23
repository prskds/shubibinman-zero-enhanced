"""How the heroes move. Numbers were measured from video; see docs/findings.md.

Values marked PLACEHOLDER have not been measured.
"""
from __future__ import annotations

from dataclasses import dataclass

from .sprites import HEROES, SpriteSet
from .stages import Layer

SOLID, PLATFORM = 0xC0, 0x80
DEEP = 0x02  # under the ponds and among the thorns of level 3
BURNING = (0x01, 0x03)  # the spikes of level 5 and the lava of level 4

RUN_SPEED = 2.0
START_SPEED, START_FRAMES = 1.0, 6  # the first step is slower
JUMP_SPEED, JUMP_RISE_FRAMES = 4.0, 11  # constant rise, then gravity takes over
GRAVITY = 80 / 256
MAX_FALL = 8.0
LAND_FRAMES = 3
HALF_WIDTH = 8  # from Azuki stopping against a crate
HEIGHT = 32  # PLACEHOLDER
RUN_POSE_FRAMES = 6
SLIDE_SPEED = 1.0  # attacking while running; 0.7-0.9 was measured for Raita
DROP_FRAMES, DROP_DISTANCE = 8, 16  # hangs, then falls through the platform
HURT_FRAMES = 10  # frozen before being knocked back
KNOCKBACK_X, KNOCKBACK_Y = 2.0, -3.0
BOUNCE_Y = -2.0
DOWN_FRAMES = 26  # from first touching the ground to standing up
SAFE_FRAMES = 60  # cannot be hit again for this long after standing up: ROM 0x2E3B
CELL = 8  # one cell of the life bar, in pixels. Every blow costs exactly one: ROM 0x2ED5
START_CELLS = 4  # ROM 0x5271; more are earned with points, see demo.py
HEALTH = START_CELLS * CELL
SHOT_HEIGHT, SHOT_START = 16, 16  # ROM 0x28E4


@dataclass(frozen=True)
class Attack:
    """What a pose does to an enemy: ROM 0x1816F-0x18254."""

    points: tuple[tuple[int, int], ...]  # where it lands: forwards, down; tried in turn
    damage: int  # the enemies' health is counted the same way
    heavy: bool = False  # knocks down


SHOT_DAMAGE = 4 * 80  # it strikes four times, 80 each: ROM 0x18237 and 0x296C
SHOT_DELAY = 2
NOTHING: frozenset[str] = frozenset()
DIRECTIONS = frozenset({"left", "right", "up", "down"})
HELD = 999  # frames: until something else ends the pose
# The special moves: ROM 0x32C7-0x34BE and 0x2829-0x2DB0
TURN_FRAMES = 15  # the last turn of the direction buttons must be this recent
RISE_X, RISE_Y = 1.0, -5.0
DASH_X = 3.0
LOADED_FRAMES, LOADED_CHARGING = 40, 100  # how long a partner's shot stays in a hero, longer if a charge begins with it
RUSH_X, RUSH_FRAMES = 6.0, 18
BEAM_FRAMES, BEAM_EVERY = 39, 4


@dataclass(frozen=True)
class Moves:
    """Frame numbers. Sequences are ((frame, duration), ...)."""

    sprites: SpriteSet
    stand: int
    start: int
    run: tuple[int, ...]
    jump: int
    land: int
    ground_attacks: tuple[tuple[tuple[int, int], ...], ...]  # a row of blows: the next follows if the last one landed
    air_attack: tuple[tuple[int, int], ...]
    attack_land: tuple[int, int]
    charge: tuple[int, ...]  # one per frame until the charge is full
    charged: tuple[int, ...]  # then these repeat
    release: tuple[tuple[int, int], ...]
    crouch: int
    drop: int
    hurt: int
    knocked: int
    lying: int
    hits: dict[int, Attack]  # by frame
    crouch_attack: tuple[tuple[int, int], ...]
    joint: tuple[tuple[int, int], ...]  # after the partner's shot
    rise: tuple[tuple[int, int], ...] = ()  # Raita's: up, then down, then on the ground
    rise_fall: tuple[tuple[int, int], ...] = ()
    rise_land: tuple[tuple[int, int], ...] = ()
    dash: tuple[tuple[int, int], ...] = ()  # Azuki's


RAITA = Moves(
    HEROES[0], stand=0, start=14, run=(11, 12, 13, 12), jump=15, land=2,
    ground_attacks=(((25, 5), (26, 6)), ((25, 5), (26, 6)), ((27, 2), (28, 7), (12, 4)),
                    ((12, 4), (10, 3), (29, 2), (30, 13), (12, 3))),  # ROM 0x182A8-0x182E0
    air_attack=((35, HELD),), attack_land=(2, 3),
    charge=(36, 36, 44) * 3 + (36, 36), charged=(46, 47, 47, 36),
    release=((38, 15),),  # ROM 0x18302
    crouch=10, drop=18, hurt=19, knocked=22, lying=23,
    hits={25: Attack(((8, -17), (18, -17)), 60), 28: Attack(((18, -16),), 88), 30: Attack(((19, -24),), 365, True),
          34: Attack(((24, -5),), 90, True), 35: Attack(((18, -12), (0, 0)), 100),
          42: Attack(((18, -33), (18, -15), (18, -4)), 100, True),
          39: Attack(((20, -15),), 780, True), 40: Attack(((20, -15),), 780, True)},  # ROM 0x1816F-0x181D2, 0x1824B
    crouch_attack=((32, 4), (34, 5), (33, 6), (10, 2)), joint=((39, 2), (40, 2)) * (RUSH_FRAMES // 4) + ((39, 2),),
    rise=((42, HELD),), rise_fall=((41, 4), (43, HELD)), rise_land=((33, 6), (10, 4)),
)
AZUKI = Moves(
    HEROES[1], stand=0, start=13, run=(10, 11, 12, 11), jump=14, land=2,
    ground_attacks=(((25, 3), (26, 8)), ((27, 9), (28, 5))),
    air_attack=((35, HELD),), attack_land=(29, 5),
    charge=(29,) * 6 + (42,) * 6 + (43,) * 2, charged=(44, 44, 36, 36),
    release=((28, 6), (37, 4), (29, 30)),
    crouch=9, drop=17, hurt=18, knocked=21, lying=22,
    hits={25: Attack(((13, -17), (23, -17)), 40), 27: Attack(((22, -10), (23, -24)), 120 + 171, True),
          31: Attack(((21, -9),), 70, True), 35: Attack(((16, -12), (0, 0)), 110),
          **{frame: Attack(((25, -27), (24, -15), (23, -3)), 70, True) for frame in (38, 39, 40)}},  # ROM 0x181D3-0x18236
    crouch_attack=((29, 7), (30, 3), (31, 3), (32, 4), (33, 5), (34, 6), (9, 4)), joint=((28, 7), (37, 3), (29, 29)),
    dash=((38, 9), (39, 9), (40, HELD)),
)


class World:
    """Collision queries against a stage layer, in pixels."""

    def __init__(self, layer: Layer, ground: tuple[tuple[int, int, int], ...] = ()) -> None:
        """`ground` stands in for a missing collision table: (left, right, height) of each floor."""
        self.ground = ground
        if layer.collision is None and not ground:
            raise ValueError(f"map {layer.info.map} has no collision data")
        self.layer = layer
        self.width, self.height = layer.width * 16, layer.height * 16
        self._columns, self._rows = layer.width, layer.height
        table = layer.collision
        self._kinds = None if ground else bytes(table[n] if n < len(table) else 0 for n in layer.cells)  # of every cell
        self.opened: set[tuple[int, int]] = set()  # cells of doors that were broken down
        self.posts: set[tuple[int, int]] = set()  # cells that only count as open for planning, if there is no other way
        self.movers: list = []  # logs and lifts, see movers.py
        self.plates: list[tuple[float, float]] = []  # hurtful things on the floor, for the self-playing hero
        self.clock = 0  # frames since the game began; some traps go by it
        self.view_top = 0  # the top edge of the picture; some creatures come up from below it
        self.sink = 0  # how far above the deadly cells of a pond a hero is already lost

    def kind(self, x: float, y: float) -> int:
        if self.ground:
            return next((SOLID if y >= top else 0 for left, right, top in self.ground if left <= x < right), SOLID)
        column, row = int(x // 16), int(y // 16)
        if not 0 <= column < self._columns:
            return SOLID
        if not 0 <= row < self._rows or self.opened and (column, row) in self.opened:
            return 0
        return self._kinds[row * self._columns + column]

    def blocked(self, x: float, feet: float) -> bool:
        """Would a hero standing at x with this foot height overlap a wall?"""
        kind = self.kind
        for side in (x - HALF_WIDTH, x + HALF_WIDTH - 1):
            for y in (feet - 1, feet - 16, feet - HEIGHT):
                if kind(side, y) == SOLID:
                    return True
        return False

    def deep(self, x: float, feet: float) -> bool:
        """Has somebody fallen into water, thorns or a pit?"""
        return feet > self.height or self.kind(x, feet + self.sink) == DEEP

    def burns(self, x: float, feet: float) -> bool:
        """Is somebody standing in spikes or lava?"""
        kind = self.kind
        return (
            kind(x - 4, feet - 2) in BURNING or kind(x - 4, feet - 18) in BURNING
            or kind(x + 3, feet - 2) in BURNING or kind(x + 3, feet - 18) in BURNING
        )

    def step(self, riders: list) -> None:
        """Move the logs and lifts, and whoever stands on them."""
        for mover in self.movers:
            on = [who for who in riders if who.grounded and who.y == mover.top and mover.under(who.x)]
            mover.step(bool(on))
            for who in on:
                if not self.blocked(who.x, mover.top):
                    who.y = float(mover.top)
                self.carry(mover, who)

    def carry(self, mover, who) -> None:
        """Take somebody along sideways."""
        if mover.dx and not self.blocked(who.x + mover.dx, who.y):
            who.x += mover.dx

    def riding(self, x: float, feet: float):
        """The log or lift somebody stands on."""
        return next((m for m in self.movers if m.top == feet and m.under(x)), None)

    def floor(self, x: float, old: float, new: float) -> float | None:
        """The first surface that feet moving down from old to new would land on."""
        found = None
        for mover in self.movers:
            if old <= max(mover.top, mover.before) and mover.top <= new and mover.under(x):
                found = mover.top if found is None else min(found, mover.top)
        row = -(-(old - 0.99) // 16)  # feet that are not a whole pixel too low still count: walls let them in
        while row * 16 <= new:
            for side in (x - HALF_WIDTH, x + HALF_WIDTH - 1):
                if self.kind(side, row * 16) in (SOLID, PLATFORM):
                    return row * 16 if found is None else min(found, row * 16)
            row += 1
        return found


class Hero:
    def __init__(self, moves: Moves, x: float, y: float) -> None:
        self.moves = moves
        self.x, self.y = float(x), float(y)  # centre and feet
        self.speed_y = 0.0
        self.facing = 1
        self.grounded = False
        self.frame = moves.stand
        self.hit_wall = False
        self._previous: frozenset[str] = frozenset()
        self._rise = 0
        self._run = 0
        self._land: tuple[int, int] | None = None  # frame, time left
        self._attack: tuple[tuple[int, int], ...] | None = None
        self._time = 0  # since the attack or charge began
        self._combo = 0
        self._queued = False
        self._charging = False
        self._slide = 0  # direction
        self._crouching = False
        self._drop = 0  # frames left hanging
        self._hurt = ""  # "", "hit", "knocked" or "down"
        self._hurt_time = 0
        self._bounced = False
        self.most = HEALTH  # how much life there is room for
        self.health = HEALTH
        self._touched = False  # did this blow land?
        self.full_jumps = True  # the button counts as held until the top; for whoever is not played by hand
        self.lost = 0  # life taken by the last blow, shown red for a moment
        self.safe = 0  # frames left of not being hittable
        self.swing = 0  # changes with every attack, so one swing hits an enemy once
        self.shot_ready = False  # true on the frame a charge shot leaves
        self.beam_ready = False  # and on those a part of the beam does
        self.loaded = 0  # frames left of the partner's shot
        self._turn, self._turn_time = NOTHING, 0  # the direction buttons now, and for how long
        self._turns: tuple = ()  # those before, latest first, each with its time; a tuple, as the planner copies heroes
        self._dashed = False  # since leaving the ground
        self._pushed = 0  # the way a special move goes

    @property
    def attack(self) -> Attack | None:
        return self.moves.hits.get(self.frame) if self._attack else None

    @property
    def low(self) -> bool:
        """Is the smaller box the right one?"""
        return bool(self._crouching or self._hurt or self._attack and (not self.grounded or self._attack is self.moves.crouch_attack))

    @property
    def charging(self) -> bool:
        return self._charging

    def hit_something(self) -> None:
        """A blow landed. Those in the air and the rush are over then."""
        self._touched = True
        if self._attack in (self.moves.air_attack, self.moves.joint):
            self._attack = None

    def _turned(self) -> bool:
        """Forward, then down, then a side again: what Raita's rising blow asks for."""
        now = self._turn
        if "up" in now or not {"left", "right"} & now:
            return False
        ahead = "right" if self.facing > 0 else "left"
        since = 0  # our rule: rolling over the diagonals may take more steps than the three the original looks at
        for (before, _), (middle, lasted) in zip(self._turns[1:], self._turns):
            since += lasted
            if since >= TURN_FRAMES:
                return False
            if "down" in middle and ahead in before:
                return True
        return False

    def points(self, attack: Attack) -> list[tuple[float, float]]:
        """Where the blow lands now, on the map."""
        return [(self.x + self.facing * x, self.y + y) for x, y in attack.points]

    def hit(self, direction: int) -> bool:
        """Take a blow travelling in this direction. It costs a cell, whoever strikes it."""
        if self._hurt or self.safe:
            return False
        self.lost = min(CELL, self.health)
        self.health -= self.lost
        self.facing = -direction
        self._attack, self._charging, self._land = None, False, None
        self._crouching, self._drop, self._run = False, 0, 0
        self._hurt, self._hurt_time, self._bounced = "hit", 0, False
        self.frame = self.moves.hurt
        return True

    def _update_hurt(self, world: World) -> None:
        self._hurt_time += 1
        if self._hurt == "hit":
            if self._hurt_time < HURT_FRAMES:
                return
            self._hurt, self.speed_y, self._rise = "knocked", KNOCKBACK_Y, 0
            self.grounded = False
        if self._hurt == "knocked" and not world.blocked(self.x - self.facing * KNOCKBACK_X, self.y):
            self.x -= self.facing * KNOCKBACK_X
        if not self.grounded:
            self._move_y(world)
            self._land = None
            if self.grounded and self._hurt == "knocked":
                self._hurt, self._hurt_time = "down", 0
            if self.grounded and not self._bounced:
                self._bounced, self.grounded, self.speed_y = True, False, BOUNCE_Y
        if self._hurt == "down" and self.grounded and self._hurt_time >= DOWN_FRAMES:
            self._hurt, self.safe = "", SAFE_FRAMES
            self.frame = self.moves.stand
            return
        self.frame = self.moves.lying if self._hurt == "down" else self.moves.knocked

    def update(self, held: frozenset[str], world: World) -> None:
        pressed = held - self._previous
        self._previous = held
        self.shot_ready = self.beam_ready = False
        self.loaded = max(0, self.loaded - 1)
        turn = held & DIRECTIONS
        if turn != self._turn:
            self._turns = ((self._turn, self._turn_time), *self._turns[:3])
            self._turn, self._turn_time = turn, 0
        self._turn_time += 1
        if self._hurt:
            self._update_hurt(world)
            return
        self.safe = max(0, self.safe - 1)
        if self._drop:
            self._drop -= 1
            if not self._drop:
                self.y += DROP_DISTANCE
                self.speed_y, self._rise = 0.0, 0
            return
        direction = ("right" in held) - ("left" in held)
        self._update_attack(held, "Y" in pressed)
        if self._special(world):
            return
        self._crouching = (
            self.grounded and "down" in held and not (self._attack or self._charging or self._land)
        )
        if self._crouching and "B" in pressed and self._on_platform(world):
            self.grounded, self._crouching = False, False
            self._drop, self._run = DROP_FRAMES, 0
            self.frame = self.moves.drop
            return
        busy = self.grounded and (self._attack or self._charging or self._land or self._crouching)
        if direction and not self._attack and not self._charging:
            self.facing = direction
        if self.grounded and "B" in pressed and not (self._attack or self._charging or self._crouching):
            self.grounded = False
            self._land = None
            self._rise = JUMP_RISE_FRAMES
            self.speed_y = -JUMP_SPEED
            busy = False
        if self.grounded and self._attack and self._slide:
            target = self.x + self._slide * SLIDE_SPEED
            if not world.blocked(target, self.y):
                self.x = target
        if self._rise and "B" not in held and not self.full_jumps:  # let go: it slows down from here on
            self._rise = 0
        self._move_x(0 if busy else direction, world)
        self._move_y(world)
        self.frame = self._pose()

    def _update_attack(self, held: frozenset[str], pressed: bool) -> None:
        moves = self.moves
        if self._charging:
            self._time += 1
            if "Y" not in held:
                full = self._time > len(moves.charge) or self.loaded
                self._charging = False
                self._attack, self._time = (moves.release, 0) if full else (None, 0)
                if full and self.loaded:
                    self._attack, self.loaded = moves.joint, 0
                    self.swing += 1
                self._slide = 0
            return
        if self._attack:
            self._time += 1
            self._queued |= pressed
            if pressed and not self.grounded and self._attack is moves.air_attack:
                self._dash(held)
            self.shot_ready = self._attack is moves.release and self._time == SHOT_DELAY
            if self._time < sum(time for _, time in self._attack):
                return
            combo = self.grounded and self._queued and self._attack in moves.ground_attacks
            can_charge = self.grounded and "Y" in held and self._attack in moves.ground_attacks
            self._attack = None
            if combo:
                if self._touched:
                    self._combo = (self._combo + 1) % len(moves.ground_attacks)
                elif self._combo > 1:
                    self._combo = 0
                self._begin(moves.ground_attacks[self._combo])
            elif can_charge and moves.charge:
                self._charging, self._time = True, 0
                self.loaded = LOADED_CHARGING if self.loaded else 0
        elif pressed:
            self._combo = 0
            self._land = None
            if not self.grounded:
                self._begin(moves.air_attack)
            elif moves.rise and self._turned():
                self._begin(moves.rise)
                self.grounded, self._rise, self.speed_y, self._pushed = False, 0, RISE_Y, self.facing
            elif "down" in held:
                self._begin(moves.crouch_attack)
                self._slide = 0
            else:
                self._begin(moves.ground_attacks[0])

    def _dash(self, held: frozenset[str]) -> None:
        way = ("right" in held) - ("left" in held)
        if self.moves.dash and way and not self._dashed:
            self._begin(self.moves.dash)
            self._dashed, self._pushed, self.facing, self._rise, self.speed_y = True, way, way, 0, 0.0

    def _begin(self, attack: tuple[tuple[int, int], ...]) -> None:
        self._attack, self._time, self._queued, self._touched = attack, 0, False, False
        self._slide = self.facing if self.grounded and self._run else 0
        self.swing += 1

    def _move_x(self, direction: int, world: World) -> None:
        self.hit_wall = False
        if not direction:
            self._run = 0
            return
        slow = self.grounded and self._run < START_FRAMES
        self._run += 1
        target = self.x + direction * (START_SPEED if slow else RUN_SPEED)
        if world.blocked(target, self.y):
            self.hit_wall = True
            edge = target + direction * HALF_WIDTH
            wall = (edge // 16) * 16 if direction > 0 else (edge // 16 + 1) * 16
            snapped = wall - direction * HALF_WIDTH
            if (snapped - self.x) * direction <= 0 or world.blocked(snapped, self.y):
                return
            target = snapped
        self.x = target

    def _on_platform(self, world: World) -> bool:
        """Standing only on something that can be dropped through?"""
        kinds = {world.kind(side, self.y) for side in (self.x - HALF_WIDTH, self.x + HALF_WIDTH - 1)}
        return PLATFORM in kinds and SOLID not in kinds

    def _move_y(self, world: World) -> None:
        if self.grounded:
            if self._land:
                frame, left = self._land
                self._land = (frame, left - 1) if left > 1 else None
            if world.floor(self.x, self.y, self.y) is not None:
                return
            self.grounded, self.speed_y, self._rise = False, 0.0, 0
        if self._rise:
            self._rise -= 1
        else:
            self.speed_y = min(MAX_FALL, self.speed_y + GRAVITY)
        old, new = self.y, self.y + self.speed_y
        if self.speed_y < 0:
            if world.blocked(self.x, new):  # bumped a ceiling: PLACEHOLDER response
                self.speed_y, self._rise = 0.0, 0
            else:
                self.y = new
            return
        floor = world.floor(self.x, old, new)
        if floor is None:
            self.y = new
            return
        self.y, self.speed_y, self.grounded = float(floor), 0.0, True
        self._land = self.moves.attack_land if self._attack else (self.moves.land, LAND_FRAMES)
        rose = self._attack and self._attack in (self.moves.rise, self.moves.rise_fall)
        self._attack, self._run, self._dashed = None, 0, False
        if rose:
            self._land = None
            self._attack, self._time, self._slide = self.moves.rise_land, 0, 0

    def _special(self, world: World) -> bool:
        """The moves that go their own way, whatever is held."""
        moves, attack = self.moves, self._attack
        if not attack or attack not in (moves.rise, moves.rise_fall, moves.dash, moves.joint):
            return False
        if attack is moves.joint:
            self.beam_ready = moves is AZUKI and self._time % BEAM_EVERY == 0
            step = RUSH_X * self.facing if moves is RAITA else -float(self.facing) if self.beam_ready else 0.0
        else:
            step = self._pushed * (DASH_X if attack is moves.dash else RISE_X)
        if step and not world.blocked(self.x + step, self.y):
            self.x += step
        elif step and attack is moves.joint and moves is RAITA:
            self._attack = None
        if attack is not moves.joint:
            self._move_y(world)
            if self._attack is moves.rise and self.speed_y >= 0:
                self._attack, self._time = moves.rise_fall, 0
        self.frame = self._pose()
        return True

    def _pose(self) -> int:
        moves = self.moves
        if self._charging:
            time = self._time - len(moves.charge)
            return moves.charge[time] if time < 0 else moves.charged[time % len(moves.charged)]
        if self._attack:
            time = self._time
            for frame, duration in self._attack:
                if time < duration:
                    return frame
                time -= duration
        if not self.grounded:
            return moves.jump
        if self._land:
            return self._land[0]
        if self._crouching:
            return moves.crouch
        if not self._run:
            return moves.stand
        if self._run <= START_FRAMES:
            return moves.start
        return moves.run[(self._run - START_FRAMES - 1) // RUN_POSE_FRAMES % len(moves.run)]
