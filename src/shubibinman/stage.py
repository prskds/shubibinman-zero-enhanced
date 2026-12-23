"""The story scenes, acted out. Who walks where, who jumps, turns or gets angry, and when, is all in the scripts in the
ROM; this follows them frame by frame. What each order means is described in docs/findings.md, "Scenes".
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field, replace

import pygame

from .blocks import read_block
from .sprites import FLIP_X, FLIP_Y, BOSS_PALETTE, DOCTOR, GALKO, HERO_PALETTE, HEROES, NINJA, ROBOT, ROBOT_PALETTE, VILLAIN, SpriteSet, read_layout
from .stages import LayerRenderer
from .talks import BANK, BOTH_HEROES, WHO_IS_THERE, Say, Script
from .tiles import decode_palette, decode_tile

GRAVITY, FASTEST = 0x5000 / 0x10000, 10  # ROM 0x210B6
SEEN = 256  # how wide the original's view is; its scripts go by that
FASTER = 8  # how much a player in a hurry speeds a scene up
MOST_ORDERS = 3000  # in one frame; more would mean that the script goes round in circles
FADE = 24
CARD_PACE = 3  # frames for each letter of the staff roll
FIRST, STREET = 0x9785, 122  # the scene before level 1, and its map
PIVOT = 0xF2D0  # somebody nobody sees, for the view to follow
FIRELIGHT = (1.3, 0.68, 0.62)  # what the fires do to red, green and blue, by eye
HIGHER = 12  # our view stands up to this much higher than the original's; who leaps out of the picture is out by then

RAITA, AZUKI, FRIEND, VILLAIN_AT, KAGE, GALKO_AT, ROBOT_1, ROBOT_2 = range(0x7E1E3E, 0x7E1E4E, 2)
CAST: dict[int, tuple[SpriteSet, int, int]] = {  # who, colours, the bank their animations are in
    RAITA: (HEROES[0], HERO_PALETTE, 0x10000), AZUKI: (HEROES[1], HERO_PALETTE, 0x10000),
    FRIEND: (DOCTOR, 0x2A257, 0x20000), VILLAIN_AT: (VILLAIN, 0x2A44D, 0x10000), KAGE: (NINJA, 0x0C58CB, 0x10000),
    GALKO_AT: (GALKO, BOSS_PALETTE, 0x20000), ROBOT_1: (ROBOT, ROBOT_PALETTE, 0x10000), ROBOT_2: (ROBOT, ROBOT_PALETTE, 0x10000),
}
NUMBERS = 0x1362, 0x1412, 0x14C2, 0x1572  # where a script keeps its four numbers
LEVEL, DOWN = 0x7E0000, 0x7E0002  # two numbers handed to the next order
LIGHT = 0x7E01E2  # 0 dark, 15 bright
# orders that prepare the console for somebody, or give the heroes back to the players and let a boss begin to fight
NOTHING_TO_DO = {
    0xC178DC, 0xC17A5C, 0xC01E45, 0xC01E58, 0xC178A9, 0xC178C7, 0xC140BB, 0xC1490E, 0xC14924, 0xC23E4C, 0xC2321E,
}
WHO_LANDED = 0x8127  # an order that waits for both heroes to stand, then says who is there


@dataclass
class Actor:
    slot: int
    x: float = 0.0
    y: float = 0.0
    facing: int = -1
    speed_x: float = 0.0
    speed_y: float = 0.0
    hidden: bool = True
    grounded: bool = False
    falls: bool = True
    carried: bool = False  # has it moved yet?
    frame: int = 0
    picture: int | None = None  # of a prop: where its layout is
    pictures: int = 0  # of a prop: what its layouts are counted from
    animation: int = 0
    step: int = 0
    left: int = 0  # frames until the next picture; -1: it stays

    @property
    def bank(self) -> int:
        return CAST[self.slot][2] if self.slot in CAST else self.pictures & 0xF0000

    def animate(self, animation: int) -> None:
        self.animation, self.step, self.left = animation, 0, 0


@dataclass
class Thread:
    at: int
    numbers: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    back: list[int] = field(default_factory=list)
    wait: int = 0
    done: bool = False


def firelit(layer):
    palettes = [[tuple(min(255, int(c * f)) for c, f in zip(color, FIRELIGHT)) for color in palette] for palette in layer.palettes]
    return LayerRenderer(replace(layer, palettes=palettes))


def signed(value: int) -> int:
    return value - 0x10000 if value & 0x8000 else value


class Stage:
    """One scene. `left` and `top` are where the view stands, `places` where those who are there already stand."""

    SHORTEST = 40  # frames a text stays at least when all of it is there

    def __init__(self, data: bytes, start: int, heroes: int, world, width: int, left: float, top: float, places=None, place=None) -> None:
        self.data, self.world, self.width = data, world, width
        self.place = place  # the map it happens on, if not the present one
        self.start = start
        self.left, self.top = float(left), float(top)
        self.lowest, self.highest = 0.0, float(world.width - width)  # how far the view goes
        self.heroes = heroes
        self.words: dict[int, int] = {WHO_IS_THERE: heroes, LIGHT: 15, 0x7E1D8C: heroes & 1, 0x7E1D8E: heroes >> 1 & 1}
        self.actors: dict[int, Actor] = {}
        for slot, (x, y, facing) in (places or {}).items():
            self.actors[slot] = Actor(slot, x, y, facing, hidden=False, grounded=True)
            self.words[slot] = slot & 0xFFFF
        self.current: Actor | None = None
        self.followed: Actor | None = None
        self.goal: tuple[float, float] | None = None  # where the view goes, and how fast
        self.threads = [Thread(start)]
        self.saying: Say | None = None
        self.typed = 0  # frames the present text has been there
        self.open = False
        self.pace, self.portrait = 4, None
        self.tune: int | None = None
        self.sounds: list = []
        self.over = False
        self.ending = 0  # frames of fading out
        self.shaking = 0
        self.speed = 1
        self.frames = 0
        self.cards: list[tuple[int, int]] = []  # of the staff roll: since when, and where it is described
        self.signal = 0  # the frame when the present one is over
        self.unknown: set[int] = set()  # orders nobody has explained yet

    # what a talk shows
    @property
    def done(self) -> bool:
        return self.over

    @property
    def say(self) -> Say:
        return self.saying

    @property
    def showing(self) -> bool:
        return self.open and self.saying is not None and not self.over

    @property
    def song(self) -> int | None:
        return self.tune

    @property
    def shown(self) -> int:
        return self.typed // self.saying.each(self.saying.shown_lines() is not self.saying.lines)

    @property
    def light(self) -> float:
        if not self.frames:
            return 0.0  # nobody is in place yet
        return min(1.0, self.words.get(LIGHT, 15) / 15) * max(0.0, 1 - self.ending / FADE)

    def update(self, pressed) -> None:
        self.sounds = []
        if self.over:
            return
        if "start" in pressed:
            self._finish()
            return
        if {"A", "B", "Y"} & set(pressed):
            if self.showing and self.typed < self.saying.frames():
                self.typed = self.saying.frames()
            else:
                self.speed = FASTER
        for _ in range(self.speed):
            self._frame()
            if self.over:
                return

    def _finish(self) -> None:
        """Leave the rest out: everybody goes at once to where the scene would have left them."""
        self.sounds, song = [], self.tune
        for _ in range(20000):
            self._frame(hasty=True)
            if self.over:
                break
        self.over, self.sounds = True, []
        self.tune = self.tune or song

    def _frame(self, hasty: bool = False) -> None:
        self.typed += 1
        self.frames += 1
        self.shaking = max(0, self.shaking - 1)
        if self.ending:
            self.ending += 1
            if self.ending > FADE:
                self.over = True
            return
        for thread in list(self.threads):
            self._follow(thread, hasty)
        self.threads = [thread for thread in self.threads if not thread.done]
        for actor in self.actors.values():
            actor.carried = actor.carried or bool(actor.speed_x)
            self._move(actor)
            self._show(actor)
        self._look()

    def _resting(self) -> bool:
        """Has the present text been there long enough to be read?"""
        if self.saying is None or not self.open:
            return True
        return self.typed >= self.saying.frames() + self.SHORTEST

    # orders
    def _word(self, at: int) -> int:
        return struct.unpack_from("<H", self.data, BANK + at)[0]

    def _far(self, at: int) -> int:
        return int.from_bytes(self.data[BANK + at : BANK + at + 3], "little")

    def _follow(self, thread: Thread, hasty: bool) -> None:
        if thread.wait and not hasty:
            thread.wait -= 1
            return
        thread.wait = 0
        for _ in range(MOST_ORDERS):
            if self._order(thread, hasty):
                return
        thread.done = True
        self.unknown.add(thread.at)

    def _order(self, thread: Thread, hasty: bool) -> bool:
        """Carry out one order. True: that is all for this frame."""
        at, word = thread.at, self._word
        if at == WHO_LANDED:
            if not all(self.actors[slot].grounded for slot in (RAITA, AZUKI) if slot in self.actors):
                return True
            thread.at = thread.back.pop()
            return False
        order = word(at)
        if order == 0x073A or order not in Script.LENGTHS:
            thread.done = True
            if order != 0x073A:
                self.unknown.add(at)
            if thread is self.threads[0]:
                self.over = True
            return True
        after, numbers = at + Script.LENGTHS[order], thread.numbers
        if order == 0x0D20:
            after = word(at + 2)
        elif order == 0x0D32:
            thread.back.append(after)
            after = word(at + 2)
        elif order == 0x0D62:
            if not thread.back:
                thread.done = True
                return True
            after = thread.back.pop()
        elif order == 0x06F0:
            self.cards.append((self.frames, self._far(at + 2) & 0xFFFF))
            self.signal = self.frames + self._card_time(self.cards[-1][1])
        elif order == 0x077D:
            thread.at, thread.wait = after, word(at + 2)
            return True
        elif order == 0x0DBB:
            if self._call(self._far(at + 2), at + 6, numbers):
                return True
            if self.ending:
                thread.at = after
                return True
        elif order == 0x0E6A:
            after = word(at + (12 if self._ask(self._far(at + 2), at + 6, numbers) else 14))
        elif order in (0x100E, 0x1033):
            where, value = self._far(at + 4), word(at + 2)
            self.words[where] = value if order == 0x100E else self.words.get(where, 0) + value & 0xFFFF
        elif order == 0x1082:
            after = word(at + (4 if self.words.get(self._far(at + 8), 0) == word(at + 2) else 6))
        elif order == 0x10AA:
            after = self._choice(word(at + 2), self.words.get(self._far(at + 4), 0)) or after
        elif order in (0x10D7, 0x10F3, 0x110F, 0x112B):
            numbers[(order - 0x10D7) // 0x1C] = word(at + 2)
        elif order in (0x1147, 0x1163, 0x117F, 0x119B):
            which = (order - 0x1147) // 0x1C
            numbers[which] = numbers[which] + word(at + 2) & 0xFFFF
        elif order in (0x1243, 0x1262, 0x1281, 0x12A0):
            after = word(at + (4 if numbers[(order - 0x1243) // 0x1F] == word(at + 2) else 6))
        elif order == 0x12BF:  # goes on when the card is over
            after = word(at + (4 if self.frames < self.signal else 6))
        elif order == 0x07E1:
            if not self._resting() and not hasty:
                return True
            self.portrait = word(at + 2)
        elif order == 0x0772:
            self.portrait = None
        elif order == 0x0AC1:
            self.pace = word(at + 2)
        elif order == 0x086E:
            self.saying = None
        elif order == 0x082A:
            self.open = True
        elif order == 0x084C:
            if not self._resting() and not hasty:
                return True
            self.open = False
        elif order == 0x0ADD:
            if not self._resting() and not hasty:
                return True
            text = word(at + 2)
            lines = self._lines(text)
            thread.at = after
            if not any(lines):
                return False
            self.saying = Say(self.portrait, lines, 0, self.pace, text, self.tune)
            self.typed, self.open, self.speed = 0, True, 1
            thread.wait = self.saying.frames()
            return True
        thread.at = after
        return False

    def _card_time(self, at: int) -> int:
        """How long a card of the staff roll lasts: its text, with orders in between that begin with a backslash."""
        at, frames, pace = BANK + at, 0, CARD_PACE
        for _ in range(2000):
            if self.data[at] != 0x5C:
                frames, at = frames + pace, at + 1
                continue
            order, value = chr(self.data[at + 1]), struct.unpack_from("<H", self.data, at + 2)[0]
            if order in "r0":
                break
            frames += value if order == "w" else 0
            pace = value if order == "s" else pace
            at += {"e": 5, "l": 6}.get(order, 4)
        return frames

    def _lines(self, text: int):
        return Script._text(self, text)

    def _choice(self, table: int, value: int) -> int | None:
        return Script._choose(self, table, value)

    def _put(self, numbers: list[int], where: int, value: int) -> None:
        if where in NUMBERS:
            numbers[NUMBERS.index(where)] = int(value) & 0xFFFF

    def _get(self, numbers: list[int], where: int) -> int:
        return numbers[NUMBERS.index(where)] if where in NUMBERS else 0

    def _seen_from(self) -> float:
        """The left edge of what the original would show."""
        return self.left + (self.width - SEEN) / 2

    def _ask(self, what: int, at: int, numbers: list[int]) -> bool:
        one, two = self._get(numbers, self._word(at)), self._get(numbers, self._word(at + 2))
        asks = {0xCB1402: one == two, 0xCB140E: one != two, 0xCB141A: one < two, 0xCB1426: one > two, 0xCB1434: one <= two, 0xCB1442: one >= two}
        if what not in asks:
            if what != 0xCC5ADC:  # has somebody pressed a button to leave the scene out?
                self.unknown.add(what)
            return False
        return asks[what]

    def _call(self, what: int, at: int, numbers: list[int]) -> bool:
        """True: ask again on the next frame."""
        first, second, far = self._word(at), self._word(at + 2), self._far(at + 2)
        actor = self.current or Actor(0)
        pair = self.words.get(LEVEL, 0) + 0, self.words.get(DOWN, 0)
        speed = signed(pair[0]) + pair[1] / 0x10000
        put, get = self._put, self._get
        if what == 0xC17948:  # whom the next orders are for
            self.current = self.actors.get(far) if self.words.get(far) else None
        elif what in (0xC17BA7, 0xC17BC9, 0xC17B73, 0xC17B8D, 0xC17BEB, 0xC17C02):  # somebody comes, or is there already
            slot = {0xC17BA7: GALKO_AT, 0xC17BC9: KAGE, 0xC17B73: ROBOT_1, 0xC17B8D: ROBOT_2, 0xC17BEB: FRIEND, 0xC17C02: VILLAIN_AT}[what]
            if slot not in self.actors:
                self.actors[slot] = Actor(slot)
                self.words[slot] = slot & 0xFFFF
            self.words[LEVEL] = 1
        elif what == 0xC178CD:  # a thing
            self.actors[far] = Actor(far, falls=False, hidden=False)
            self.words[far] = far & 0xFFFF
        elif what == 0xC178EF:
            actor.pictures = (far & 0x3FFFFF)
        elif what == 0xC178AE:
            self.words[far] = 0
            gone = self.actors.pop(far, None)
            if gone is self.followed:
                self.followed = None
        elif what == 0xC178B7:
            actor.x, actor.y = float(signed(numbers[0])), float(signed(numbers[1]))
            actor.grounded = False
        elif what == 0xC1794E:
            put(numbers, first, self.words.get(far, 0))
        elif what == 0xC17953:
            numbers[0], numbers[1] = int(actor.x) & 0xFFFF, int(actor.y) & 0xFFFF
        elif what == 0xC17963:
            put(numbers, first, actor.x)
        elif what == 0xC1796C:
            put(numbers, first, actor.y)
        elif what == 0xC17975:
            put(numbers, first, actor.x - self._seen_from())
        elif what == 0xC17982:
            put(numbers, first, max(0, actor.y - self.top - HIGHER))
        elif what == 0xC1798F:
            put(numbers, first, 0x8000 if actor.grounded else 0)
        elif what == 0xC179B3:
            actor.speed_x = 0.0
        elif what == 0xC179BD:
            actor.speed_x = speed * actor.facing
        elif what == 0xC179E3:
            actor.speed_y, actor.grounded = speed, False
        elif what in (0xC179F1, 0xC179F8):
            actor.facing = 1 if what == 0xC179F1 else -1
        elif what == 0xC17A02:
            actor.facing = -actor.facing
        elif what == 0xC17A0F:
            actor.speed_x = speed
        elif what == 0xC17A1D:
            actor.speed_y = speed
        elif what in (0xC17A2B, 0xC17A34):
            actor.animate(first)
        elif what in (0xC17A4B, 0xC17A55):
            actor.hidden = what == 0xC17A4B
        elif what == 0xC17A74:
            put(numbers, first, self._seen_from())
        elif what == 0xC17A7B:
            put(numbers, first, self.top)
        elif what == 0xC17A87:
            self.followed = self.goal = None
        elif what == 0xC17A8E:
            self.followed, self.goal = self.current, None
        elif what == 0xC17A97:
            self.followed, self.goal = None, (signed(numbers[0]), signed(numbers[1]))
        elif what == 0xC17AB5:
            put(numbers, first, 1)
            self.shaking = max(self.shaking, pair[1] or 40)
        elif what == 0xC17B0C:
            self.sounds.append(numbers[0])
        elif what == 0xC17B16:
            self.tune = numbers[0] - 1
        elif what == 0xC053CB:
            self.ending = 1
        elif what == 0xCC5B18:
            put(numbers, first, self.words.get(far, 0))
        elif what == 0xCC5B1D:
            self.words[far] = get(numbers, first)
        elif what == 0xCC5B2F:
            put(numbers, first, get(numbers, second))
        elif what == 0xCC5B34:
            put(numbers, first, get(numbers, second) + get(numbers, first))
        elif what == 0xCC5B3C:
            put(numbers, first, get(numbers, second) - get(numbers, first))
        elif what == 0xCC5B44:
            put(numbers, first, get(numbers, second) & get(numbers, first))
        elif what == 0xCC5B4C:
            put(numbers, first, get(numbers, second) | get(numbers, first))
        elif what == 0xCC5B63:
            put(numbers, first, signed(get(numbers, first)) >> 1)
        elif what not in NOTHING_TO_DO:
            self.unknown.add(what)
        return False

    # what happens by itself
    def _move(self, actor: Actor) -> None:
        if not actor.falls:
            actor.x += actor.speed_x
            actor.y += actor.speed_y
            return
        if actor.hidden and actor.slot not in (RAITA, AZUKI):
            return
        actor.speed_y = max(-FASTEST, min(FASTEST, actor.speed_y + GRAVITY))
        actor.x += actor.speed_x
        new = actor.y + actor.speed_y
        floor = self.world.floor(actor.x, actor.y, new) if actor.speed_y > 0 else None
        if floor is None:
            actor.y, actor.grounded = new, False
        else:
            actor.y, actor.speed_y, actor.grounded = float(floor), 0.0, True

    def _show(self, actor: Actor) -> None:
        """The animations are lists: how long, and which picture. 0 ends one, 255 starts it again, 254 goes on elsewhere."""
        if not actor.animation or actor.left < 0:
            return
        for _ in range(8):
            if actor.left:
                break
            at = actor.bank + actor.animation + actor.step
            time = self.data[at]
            if time == 0:
                actor.left = -1
                return
            if time == 255:
                actor.step = 0
                continue
            which = struct.unpack_from("<H", self.data, at + 1)[0]
            if time == 254:
                actor.animation, actor.step = which, 0
                continue
            actor.left, actor.step = time, actor.step + 3
            if actor.slot in CAST:
                sprites = CAST[actor.slot][0]
                actor.frame = (which - (sprites.table - sprites.layouts)) // 6
            else:
                actor.picture = actor.pictures + which
        actor.left -= 1

    @property
    def view(self) -> int:
        """The left edge of the picture. On a map of its own the wide view keeps to the map, which is wider than the original shows."""
        if self.place is None:
            return int(self.left)
        return int(max(0, min(self.world.width - self.width, self.left)))

    def seen_at(self, actor: Actor) -> float:
        """Where to draw somebody. Whoever waits just outside the original's picture would stand in plain sight in the wide one;
        so the last steps to its edge are drawn out until they reach ours."""
        if self.place is None or self.place == IN_THE_AIR or actor.slot not in CAST and not actor.carried:
            return actor.x
        near = self.left + (self.width - SEEN) / 2  # the original's left edge
        for edge, side, room in ((near, -1, near - self.view), (near + SEEN, 1, self.view + self.width - near - SEEN)):
            inside = (edge - actor.x) * side
            if inside < WINGS:
                return actor.x + side * room * min(1.0, 1 - inside / WINGS)
        return actor.x

    def _look(self) -> None:
        if self.followed:  # an eighth of the way, at most 8: ROM 0x4F7D
            goal = max(self.lowest, min(self.highest, self.followed.x - self.width / 2))
            self.left += max(-8.0, min(8.0, (goal - self.left) / 8)) if abs(goal - self.left) > 1 else 0
        elif self.goal:
            goal = max(self.lowest, min(self.highest, self.goal[0] - self.width / 2))
            self.left += max(-self.goal[1], min(self.goal[1], goal - self.left))


# Where everybody and the view are when a scene begins, from the code that starts each: ROM 0x5C00-0x10B00, 0x21400-0x22D00.
# The pictures of things come from one block of tiles, with two sets of colours.
SHOW, SHIP, TOWER = (36, 0x2C253), (37, 0x2C293), (38, 0x2C2B3)
CITY, NIGHT, HALL, SEA = 127, 147, 140, 108  # maps seen behind the others
BEHIND = {96: 141, 142: SEA, 189: CITY, 122: CITY, 124: NIGHT, 138: HALL, 146: SEA, 103: SEA}
FLOORS = {146: 352}  # the maps without a list of what is solid have one level floor; 384 for the others
SKY = ((0, (0, 0, 8)), (24, (0, 1, 16)), (54, (2, 3, 34)), (72, (47, 6, 46)), (96, (115, 13, 59)), (224, (160, 20, 66)))
START_Y = {0x9785: 160, 0xB91A: 384, 0xBDA6: 336, 0xC05F: 336, 0xCD59: 336}  # where the heroes are dropped in; 256 in the others
THINGS = {
    0x9E76: SHOW, 0xA550: SHOW, 0xB39A: SHOW, 0xC70A: SHOW, 0xC05F: TOWER, 0xAF5B: TOWER, 0xCD59: SHIP, 0xB91A: SHIP, 0xD086: SHIP, 0xD76F: SHIP,
    0xBDA6: SHIP,
}
BOSS_FIRST = {  # who is there from the beginning, and where
    0xA1D5: (KAGE, 352, 224), 0xAA33: (KAGE, 352, 224), 0xB1F8: (KAGE, 352, 224), 0xC486: (KAGE, 320, 256),
    0xC27C: (GALKO_AT, 288, 240), 0xC9F6: (VILLAIN_AT, 584, 320),
}
EFFECT_COLORS = 0x0C588B
IN_THE_AIR = 142  # a map with nothing but sky
WINGS = 80


def between(data: bytes, start: int, place: int, heroes: int, layer, width: int) -> Stage:
    """A scene on a map of its own."""
    from .hero import World

    world = World(layer, () if layer.collision else ((0, layer.width * 16, FLOORS.get(place, 384)),))
    y, x = START_Y.get(start, 256), 48 if START_Y.get(start) == 336 else 32
    places = {slot: (x + 32 * i, y, 1) for i, slot in enumerate((RAITA, AZUKI)) if heroes >> i & 1}
    stage = Stage(data, start, heroes, world, width, -(width - SEEN) / 2, min(224, layer.height * 16 - 256), places, place)
    stage.lowest, stage.highest = stage.left, stage.left + layer.width * 16 - SEEN
    for actor in stage.actors.values():
        actor.grounded = False
    return stage


class StagePainter:
    def __init__(self, data: bytes, painter, renderer) -> None:
        self.data, self.painter, self.renderer = data, painter, renderer
        self._things: dict = {}
        self._tinted: dict = {}

    def _thing(self, actor: Actor, start: int):
        """A thing's picture, and where its middle is in it. The layouts are like those of the characters."""
        key = actor.picture, THINGS.get(start)
        if key in self._things:
            return self._things[key]
        own = actor.pictures == 0x2BD7C
        block, colors = THINGS.get(start, SHOW) if own else (0, EFFECT_COLORS)
        tiles, base = read_block(self.data, block), 0
        pieces = read_layout(self.data, actor.picture)
        right = max(piece.x + piece.cells * 8 for piece in pieces)
        bottom = max(piece.y + piece.cells * 8 for piece in pieces)
        left, top = min(piece.x for piece in pieces), min(piece.y for piece in pieces)
        picture = pygame.Surface((right - left, bottom - top), pygame.SRCALPHA)
        for piece in reversed(pieces):
            number = base + piece.tile + (piece.flags & 1) * 256
            size = piece.cells * 8
            part = pygame.Surface((size, size), pygame.SRCALPHA)
            for cell in range(piece.cells ** 2):
                at = (number + cell // 2 * 16 + cell % 2) * 32
                if at + 32 > len(tiles):
                    continue
                for i, color in enumerate(decode_tile(tiles, at)):
                    if color:
                        palette = decode_palette(self.data, colors + (32 if own and piece.flags & 2 else 0))
                        part.set_at((cell % 2 * 8 + i % 8, cell // 2 * 8 + i // 8), palette[color])
            part = pygame.transform.flip(part, bool(piece.flags & FLIP_X), bool(piece.flags & FLIP_Y))
            picture.blit(part, (piece.x - left, piece.y - top))
        self._things[key] = picture, -left, -top
        return self._things[key]

    def background(self, screen, stage: Stage) -> None:
        left, top = stage.view, int(stage.top)
        screen.fill((0, 0, 0))
        behind = BEHIND.get(stage.place)
        if behind == NIGHT:
            for (y0, low), (y1, high) in zip(SKY, SKY[1:]):
                for y in range(y0, y1):
                    screen.fill([int(a + (b - a) * (y - y0) / (y1 - y0)) for a, b in zip(low, high)], (0, y, screen.get_width(), 1))
        if behind:
            seen = int(stage.left) + (screen.get_width() - SEEN) // 2  # half as fast as the original's view, which begins here
            self.renderer(behind).draw(screen, seen // 2 - (seen - left), top // 2, wrap=True)
        front = self.renderer(stage.place)
        if stage.start == FIRST:
            front = self._tinted.setdefault(stage.place, None) or firelit(front.layer)
            self._tinted[stage.place] = front
        front.draw(screen, left, top + self._shake(stage))

    @staticmethod
    def _shake(stage: Stage) -> int:
        return 2 if stage.shaking % 2 else 0

    def cast(self, screen, stage: Stage) -> None:
        left, top = stage.view, int(stage.top) + self._shake(stage)
        for actor in sorted(stage.actors.values(), key=lambda who: who.slot in CAST):
            if actor.hidden:
                continue
            if actor.slot in CAST:
                sprites, palette, _ = CAST[actor.slot]
                if 0 <= actor.frame < sprites.count and actor.animation:
                    self.painter.draw(screen, actor, sprites, palette, left - round(stage.seen_at(actor) - actor.x), top)
            elif actor.picture and actor.animation != PIVOT:
                picture, x, y = self._thing(actor, stage.start)
                screen.blit(picture, (int(stage.seen_at(actor)) - left - x, int(actor.y) - top - y))

    def finish(self, screen, stage: Stage, window) -> None:
        """The light and the window."""
        if stage.light < 1:
            screen.fill((int(255 * stage.light),) * 3, special_flags=pygame.BLEND_MULT)
        if stage.showing:
            window.draw(screen, stage.say, stage.shown, 178 if stage.place is not None else 40)
