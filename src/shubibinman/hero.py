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
SHOT_HEIGHT, SHOT_START = 17, 24  # start is a PLACEHOLDER distance in front of the hero


@dataclass(frozen=True)
class Attack:
    """What a pose does to an enemy: ROM 0x1816F-0x18254."""

    points: tuple[tuple[tuple[int, int], ...], ...]  # for each blow in the row, where it lands: forwards, down; tried in turn
    damage: int | tuple[int, ...]  # of each blow in a row that lands; the enemies' health is counted the same way
    heavy: bool = False  # knocks down, like the last blow of a row


SHOT_DAMAGE = 4 * 80  # it strikes four times, 80 each: ROM 0x18237 and 0x296C
SHOT_DELAY = 2
CHAIN_FRAMES = 40  # PLACEHOLDER: a longer pause starts the row of blows again


@dataclass(frozen=True)
class Moves:
    """Frame numbers. Sequences are ((frame, duration), ...)."""

    sprites: SpriteSet
    stand: int
    start: int
    run: tuple[int, ...]
    jump: int
    land: int
    ground_attacks: tuple[tuple[tuple[int, int], ...], ...]  # one per button press in a combo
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


RAITA = Moves(
    HEROES[0], stand=0, start=14, run=(11, 12, 13, 12), jump=15, land=2,
    ground_attacks=(((25, 5), (26, 6)),),
    air_attack=((35, 6),), attack_land=(2, 3),
    charge=(36, 36, 44) * 3 + (36, 36), charged=(46, 47, 47, 36),
    release=((38, 12),),  # PLACEHOLDER duration: at least 5
    crouch=10, drop=18, hurt=19, knocked=22, lying=23,
    hits={25: Attack((((8, -17), (18, -17)),) * 2 + (((18, -16),), ((19, -24),)), (60, 60, 88, 365)), 35: Attack((((24, -5),),), 90, True)},  # ROM 0x1816F-0x181A0
)
AZUKI = Moves(
    HEROES[1], stand=0, start=13, run=(10, 11, 12, 11), jump=14, land=2,
    ground_attacks=(((25, 3), (26, 8)), ((27, 9), (28, 5))),
    air_attack=((38, 9), (39, 60)),  # the second pose lasts until landing
    attack_land=(29, 5),
    charge=(29,) * 6 + (42,) * 6 + (43,) * 2, charged=(44, 44, 36, 36),
    release=((28, 6), (37, 4), (29, 30)),
    crouch=9, drop=17, hurt=18, knocked=21, lying=22,
    hits={25: Attack((((13, -17), (23, -17)),), 40), 27: Attack((((22, -10), (23, -24)),), 120 + 171, True), 38: Attack((((21, -9),),), 70, True)},  # ROM 0x181D3-0x18204; two beat a robot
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
        if not 0 <= column < self.layer.width:
            return SOLID
        if not 0 <= row < self.layer.height or (column, row) in self.opened:
            return 0
        number = self.layer.cell(column, row)
        return self.layer.collision[number] if number < len(self.layer.collision) else 0

    def blocked(self, x: float, feet: float) -> bool:
        """Would a hero standing at x with this foot height overlap a wall?"""
        return any(
            self.kind(side, y) == SOLID
            for side in (x - HALF_WIDTH, x + HALF_WIDTH - 1)
            for y in (feet - 1, feet - 16, feet - HEIGHT)
        )

    def deep(self, x: float, feet: float) -> bool:
        """Has somebody fallen into water, thorns or a pit?"""
        return feet > self.height or self.kind(x, feet + self.sink) == DEEP

    def burns(self, x: float, feet: float) -> bool:
        """Is somebody standing in spikes or lava?"""
        return any(self.kind(side, y) in BURNING for side in (x - 4, x + 3) for y in (feet - 2, feet - 18))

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
        self.landed, self.landed_at = 0, -100  # blows in a row that hit something, and when the last did
        self._clock = 0
        self.lost = 0  # life taken by the last blow, shown red for a moment
        self.safe = 0  # frames left of not being hittable
        self.swing = 0  # changes with every attack, so one swing hits an enemy once
        self.shot_ready = False  # true on the frame a charge shot leaves

    @property
    def attack(self) -> Attack | None:
        return self.moves.hits.get(self.frame) if self._attack else None

    def strength(self, attack: Attack) -> int:
        """What this blow takes. Blows that land in a row get stronger."""
        if isinstance(attack.damage, int):
            return attack.damage
        if self._clock - self.landed_at > CHAIN_FRAMES:
            self.landed = 0
        damage = attack.damage[self.landed]
        self.landed, self.landed_at = (self.landed + 1) % len(attack.damage), self._clock
        return damage

    @property
    def low(self) -> bool:
        """Is the smaller box the right one?"""
        return bool(self._crouching or self._hurt or self._attack and not self.grounded)

    def points(self, attack: Attack) -> list[tuple[float, float]]:
        """Where the blow lands now, on the map."""
        row = attack.points[self.landed % len(attack.points)]
        return [(self.x + self.facing * x, self.y + y) for x, y in row]

    def heavy(self, attack: Attack) -> bool:
        """Does the blow just counted by `strength` knock down?"""
        return attack.heavy or isinstance(attack.damage, tuple) and not self.landed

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
        self.shot_ready = False
        self._clock += 1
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
        self._move_x(0 if busy else direction, world)
        self._move_y(world)
        self.frame = self._pose()

    def _update_attack(self, held: frozenset[str], pressed: bool) -> None:
        moves = self.moves
        if self._charging:
            self._time += 1
            if "Y" not in held:
                full = self._time > len(moves.charge)
                self._charging = False
                self._attack, self._time = (moves.release, 0) if full else (None, 0)
                self._slide = 0
            return
        if self._attack:
            self._time += 1
            self._queued |= pressed
            self.shot_ready = self._attack is moves.release and self._time == SHOT_DELAY
            if self._time < sum(time for _, time in self._attack):
                return
            combo = self.grounded and self._queued and self._attack in moves.ground_attacks
            can_charge = self.grounded and "Y" in held and self._attack in moves.ground_attacks
            self._attack = None
            if combo:
                self._combo = (self._combo + 1) % len(moves.ground_attacks)
                self._begin(moves.ground_attacks[self._combo])
            elif can_charge and moves.charge:
                self._charging, self._time = True, 0
        elif pressed:
            self._combo = 0
            self._land = None
            self._begin(moves.ground_attacks[0] if self.grounded else moves.air_attack)

    def _begin(self, attack: tuple[tuple[int, int], ...]) -> None:
        self._attack, self._time, self._queued = attack, 0, False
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
        self._attack = None
        self._run = 0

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
