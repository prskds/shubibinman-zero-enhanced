"""Finds the way through an area by trying moves with the real hero physics.

Where logs or lifts have to be crossed, their movement is tried out together with the hero's.
"""
from __future__ import annotations

import copy
import heapq

from .hero import Hero, World

EXIT = 0x20  # collision value of the strip that ends an area
LONGEST_MOVE = 240  # frames
NEW_PLACES_PER_FRAME = 5  # how much to search in one frame, so that the game never stutters
RUN_UP = 90  # how far before the first log or lift to stop and plan the crossing
PIT_FLOOR = 440  # below this is the bottom of the castle, where the crossing has not succeeded
WAITS = (40, 90, 180)  # frames ahead that a crossing is planned for, so that there is time to find it
PLATE_REACH = 32
PLATE_TOLL = 200  # a plate is worth a detour of this many frames, but no more
RIGHT, LEFT = frozenset({"right"}), frozenset({"left"})
NOTHING: frozenset[str] = frozenset()


BRAKE = 6  # frames of steering back that stop a hero in the air


def _moves():
    """Each move is a list of button sets, held one frame each; the last stays until landing."""
    for way, back in ((RIGHT, LEFT), (LEFT, RIGHT)):
        yield [way] * 8
        yield [way | {"B"}, way]
        for wait in (12, 24):  # straight up, then sideways: for getting round a ledge
            yield [frozenset({"B"})] + [NOTHING] * wait + [way]
        for push in (10, 22):  # a short hop
            yield [way | {"B"}] + [way] * push + [back] * BRAKE + [NOTHING]
    yield [frozenset({"down"}), frozenset({"down", "B"}), NOTHING]


MOVES = tuple(_moves())
STAY = [NOTHING] * 12


def at_exit(hero: Hero, world: World) -> bool:
    return world.kind(hero.x, hero.y - 8) == EXIT


class Planner:
    """`world` has no movers; `live` is the one the game is played in. `groups` are the movers of each crossing."""

    def __init__(self, world: World, live: World | None = None, groups=(), leftward: bool = False, leave_at=None) -> None:
        self.leftward = leftward  # the exit is on the left
        self.leave_at = leave_at  # or there is no exit in the map, and the area ends here
        self.world = world
        self.live = live or world
        self.crossings = []  # left end, right end, how high they have to get
        first = 0
        for group in groups:
            count = sum(isinstance(mover, tuple) for mover in group)
            movers = self.live.movers[first : first + count]
            first += count
            if "shortcut" in group:  # not the only way
                continue
            goal = next((height for height in group if isinstance(height, int)), PIT_FLOOR)
            self.crossings.append((min(m.span[0] for m in movers), max(m.span[1] for m in movers), goal))
        self.shaft = None  # like a crossing: where a lift is the only way out
        self.wait = 0  # frames until a planned crossing starts
        self._tries = 0
        self.steps: list[tuple[frozenset[str], tuple[float, float]]] = []  # buttons, position after
        self._search_so_far = None
        self._known: dict = {}  # what each move leads to

    def buttons(self, hero: Hero) -> frozenset[str] | None:
        """The next buttons, or None while still searching or when the hero is not free to move."""
        if not self.steps:
            if not hero.grounded or hero._hurt or hero._attack or hero._charging or hero._land:
                self._search_so_far = None
                self._tries = 0 if hero._hurt else self._tries  # or it would be struck at the same moment every time
                return None
            if self.shaft:
                if hero.y > self.shaft[1]:
                    return self._cross(hero, *self.shaft)
                self.shaft = self._search_so_far = None
            crossing = next((c for c in self.crossings if c[1] - 8 >= hero.x or c[1] > hero.x - 60 and hero.y > c[2]), None)
            if crossing and (hero.x >= crossing[0] - RUN_UP or self.live.riding(hero.x, hero.y)):
                return self._cross(hero, *crossing[1:])
            goal = self._out
            if crossing:
                goal = lambda who, world: who.grounded and who.x >= crossing[0] - RUN_UP
            if self._search_so_far is None:
                self._search_so_far = self._search(hero, goal)
            for _ in range(NEW_PLACES_PER_FRAME):
                found = next(self._search_so_far)
                if found is not None:
                    self.steps, self._search_so_far = found, None
                    if not found and self.world.posts:  # no way: one of the pillars has to be broken
                        self.world.opened |= self.world.posts
                        self.world.posts = set()
                        self._known = {}
                    elif not found:
                        lift = next((m for m in self.live.movers if m.span[0] - 60 < hero.x < m.span[1] + 60), None)
                        self.shaft = lift and (lift.span[1], hero.y - 48)
                    break
        if not self.steps:
            return None
        return self.steps[0][0]

    def _cross(self, hero: Hero, end: float, high: int) -> frozenset[str]:
        """Stand still while looking for a way that starts a little later."""
        if self._search_so_far is not None and self.wait <= 0:
            self._search_so_far = None
            if self._found:
                self.steps, self._tries = self._found, 0
                return self.steps[0][0]
            self._tries += 1
        if self._search_so_far is None:
            self.wait = WAITS[min(self._tries, len(WAITS) - 1)]
            world, later = self._fork(self.live), copy.copy(hero)
            for _ in range(self.wait):
                world.step([later])
                later.update(NOTHING, world)
            self._search_so_far = self._search_crossing(later, world, end, high)
            self._found = None
        self.wait -= 1
        if self._found is None:
            for _ in range(NEW_PLACES_PER_FRAME):
                self._found = next(self._search_so_far)
                if self._found is not None:
                    break
        return NOTHING

    @staticmethod
    def _fork(world: World) -> World:
        new = copy.copy(world)
        new.movers = [copy.copy(mover) for mover in world.movers]
        return new

    def _search_crossing(self, first: Hero, world: World, end: float, high: int):
        """Like _search, but the logs and lifts move on with every step."""
        def state(who: Hero, clock: int):
            return int(who.x) // 8, int(who.y) // 8, who.facing, clock // 8

        count, start = 0, state(first, 0)
        queue = [(0.0, count, 0, first, world, start)]
        came: dict = {start: None}
        while queue:
            _, _, clock, who, there, here = heapq.heappop(queue)
            if who.grounded and who.x > end - 8 and who.y <= high and not there.riding(who.x, who.y):
                path = []
                while came[here]:
                    here, steps = came[here]
                    path[:0] = steps
                yield path
                return
            for move in MOVES + (STAY,):
                new_world = self._fork(there)
                lead = self._try(who, move, new_world)
                if not lead:
                    continue
                steps, after = lead
                total = clock + len(steps)
                new = state(after, total)
                if new in came or total > 1500:
                    continue
                came[new] = here, steps
                count += 1
                guess = max(0, end + 32 - after.x) / 2 * 1.6 + (60 if after.y >= PIT_FLOOR else 0)
                heapq.heappush(queue, (total + guess, count, total, after, new_world, new))
            yield None
        while True:
            yield []

    def moved(self, hero: Hero) -> None:
        """Call after the hero's update; forgets the plan if something got in the way."""
        if self.steps:
            _, expected = self.steps.pop(0)
            if hero.x != expected[0] or abs(hero.y - expected[1]) > 2:
                self.steps = []

    def _out(self, who: Hero, world: World) -> bool:
        return at_exit(who, world) if self.leave_at is None else who.grounded and who.x >= self.leave_at

    def _on_plate(self, hero_x: float, hero_y: float) -> bool:
        return any(abs(hero_x - x) < PLATE_REACH and y - 10 < hero_y <= y for x, y in self.world.plates)

    @staticmethod
    def _state(hero: Hero):
        return int(hero.x) // 6, hero.y, hero.facing, hero.speed_x != 0

    def _search(self, hero: Hero, goal=at_exit):
        """Yields None until the search is over, then the steps ([] if there is no way)."""
        first = copy.copy(hero)
        start = self._state(first)
        count = 0
        queue = [(0.0, count, 0, first, start)]
        came: dict = {start: None}
        while queue:
            _, _, cost, who, state = heapq.heappop(queue)
            if goal(who, self.world):
                path = []
                while came[state]:
                    state, steps = came[state]
                    path[:0] = steps
                yield path
                return
            seen = len(self._known)
            for steps, after, new, toll in self._leads(who):
                if new in came:
                    continue
                came[new] = state, steps
                count += 1
                total = cost + len(steps) + toll
                # Running covers 2 pixels a frame; being nearer to the exit matters most.
                far = after.x if self.leftward else self.world.width - after.x
                guess = far / 2 * 1.5
                heapq.heappush(queue, (total + guess, count, total, after, new))
            if len(self._known) > seen:
                yield None
        while True:
            yield []

    def _leads(self, who: Hero):
        # Everything that decides where a move ends, so replayed moves match exactly.
        key = who.x, who.y, who.facing, who.speed_x, who._run > 0, "B" in who._previous, who._land
        if key not in self._known:
            self._known[key] = [
                (steps, after, self._state(after), PLATE_TOLL if any(self._on_plate(*at) for _, at in steps) else 0)
                for steps, after in filter(None, (self._try(who, move) for move in MOVES))
            ]
        return self._known[key]

    def _try(self, who: Hero, move, world: World | None = None):
        world = world or self.world
        hero = copy.copy(who)
        steps = []
        burning = world.burns(hero.x, hero.y)  # somebody already in the spikes has to get out through them
        for i in range(LONGEST_MOVE):
            held = move[min(i, len(move) - 1)]
            if world.movers:
                world.step([hero])
            hero.update(held, world)
            steps.append((held, (hero.x, hero.y)))
            burns = world.burns(hero.x, hero.y)
            burning = burning and burns
            if world.deep(hero.x, hero.y) or burns and not burning:
                return None
            if at_exit(hero, world) or (i >= len(move) - 1 and hero.grounded and not hero._drop):
                break
        else:
            return None
        return (steps, hero) if (hero.x, hero.y) != (who.x, who.y) else None
