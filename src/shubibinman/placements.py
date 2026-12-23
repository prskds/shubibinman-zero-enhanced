"""Who stands where, read from the ROM's own lists. Format and sources: docs/findings.md.

Each list has six bytes per enemy: column, row, a three-byte number that says what it is, and one more
that is the thing it leaves behind (or, for traps, which one of its kind it is).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from .cave import ArmRobot, Dragon, Lamp, Miner, Orb
from .enemies import Ambush, Gunner, Robot, Soldier, Spring
from .forest import Fish, Hedgehog, Plate, Saw
from .fortress import FireShape, Jet
from .hero import World
from .items import COIN, COIN_OR_BATTERY, KINDS as KIND_OF
from .museum import Dinosaur, Door, Idol, Post, Pot
from .palace import Acrobat, Guillotine, Rabbit

LISTS = {  # map: (file offset, number of entries)
    39: (0x1B2D4, 19), 40: (0x1B348, 15), 41: (0x1B3A4, 16), 42: (0x1B406, 10), 53: (0x1B4CB, 17),
    54: (0x1B537, 11), 55: (0x1B57F, 21), 56: (0x1B603, 21), 66: (0x1B773, 19), 67: (0x1B7E7, 21),
    68: (0x1B867, 20), 69: (0x1B8E1, 42), 70: (0x1B9DF, 30), 92: (0x1BDF1, 25), 93: (0x1BE89, 11),
    94: (0x1BECD, 18), 95: (0x1BF3B, 9), 81: (0x1BB41, 18), 82: (0x1BBAF, 22), 83: (0x1BC35, 27),
    102: (0x1C09F, 14), 103: (0x1C0F5, 10), 104: (0x1C133, 14), 105: (0x1C189, 10), 106: (0x1C1C7, 19),
    107: (0x1C23B, 1),
}
KINDS = {
    0x09C60: Soldier, 0x0A356: Idol, 0x0A861: Dinosaur, 0x0AEF9: Pot, 0x0B261: Dragon, 0x0B991: Rabbit, 0x0BFBB: Jet,
    0x10B04: Robot, 0x1115E: Gunner, 0x116DA: Spring, 0x11BE4: Hedgehog, 0x1212F: Fish, 0x12405: ArmRobot,
    0x12892: Acrobat, 0x13259: Guillotine, 0x13356: Saw, 0x136A9: Plate, 0x13831: Lamp, 0x1392D: Ambush,
    0x13B89: Door, 0x22DFD: Miner, 0x266A7: FireShape, 0x26936: Orb, 0x26A6B: Orb,
}
# Also in the lists, but made by us from the map: the exit, and what carries the heroes (movers.py).
ELSEWHERE = {0x2100E, 0x12D55, 0x12D93, 0x13029, 0x13067, 0x1348C}
STANDING = (Soldier, Dinosaur, Pot, Rabbit, Robot, Gunner, Spring, Hedgehog, ArmRobot, Acrobat, Miner, Dragon)
SPEARS, SPEAR_WAYS = 0x1CE7D, {0x1348C: (0, 1), 0x134D0: (-1, 0), 0x13514: (1, 0)}  # by plate; which way each flies
SHAPES = 0x1ED48
DRAWS = 0x1D141  # what those leave for whom the list does not say


@dataclass(frozen=True)
class Placement:
    kind: type
    x: int
    y: int
    leaves: int | None  # number of the thing it leaves behind; None for traps
    extra: tuple = ()  # more for its constructor


def _code(bank: int, low: int, high: int) -> int:
    return (bank << 16 | high << 8 | low) - 0xC00000


def _spears(data: bytes, plate: int) -> tuple:
    """What a plate sets off: (x, y, way across, way down) of each spear."""
    at, found = 0x10000 + struct.unpack_from("<H", data, SPEARS + plate * 2)[0], []
    while data[at] != 0xFF:
        way = SPEAR_WAYS[_code(*data[at + 2:at + 5])]
        found.append((data[at] * 16, data[at + 1] * 16, *way))
        at += 6
    return tuple(found)


def _shape(data: bytes, number: int) -> tuple:
    """A trap of fire: its balls as (angle, distance), size, angle, turning speed, and what it does over time."""
    at = 0x10000 + struct.unpack_from("<H", data, SHAPES + number * 2)[0]
    balls_at, angle, size, speed, steps_at = struct.unpack_from("<HHHhH", data, at)
    balls, at = [], 0x10000 + balls_at
    while struct.unpack_from("<H", data, at)[0]:
        balls.append((data[at], data[at + 1]))
        at += 2
    names, steps, at, places = {0x688C: "turn to", 0x68CA: "wait", 0x68F3: "size"}, [], 0x10000 + steps_at, {}
    while True:
        places[at & 0xFFFF] = len(steps)
        word, value = struct.unpack_from("<HH", data, at)
        if word == 0x68EA:
            return tuple(balls), size, angle & 0xFF, speed, tuple(steps), places[value]
        if word not in names:  # stays as it is
            return tuple(balls), size, angle & 0xFF, speed, tuple(steps), None
        steps.append((names[word], value & 0xFF))
        at += 4


def _settle(world: World, x: int, y: int) -> int:
    """The floor under somebody who drops in: in the wide view they would be seen hanging there."""
    way = -16
    while world.blocked(x, y):
        if y <= 16:  # nothing free above
            way = 16
        y += way
    floor = world.floor(x, y, world.height)
    return y if floor is None else int(floor)


def placements(data: bytes, number: int, world: World) -> tuple[Placement, ...]:
    """Everybody in the list of this map."""
    at, count = LISTS.get(number, (0, 0))
    found = []
    for index in range(count):
        column, row, bank, low, high, extra = data[at + index * 6:at + index * 6 + 6]
        code = _code(bank, low, high)
        if code in ELSEWHERE:
            continue
        kind, x, y = KINDS[code], column * 16, row * 16
        drawn = data[DRAWS + (index * 6 >> 2 & 15)]
        drop, more = extra or (COIN_OR_BATTERY if KIND_OF[drawn - 1] is COIN else drawn), ()
        if issubclass(kind, STANDING) and kind is not Ambush:
            y = _settle(world, x, y)
        elif kind is Plate:
            drop, more = None, (_spears(data, extra),)
        elif kind is FireShape:
            drop, more = None, _shape(data, extra)
        elif kind is Orb:
            drop, more = None, ((-extra, 0) if code == 0x26936 else (0, -extra),)
            y += 8 if code == 0x26936 else 0
        elif kind is Saw:
            drop = None
        elif kind is Door:  # the list has its upper left corner
            drop = None
            kind, x, y = (Door, x + 8, y + 64) if extra == 1 else (Post, x + 16, y + 48)
        found.append(Placement(kind, x, y, None if issubclass(kind, (Guillotine, Lamp)) else drop, more))
    return tuple(found)
