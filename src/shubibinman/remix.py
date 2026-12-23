"""The songs remixed: the same notes and recordings, taken apart, and drums, bass and melodies treated each by itself.

Our own, not the console's sound. Numbers that say how strong something is were chosen by ear.
"""
from __future__ import annotations

import math
import os
import sys
import threading
import wave
from array import array
from multiprocessing import Pool, parent_process
from pathlib import Path

from . import sound
from .sound import RATE

VERSION = 1  # raise this when songs should be made again
TAPS = 12  # neighbouring samples that count
TAIL = 2 * RATE  # how long the room rings on
SEATS = (0.0, -0.9, 0.9, -0.5, 0.5, 0.2)  # where each track sits: -1 left, 1 right
LIMIT, ROOM_LEFT = 24000, 8700  # louder than this is pressed down softly
WORKERS = 3  # the game runs beside it

_tables: dict[float, list[tuple[float, ...]]] = {}


def _table(cut: float) -> list[tuple[float, ...]]:
    """A sharp filter (windowed sinc) for 256 places between two samples: lets through all below `cut`."""
    if cut not in _tables:
        table = []
        for i in range(256):
            row = []
            for k in range(TAPS):
                x = k - TAPS // 2 + 1 - i / 256
                window = 0.5 + 0.5 * math.cos(math.pi * x / (TAPS / 2)) if abs(x) < TAPS / 2 else 0
                row.append(window * (cut if x == 0 else math.sin(math.pi * x * cut) / (math.pi * x)))
            whole = sum(row)
            table.append(tuple(value / whole for value in row))
        _tables[cut] = table
    return _tables[cut]


def play_clear(sample, speed: float, count: int, bends=((0, 1.0),)) -> list[float]:
    """Like `sound.play_sample`, without the console's muffling."""
    data, loop = sample
    top = speed * max(change for _, change in bends)
    if loop is not None:
        turn = data[loop:]
        data = data + turn * (int(count * top - len(data) + TAPS) // len(turn) + 2)
    half = TAPS // 2
    data = [0] * half + list(data) + [0] * (TAPS + 1)
    end, place = len(data) - TAPS - 1, float(half)
    table = _table(round(min(0.95, 0.95 / top), 2))
    out: list[float] = []
    for (start, change), stop in zip(bends, [start for start, _ in bends[1:]] + [count]):
        pace = speed * change
        for _ in range(start, min(stop, count)):
            i = int(place)
            if i >= end:
                return out
            a, b, c, d, e, f, g, h, j, k, m, n = table[int((place - i) * 256)]
            p, q, r, s, t, u, v, w, x, y, z, last = data[i - 5 : i + 7]
            out.append(p * a + q * b + r * c + s * d + t * e + u * f + v * g + w * h + x * j + y * k + z * m + last * n)
            place += pace
    return out


def loudness(side) -> float:
    return math.sqrt(sum(value * value for value in side) / len(side)) if len(side) else 0.0


def shelf(side: list[float], pitch: float, change: float, low: bool = True) -> list[float]:
    """Everything below `pitch` (or above) louder or softer by `change` dB, gently."""
    pace, gain, level = 1 - math.exp(-2 * math.pi * pitch / RATE), 10 ** (change / 20) - 1, 0.0
    out = []
    for value in side:
        level += pace * (value - level)
        out.append(value + gain * (level if low else value - level))
    return out


def without_rumble(side: list[float], pitch: float = 32) -> list[float]:
    """Takes away what is too low to hear."""
    pace = 1 - math.exp(-2 * math.pi * pitch / RATE)
    for _ in range(2):
        level, out = 0.0, []
        for value in side:
            level += pace * (value - level)
            out.append(value - level)
        side = out
    return side


def _above(side: list[float], pitch: float) -> list[float]:
    return shelf(shelf(side, pitch, -40), pitch, -40)


def lowness(side: list[float]) -> float:
    """How much of a part is bass, 0-1."""
    return loudness(shelf(shelf(side, 150, -40, False), 150, -40, False)) / max(1e-9, loudness(side))


def sparkle(side: list[float], pitch: float, amount: float) -> list[float]:
    """Adds new overtones above what the recordings hold."""
    high = _above(side, pitch)
    drive = 1.5 / (3 * loudness(high) + 1e-9)
    high = _above([math.tanh(value * drive + 0.3) - 0.29 for value in high], pitch * 1.3)
    gain = amount * loudness(side) / (loudness(high) + 1e-9)
    return [value + gain * extra for value, extra in zip(side, high)]


def doubled(side: list[float], late: int, depth: int, rate: float, phase: float) -> list[float]:
    """A second player: a moment later and never quite in tune."""
    out, turn = [0.0] * len(side), 2 * math.pi * rate / RATE
    for i in range(late + depth + 2, len(side)):
        place = i - late - depth * math.sin(turn * i + phase)
        whole = int(place)
        part = place - whole
        out[i] = side[whole] * (1 - part) + side[whole + 1] * part
    return out


def punch(side: list[float], amount: float) -> list[float]:
    """Hits stand out: louder where the sound has just jumped up."""
    up, down, slowly = (1 - math.exp(-1 / (RATE * seconds)) for seconds in (0.002, 0.02, 0.06))
    fast = slow = 0.0
    out = []
    for value in side:
        size = abs(value)
        fast += (up if size > fast else down) * (size - fast)
        slow += slowly * (size - slow)
        out.append(value * (1 + amount * max(0.0, min(1.0, (fast - slow) / (fast + 1)))))
    return out


def room(side, delays: tuple[int, ...]) -> array:
    """The echoes of a room, which soften and lose their brightness."""
    total = [0.0] * len(side)
    for delay in delays:
        line, at, dull = [0.0] * delay, 0, 0.0
        for i, value in enumerate(side):
            old = line[at]
            dull += 0.6 * (old - dull)
            line[at] = value + 0.74 * dull
            total[i] += old
            at = at + 1 if at + 1 < delay else 0
    for delay in (149, 53):  # blurs them
        line, at = [0.0] * delay, 0
        for i, value in enumerate(total):
            old = line[at]
            line[at] = value = value + 0.6 * old
            total[i] = old - 0.6 * value
            at = at + 1 if at + 1 < delay else 0
    return array("f", [value / len(delays) for value in total])


def _part(job):
    """What `_treated` makes, in a form that takes little memory."""
    part = _treated(*job)
    return part and ([array("f", side) for side in part[0]], *part[1:])


def _treated(data: bytes, number: int, who):
    """One part of the song treated: left and right, how loud it goes in the mix and how much of it into the room.

    The part is "drums" or the number of a track. None if it never plays."""

    def mine(voice) -> bool:
        drum = voice.rings or voice.instrument.slot == sound.NOISE
        return drum if who == "drums" else not drum and voice.track == who

    sides, loop = sound.render_sides(data, number, play_clear, mine)
    if max(max(map(abs, side)) for side in sides) < 1:
        return None
    tail = [0.0] * min(TAIL, len(sides[0]) - loop)
    left, right = (without_rumble(side + tail) for side in sides)  # what rings in the tail goes on where it repeats
    if who == "drums":
        return [sparkle(punch(side, 0.7), 5000, 0.16) for side in (left, right)], 1.12, 0.10
    middle = [(a + b) / 2 for a, b in zip(left, right)]
    if lowness(middle) > 0.6:  # the bass: warmer, so that small speakers play it too
        loud = 2.5 * loudness(middle)
        middle = shelf([value + 0.35 * loud * math.tanh(2 * value / loud) for value in middle], 900, 1.5, False)
        return [middle, middle], 0.72, 0.02
    middle = sparkle(middle, 3200, 0.13)
    angle = (0.5 + 0.3 * SEATS[who]) * math.pi / 2
    others = doubled(middle, 420, 38, 0.55, 0), doubled(middle, 560, 45, 0.43, 2)
    return [
        [value * loud * 1.41 + 0.42 * other for value, other in zip(middle, second)]
        for loud, second in zip((math.cos(angle), math.sin(angle)), others)
    ], 0.92, 0.24


def _evened(sides: list[list[float]], loop: int) -> list[list[float]]:
    """Quiet passages a little fuller. Where the song repeats, the loudness goes on as at the place it repeats from."""
    total = len(sides[0])
    up, down = 1 - math.exp(-1 / (RATE * 0.02)), 1 - math.exp(-1 / (RATE * 0.25))
    usual = level = sum(map(loudness, sides)) / 2 or 1.0
    gains = []
    for a, b in zip(*sides):
        size = max(abs(a), abs(b))
        level += (up if size > level else down) * (size - level)
        gains.append((max(level, 0.3 * usual) / (1.5 * usual)) ** -0.35)
    if loop < total:
        last = min(RATE // 5, total - loop)
        for i in range(last):
            at = total - last + i
            gains[at] += (gains[loop] - gains[at]) * i / last
    return [[value * gain for value, gain in zip(side, gains)] for side in sides]


def heard(sides) -> float:
    """How loud something seems; bass counts less."""
    return loudness(shelf(without_rumble([(a + b) / 2 for a, b in zip(*sides)], 60), 200, -6))


def _pressed(value: float) -> int:
    size = abs(value)
    return int(value if size < LIMIT else math.copysign(LIMIT + ROOM_LEFT * math.tanh((size - LIMIT) / ROOM_LEFT), value))


def remix(data: bytes, number: int, plain: bytes, loop: int, pool) -> bytes:
    """The song as 16-bit stereo, as long and as loud as `plain`, which repeats from byte `loop`."""
    old, loop = array("h", plain), loop // 4
    total = len(old) // 2
    parts = [part for part in pool.map(_part, [(data, number, who) for who in ("drums", *range(len(SEATS)))], 1) if part]
    if not parts:
        return plain
    dry, echoing = [], []
    for side in (0, 1):
        near = far = array("f", bytes(4 * len(parts[0][0][0])))
        for sides, gain, share in parts:
            near = array("f", [a + b * gain for a, b in zip(near, sides[side])])
            far = array("f", [a + b * gain * share for a, b in zip(far, sides[side])])
        dry.append(near)
        echoing.append(far)
    rooms = pool.starmap(room, zip(echoing, ((1423, 1709, 1933, 2221), (1481, 1657, 1987, 2143))))
    mixed = []
    for near, far in zip(dry, rooms):
        both = shelf([a + b for a, b in zip(near, shelf(far, 250, -8))], 5000, 1.5, False)
        side = both[:total]
        for i, value in enumerate(both[total:]):  # what still rings at the end goes on where the song repeats
            side[loop + i] += value
        mixed.append(side)
    mixed = _evened(mixed, loop)
    gain = heard((old[::2], old[1::2])) / (heard(mixed) or 1.0)
    out = array("h", bytes(len(plain)))
    for offset, side in enumerate(mixed):
        out[offset::2] = array("h", [_pressed(value * gain) for value in side])
    return out.tobytes()


def remix_file(folder: Path, number: int) -> Path:
    return folder / f"remix_{number:02}_v{sound.VERSION}_{VERSION}.wav"


def save_remix(data: bytes, number: int, folder: Path, pool) -> Path:
    """Save as a WAV, beside the plain song, which is made first if it is missing."""
    path = sound.song_file(folder, number)
    if not path.exists():
        sound.save_song(data, number, folder)
    with wave.open(str(path)) as file:
        plain = file.readframes(file.getnframes())
    mixed = remix(data, number, plain, int(path.with_suffix(".loop").read_text()), pool)
    sound.save_wave(remix_file(folder, number), mixed)
    return remix_file(folder, number)


def _end_with_the_parent() -> None:
    """When the game closes it ends the maker; its helpers must not go on alone."""

    def wait() -> None:
        parent_process().join()
        os._exit(0)

    threading.Thread(target=wait, daemon=True).start()


if __name__ == "__main__":
    from .rom import load

    with Pool(max(1, min(WORKERS, (os.cpu_count() or 2) // 2)), _end_with_the_parent) as workers:
        for song in sys.argv[3:]:
            save_remix(load(Path(sys.argv[1])).data, int(song), Path(sys.argv[2]), workers)
