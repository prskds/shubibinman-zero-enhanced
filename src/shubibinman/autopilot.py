"""Plays the heroes by themselves, for the demo and for the hero nobody is controlling."""
from __future__ import annotations

from .contact import aside, boxes_of, in_reach
from .hero import GRAVITY, JUMP_RISE_FRAMES, JUMP_SPEED, Hero, World
from .planner import NOTHING, Planner

CHARGE_FRAMES = 40  # long enough for a full charge
CHARGE_PAUSE = 200
LOOK_AHEAD, SHY = 45, 20  # frames; how near something flying may come
PATIENCE = 200  # frames that it dodges on one spot
CLOSE = 16  # distance to the enemy's edge at which to throw punches
ANGRY_AFTER = 4
FLEE_FRAMES = 50  # out of a corner, after having been knocked down in it twice


def middle(enemy, hero: Hero) -> float:
    """Where to aim: some machines are far wider on one side of their place than on the other."""
    left, _, width, _ = min(boxes_of(enemy), key=lambda box: abs(box[0] + box[2] / 2 - hero.x))
    return left + width / 2


class Fighter:
    """Decides when to punch and when to use a charge shot."""

    def __init__(self) -> None:
        self.time = 0
        self.charge = 0
        self.pause = 60

    def buttons(self, hero: Hero, enemies: list) -> frozenset[str] | None:
        """What to press, or None if there is nothing to fight."""
        self.time += 1
        self.pause = max(0, self.pause - 1)
        if not hero.grounded or hero._hurt:
            self.charge = 0
            return None
        if self.charge:
            self.charge -= 1
            return frozenset({"Y"}) if self.charge else NOTHING
        targets = [e for e in enemies if e.solid and in_reach(hero, e)]
        if not targets:
            return None
        nearest = min(targets, key=lambda e: abs(e.x - hero.x))
        gap = middle(nearest, hero) - hero.x
        away = abs(aside(hero, nearest))
        if away < 170 and gap * hero.facing < 0:
            return NOTHING if hero._attack else frozenset({"right" if gap > 0 else "left"})
        if away < CLOSE:
            return frozenset({"Y"}) if self.time % 6 < 3 else NOTHING
        if away < 170 and not self.pause and not hero._attack:
            self.charge, self.pause = CHARGE_FRAMES, CHARGE_PAUSE
            return NOTHING
        return None


class Leader:
    """Goes to the exit, dealing with enemies on the way."""

    def __init__(self, world: World, live: World, movers, boss: bool, leftward: bool = False, leave_at=None) -> None:
        self.live = live
        self.planner = None if boss else Planner(world, live, movers, leftward, leave_at)
        self.fighter = Fighter()
        self.boarding = None  # the rocket it is jumping onto
        self._walking = False
        self._knocks, self._down, self._wait = 0, False, 0
        self._flee, self._way = 0, 1
        self._fell_at, self._falls = 0.0, 0  # how often it was knocked down about here
        self._stayed_at, self._stayed = 0.0, 0

    @staticmethod
    def _struck(places, missiles) -> int | None:
        """In how many frames something in the air would hit a hero who is at these places, one per frame."""
        for time, (x, y) in enumerate(places, 1):
            for m in missiles:
                height = m.y + m.speed_y * time + m.gravity * time * (time + 1) / 2
                if abs(m.x + m.speed_x * time - x) < SHY + m.wide and -4 < y - height < 40:
                    return time
        return None

    def _dodge(self, hero: Hero, missiles) -> frozenset[str] | None:
        """What to do instead of walking on, if that would lead into something flying."""
        if self._stayed > PATIENCE:  # it never gets better: go anyway
            return None
        path = [place for _, place in self.planner.steps[:LOOK_AHEAD]]
        if not hero.grounded or not missiles or not path or self._struck(path, missiles) is None:
            return None
        soon = self._struck([(hero.x, hero.y)] * LOOK_AHEAD, missiles)
        if soon is None or soon > 16:
            self._wait = self._knocks * 17 % 60
            return NOTHING
        return frozenset({"B"}) if soon > 7 and "B" not in hero._previous else None

    def buttons(self, hero: Hero, enemies: list, missiles=()) -> frozenset[str]:
        self._walking = False
        if hero._hurt:
            self._down = True
        elif self._down:  # sets off again after a different time each time, so as not to run into the same shot
            self._down, self._knocks = False, self._knocks + 1
            near = abs(hero.x - self._fell_at) < 150
            self._falls = self._falls + 1 if near else 1
            self._fell_at = self._fell_at if near else hero.x
            self._wait = self._knocks * 17 % 60
            corner = next((way for way in (-1, 1) if self.live.wall(hero.x + way * 24, hero.y) is not None), 0)
            if corner and self._knocks % 2 == 0:
                self._flee, self._way = FLEE_FRAMES, -corner
        self._wait = max(0, self._wait - 1)
        self._stayed += 1
        if abs(hero.x - self._stayed_at) > 48 or self._stayed > PATIENCE + 60:
            self._stayed_at, self._stayed = hero.x, 0
        # On a log there is no time for fighting.
        busy = self.planner and self.planner.steps and self.live.movers
        if self.planner and not busy and hero.grounded and not hero._hurt and not self.live.movers and missiles:
            soon = self._struck([(hero.x, hero.y)] * 30, missiles)
            if soon and soon > 7 and self._stayed <= PATIENCE:
                self.fighter.pause = max(self.fighter.pause, 20)  # no time to charge a shot
                if self.fighter.charge or hero._charging:
                    self.fighter.charge = 0
                    return NOTHING
                if soon < 15 and "B" not in hero._previous:
                    return frozenset({"B"})
        fight = None if busy or self.planner and self.live.riding(hero.x, hero.y) else self.fighter.buttons(hero, enemies)
        if fight is not None:
            return fight
        if self._falls >= ANGRY_AFTER and self._stayed <= PATIENCE and not hero._hurt and self.planner and not busy:  # tries it from the air
            near = [e for e in enemies if e.solid and abs(aside(hero, e)) < 90 and abs(e.y - hero.y) < 70]
            if near:
                target = min(near, key=lambda e: abs(e.x - hero.x))
                way = "right" if target.x > hero.x else "left"
                if hero.grounded:
                    return frozenset({way, "B"} if "B" not in hero._previous and abs(aside(hero, target)) < 60 else {way})
                strike = abs(aside(hero, target)) < 18 and hero.speed_y > -2 and "Y" not in hero._previous
                return frozenset({way, "Y"} if strike else {way, "B"})
        if self.planner is None:
            if self._flee:
                self._flee -= 1
                return frozenset({"right" if self._way > 0 else "left"})
            return self._to_boss(hero, [e for e in enemies if e.solid])
        if self._wait and self._stayed <= PATIENCE and hero.grounded and not self.live.movers:
            return NOTHING
        held = self.planner.buttons(hero)
        dodge = None if busy or self.live.movers else self._dodge(hero, missiles)
        if dodge is not None:
            return dodge
        self._walking = held is not None
        if held is None and not hero.grounded:  # knocked off course
            way = -1 if self.planner.leftward else 1
            if self.live.floor(hero.x + way * 16, hero.y, hero.y + 64) is None:
                return NOTHING
            return frozenset({"left" if way < 0 else "right"})
        return held or NOTHING

    def _to_boss(self, hero: Hero, targets: list) -> frozenset[str]:
        """Run up to a boss, and jump at one that is out of reach from the floor."""
        if not targets:
            return NOTHING
        target = min(targets, key=lambda e: (not e.is_boss, abs(e.x - hero.x)))
        left, top, width, height = min(boxes_of(target), key=lambda box: abs(box[0] + box[2] / 2 - hero.x))
        gap, half, bottom = left + width / 2 - hero.x, width / 2, top + height
        way = "right" if gap > 0 else "left"
        fresh = "B" not in hero._previous
        if not hero.grounded:
            if hero._hurt:
                return NOTHING
            near = abs(gap) < half + 24 and in_reach(hero, target)
            held = {way} if abs(gap) > half + 12 else set()
            if self.boarding in self.live.movers and not near and hero.y - self.boarding.top < 68:
                off = self.boarding.x + self.boarding.width / 2 + self.boarding.dx * 4 - hero.x
                held = {"right" if off > 0 else "left"} if abs(off) > 6 else set()
            return frozenset(held | ({"Y"} if near and "Y" not in hero._previous else set()))
        high = bottom < hero.y - 10
        if not high:
            if self.live.riding(hero.x, hero.y):  # at last: a charge shot, before it is carried away
                self.fighter.pause = 0
                return NOTHING if gap * hero.facing > 0 else frozenset({way})
            keep = 90 if self.fighter.time % 600 < 360 else 24  # now and then right up to it
            if abs(gap) > keep + half:
                return frozenset({way, "B"} if hero.hit_wall and fresh else {way})
            self.fighter.pause = min(self.fighter.pause, 30)
            return NOTHING
        for mover in self.live.movers:  # a way up?
            if mover.dx < -0.9 and gap > 0:  # a rocket: be above it by the time it comes by
                if 16 < hero.y - mover.top < 68 and fresh:
                    middle = mover.x + mover.width / 2 + mover.dx * flight(hero.y - mover.top)
                    if abs(middle - hero.x) < 14:
                        self.boarding = mover
                        return frozenset({"B"})
                continue
            middle = mover.x + mover.width / 2 + mover.dx * 20
            if 16 < hero.y - mover.top < 68 and abs(middle - hero.x) < 50 and fresh:
                return frozenset({"B", "right" if middle > hero.x else "left"})
        if hero.y - bottom >= 80 and not self.live.riding(hero.x, hero.y):  # waits for something to climb
            aim = hero.x + gap - (44 if gap > 0 else -44)
            return NOTHING if abs(aim - hero.x) < 12 else frozenset({"right" if aim > hero.x else "left"})
        if abs(gap) > half + 40:
            return frozenset({way, "B"} if hero.hit_wall and fresh else {way})
        return frozenset({"B", way}) if fresh and hero.y - bottom < 80 else NOTHING

    def moved(self, hero: Hero) -> None:
        if self._walking:
            self.planner.moved(hero)
        elif self.planner:
            self.planner.steps = []  # something else moved the hero


def flight(height: float) -> int:
    """Frames from jumping until the feet are this high again on the way down."""
    speed, frames = GRAVITY - JUMP_SPEED, JUMP_RISE_FRAMES + 1
    y = -speed * frames
    while speed < 0 or y > height:
        speed += GRAVITY
        y, frames = y - speed, frames + 1
    return frames


class Follower:
    """Keeps near the other hero."""

    def __init__(self) -> None:
        self.fighter = Fighter()

    def buttons(self, hero: Hero, leader: Hero, enemies: list, world: World) -> frozenset[str]:
        fight = self.fighter.buttons(hero, enemies)
        if fight is not None:
            return fight
        held = set()
        gap = leader.x - hero.x
        if abs(gap) > (24 if hero._run else 44):
            held.add("right" if gap > 0 else "left")
        above = leader.grounded and leader.y < hero.y - 8
        if hero.grounded and "B" not in hero._previous and (hero.hit_wall or above):
            held.add("B")
        way = ("right" in held) - ("left" in held)
        if way and hero.grounded and "B" not in hero._previous and (
            world.floor(hero.x + way * 12, hero.y, hero.y + 40) is None  # jumps over gaps
            or any(0 < (x - hero.x) * way < 44 and y == hero.y for x, y in world.plates)
        ):
            held.add("B")
        if hero.grounded and leader.grounded and leader.y > hero.y + 8 and abs(gap) <= 44:
            held = {"down", "B"} if hero._crouching else {"down"}  # drop through the platform
        return frozenset(held)
