"""Things to stand on that move: logs in the ponds, lifts in the castle, hover platforms in the palace.

Their places and their rules are the ROM's (lists at 0x1B773 and on, routines 0x12D55-0x1325A); see docs/findings.md.
"""
from __future__ import annotations

import math

SOLID_BIT = 64


class Mover:
    """Made from the place in the ROM's list: x is its middle there. `x` is then the left edge, `top` where feet stand."""

    width = 48
    kind, painter = "", "forest"
    dx = 0.0  # how far it moved sideways in the last step
    over = False  # gone for good

    def __init__(self, x: float, y: float, phase: float = 0.0) -> None:
        self.x, self.y, self.phase = x - self.width / 2, y, phase
        self.time = 0
        self.top = self.before = self._height()

    def _height(self) -> int:
        raise NotImplementedError

    def settle(self, world) -> None:
        """Look at the map it is in, once."""

    @property
    def span(self) -> tuple[float, float]:
        """The left and right end of everywhere it goes."""
        return self.x, self.x + self.width

    def under(self, x: float, half: int = 8) -> bool:
        """Is any part of somebody standing at x above it?"""
        return self.x - half < x < self.x + self.width + half

    def step(self, ridden: bool) -> None:
        self.time += 1
        self.before, self.top = self.top, self._height()


class Log(Mover):
    """Bobs in the water, and sinks for as long as somebody stands on it (ROM 0x12FA1-0x13028)."""

    width = 64
    kind = "log"
    DEEP, START = 31, 8  # its upper side is this far above its place; it begins this much too low
    FALL, MOST_FALL = 1 / 32, 0.625
    LIFT, MOST_LIFT = 0.0508, 1.0
    SINK = 1.25

    def __init__(self, x: float, y: float, phase: float = 0.0) -> None:
        self.level, self.height, self.speed = y + 1, float(y + 1 + self.START), 0.0
        for _ in range(round(phase * 100)):  # they do not all bob together
            self._bob()
        super().__init__(x, y, phase)

    def _height(self) -> int:
        return math.floor(self.height) - self.DEEP

    def _bob(self) -> None:
        if self.height < self.level:
            self.speed = min(self.MOST_FALL, self.speed + self.FALL)
        else:
            self.speed = max(-self.MOST_LIFT, min(self.speed, self.MOST_LIFT) - self.LIFT)
        self.height += self.speed

    def step(self, ridden: bool) -> None:
        if ridden:
            self.speed = self.SINK
            self.height += self.speed
        else:
            self._bob()
        super().step(ridden)


class Lift(Mover):
    """Goes up and down for ever, one pixel a frame (ROM 0x12F63-0x12FA0). It begins at the bottom."""

    kind = "lift"
    WAY, DEEP = 81, 15
    SWING_FRAMES = 2 * WAY  # for a round

    def _height(self) -> int:
        time = (self.time + round(self.phase * self.SWING_FRAMES)) % self.SWING_FRAMES
        return round(self.y) - self.DEEP - (time if time < self.WAY else self.SWING_FRAMES - time)


KINDS = {"log": Log, "lift": Lift}  # palace.py adds its own
