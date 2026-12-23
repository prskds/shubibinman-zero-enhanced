"""Music and sound effects, from the ROM's samples and note lists.

The samples (BRR, a publicly documented console format), the songs, and the tables of instruments and effects are read
from the ROM. How notes are played follows what its sound program was found to do; the code here is our own.
See docs/findings.md.
"""
from __future__ import annotations

import math
import subprocess
import sys
import wave
from array import array
from dataclasses import dataclass
from operator import add
from pathlib import Path

RATE = 32000  # what we play at: the same as the console
SAMPLE_RATE = 32000  # the console's
SONG_BANKS = (0xD8000, 0xE0000, 0xE8000)
UPLOAD, COMMON_BANK = 0xD0000, 0x1600  # what goes to the sound chip; the samples that are always there begin at 0x1600
SAMPLE_BANKS = ((0xF0000, 0, 6), (0xF8000, 24, 31), (0xA8000, 46, 52))  # offset, first slot, slot of the filler

# Tables in the sound chip's memory. How they are used was read from its program: see docs/findings.md.
INSTRUMENTS = 0x0E52  # 8 bytes each: sample, its note, fine tuning, envelope (2), -, frames before the vibrato, which vibrato
DRUM_SPLITS = 0x0E47  # first instrument for drums, then the note at which each next one begins
PITCHES = 0x0C4B  # by semitone, 0x1000 is the speed of the recording
PANS = 0x0C2C  # loudness by place, for 31 places
VIBRATO_STARTS, VIBRATOS = 0x0CF5, 0x0CFD
EFFECTS_AT = 0x1100  # where each sound effect is
DRUMS = 127  # this instrument stands for all the drums
LEGATO = 0x80  # added to an instrument: a new note only changes the pitch of the old one
NOISE = 0  # this sample is played as noise; the note says how high

MUSIC_TRACKS, VOICES = 6, 8
TRACK_ORDER = (0, 5, 4, 1, 2, 3)
TICKS = 48  # per beat
TIMER = 8000  # the console's timers count whole steps of 1/8000 s
FRAME = 133 / TIMER  # the second timer: effects, vibrato and the end of notes go by it
FALL, FIRST_FALL = 240 / 256 * 127 / 256, 240 / 256  # a note of the music that has ended gets this much softer each time
# How many samples pass between two steps of an envelope: public hardware documentation.
STEPS = (0, 2048, 1536, 1280, 1024, 768, 640, 512, 384, 320, 256, 192, 160, 128, 96, 80, 64, 48, 40, 32, 24, 20, 16, 12, 10,
         8, 6, 5, 4, 3, 2, 1)
GRAIN = 32  # samples that share one step of loudness
ECHO_DELAY, ECHO, ECHO_AGAIN = 1536, 32 / 82, 0.25  # samples, first repeat against the sound itself, and each one after it
LONGEST = 8 * RATE
SECONDS = 1 / 60.0988  # one frame of the game
REST = 30
EASE = 160  # samples over which a voice changes its loudness; the console jumps, and clicks
LOUDNESS = 0.55
GAIN = 2.0  # from the console's level to ours
VERSION = 6  # raise this when songs should be made again

# number in the ROM's table, by what happens
EFFECTS = {
    "swing": 0, "hit": 1, "pickup": 3, "alarm": 4, "more life": 6, "small blast": 7, "blast": 8, "heavy hit": 10,
    "raita shot": 28, "raita hurt": 29, "azuki shot": 31, "azuki hurt": 32,
}


def _word(data, at: int) -> int:
    return data[at] | data[at + 1] << 8


def decode_brr(data, start: int, loop: int | None = None) -> tuple[list[int], int | None]:
    """The sound of the 9-byte blocks from `start`, and where it repeats from. `loop` is the block it goes back to,
    as an offset from `start`. As on the console, each value is worked out from the two before it, also across the
    repeat, and values too large for 15 bits wrap round instead of being cut off."""
    out: list[int] = []
    old = older = 0
    at, seen = start, {}
    while True:
        if at == start + (loop if loop is not None else -1):
            if (old, older) in seen or len(seen) == 16:  # from here on it only repeats itself
                return out, seen.get((old, older), max(seen.values()))
            seen[old, older] = len(out)
        header = data[at]
        shift, method = header >> 4, header >> 2 & 3
        for i in range(16):
            nibble = data[at + 1 + i // 2] >> (0 if i % 2 else 4) & 15
            value = nibble - 16 if nibble > 7 else nibble
            value = (value << shift) >> 1 if shift <= 12 else (-2048 if value < 0 else 0)
            if method == 1:
                value += (old >> 1) + (-old >> 5)
            elif method == 2:
                value += old - (older >> 1) + (older >> 5) + (old * -3 >> 6)
            elif method == 3:
                value += old - (older >> 1) + (old * -13 >> 7) + ((older >> 1) * 3 >> 4)
            value = max(-32768, min(32767, value)) * 2
            older, old = old, (value + 0x8000 & 0xFFFF) - 0x8000
            out.append(old >> 1)
        if header & 1:
            if loop is None:
                return out, None
            at = start + loop
        else:
            at += 9


def _table(data: bytes, bank: int) -> list[int]:
    """The 16-bit offsets a bank starts with; the first entry's data follows the table."""
    offsets: list[int] = []
    while not offsets or len(offsets) * 2 < min(offsets):
        offsets.append(_word(data, bank + len(offsets) * 2))
    return offsets


def _sample(data, start: int, loop: int) -> tuple[list[int], int | None]:
    size = 0
    while not data[start + size] & 1:
        size += 9
    inside = 0 <= loop <= size and data[start + size] & 2  # the last block says whether the sample repeats
    return decode_brr(data, start, loop // 9 * 9 if inside else None)


def chip_memory(data: bytes) -> bytearray:
    """What the sound chip holds once the game has started."""
    memory = bytearray(0x10000)
    at = UPLOAD
    while 0 < (size := _word(data, at)) <= 0x2000:
        target = _word(data, at + 2)
        memory[target : target + size] = data[at + 4 : at + 4 + size]
        at += 4 + size
    return memory


def load_samples(data: bytes) -> dict[int, tuple[list[int], int | None]]:
    """slot: (samples, where it loops back to). The four banks fill one row of 64 slots."""
    memory = chip_memory(data)
    samples = {}
    filler = _word(memory, COMMON_BANK + 4)
    for slot in range(64):
        start, loop = _word(memory, COMMON_BANK + slot * 4), _word(memory, COMMON_BANK + slot * 4 + 2)
        if slot == 1 or start != filler:
            samples[slot] = _sample(memory, start, loop - start)
    for bank, first, filler_slot in SAMPLE_BANKS:
        offsets = _table(data, bank)
        common = max(offsets, key=offsets.count)
        for slot, offset in enumerate(offsets, first):
            if offset != common or slot == filler_slot:
                size, loop = _word(data, bank + offset), _word(data, bank + offset + 2)
                samples[slot] = _sample(data, bank + offset + 4, loop if loop < size else -1)
    return samples


def song_places(data: bytes) -> list[int]:
    return [bank + offset for bank in SONG_BANKS for offset in _table(data, bank)]


def _signed(byte: int) -> int:
    return byte - 256 if byte > 127 else byte


@dataclass(frozen=True)
class Instrument:
    slot: int
    base: int  # the note the sample was recorded at
    fine: int  # 256ths of the speed
    attack: int
    sustain: int
    delay: int  # frames before the vibrato
    wave: tuple[int, ...]  # vibrato, 256ths of the speed, one per frame
    again: int  # where the vibrato repeats from


class Bank:
    """The tables that say how notes sound."""

    def __init__(self, data: bytes) -> None:
        self.memory = chip_memory(data)
        self.samples = load_samples(data)
        self._known: dict[int, Instrument] = {}

    def instrument(self, number: int, note: int) -> Instrument:
        number &= ~LEGATO
        if number == DRUMS:
            number, at = self.memory[DRUM_SPLITS], DRUM_SPLITS + 1
            while note >= self.memory[at]:
                number, at = number + 1, at + 1
        if number not in self._known:
            slot, base, fine, attack, sustain, _, delay, vibrato = self.memory[INSTRUMENTS + number * 8 :][:8]
            start = at = VIBRATOS + self.memory[VIBRATO_STARTS + vibrato]
            while self.memory[at] >> 4 != 8:  # 8n: go back n places
                at += 1
            wave = tuple(_signed(value) for value in self.memory[start:at])
            self._known[number] = Instrument(
                slot, base, _signed(fine), attack, sustain, delay, wave, len(wave) - (self.memory[at] & 15))
        return self._known[number]

    def speed(self, instrument: Instrument, note: int, bend: int) -> float:
        at = PITCHES + 2 * max(0, min(84, note - instrument.base + 60))
        return min(0x3FFF, _word(self.memory, at) * (1 + _signed(instrument.fine + bend & 255) / 256)) / 0x1000

    def sides(self, pan: int, velocity: int) -> tuple[int, int]:
        return tuple(self.memory[PANS + max(0, (place >> 2) - 1)] * velocity >> 8 for place in (pan, 127 - pan))


class Track:
    """Reads one row of notes. A step is (how long until the next one, what to play or None)."""

    def __init__(self, data, at: int) -> None:
        self.data, self.at = data, at
        self.instrument, self.pan, self.bend, self.room = 0, 64, 0, 1
        self.length = self.gate = self.velocity = 0
        self.outer = self.inner = None  # places to go back to; a loop can hold one other
        self.turns = 0
        self.wait = 0
        self.over = False
        self.seen: dict[int, int] = {}  # place: tick at which it was reached first
        self.repeats: int | None = None  # the tick it goes back to for ever
        self.period = 0

    def _back(self, place: int, tick: int) -> None:
        if self.repeats is None:
            self.repeats, self.period = self.seen[place], tick - self.seen[place]
            self.over = not self.period
        self.at = place

    def notes(self, tick: int):
        """Everything that begins at this tick, as (note, gate, velocity, bend, pan, instrument)."""
        while not self.over:
            if self.wait:
                self.wait -= 1
                return
            byte, value = self.data[self.at], self.data[self.at + 1]
            if byte == 0xFE:
                self.over = True
            elif byte == 0xF9:
                self.at += 1
                if self.outer is None:
                    self.outer = self.at
                self.inner, self.turns = self.at, 0
                self.seen.setdefault(self.at, tick)
            elif byte == 0xF8:
                self.turns += 1
                if self.inner is None:
                    if self.outer is None:
                        self.over = True
                    else:
                        self._back(self.outer, tick)
                elif not value:
                    self._back(self.inner, tick)
                elif self.turns < value:
                    self.at = self.inner
                else:
                    self.at, self.inner = self.at + 2, None
            elif byte in (0xF6, 0xF7, 0xFA, 0xFC, 0xFD):
                self.at += 2
                if byte == 0xFA:
                    self.pan = value
                elif byte == 0xFC:
                    self.instrument = value
                elif byte == 0xFD:
                    self.bend = value
                elif byte == 0xF6:
                    self.room = value
            elif byte > 0xF0:
                raise ValueError(f"unknown music command {byte:02X}")
            else:
                self.at += 1
                if byte < 0x80:
                    self.length, self.at = value, self.at + 1
                    if byte:
                        self.gate, self.velocity = self.data[self.at], self.data[self.at + 1]
                        self.at += 2
                self.wait = self.length
                if byte & 0x7F:
                    yield byte & 0x7F, self.gate or 256, self.velocity, self.bend, self.pan, self.instrument


@dataclass
class Voice:
    """One sound on one of the chip's eight voices. Times are in ticks."""

    track: int
    note: int
    start: int
    instrument: Instrument
    left: int  # ticks until it ends
    changes: list[tuple[int, float, tuple[int, int]]]  # (when, speed, loudness left and right)
    ended: int | None = None
    cut: int | None = None  # when another note takes its voice
    order: int = 0  # who is oldest
    rings: bool = False  # drums do not fall silent when they end, only when another note takes their voice


class Song:
    """The voices of a song, from its beginning to `end`; it repeats from `loop`, or plays once if they are equal."""

    AFTER = TICKS * 8  # ticks looked at past the end, to see which note cuts off which

    def __init__(self, data: bytes, number: int, bank: Bank | None = None) -> None:
        self.bank = bank or Bank(data)
        place = song_places(data)[number]
        body = place + 2
        self.tempo = data[body]  # beats per minute
        self.starts = [body + _word(data, body + 1 + i * 2) for i in range(MUSIC_TRACKS)]
        self.data = data
        self.loop, self.end = self._length()
        self.voices = self._play()

    def _length(self) -> tuple[int, int]:
        spans, last = [], 0
        for start in self.starts:
            track, tick = Track(self.data, start), 0
            while not track.over and track.repeats is None and tick < 100000:
                for _ in track.notes(tick):
                    pass
                tick += 1
            if track.period:
                spans.append((track.repeats, track.repeats + track.period))
            last = max(last, tick)
        return max(spans, key=spans.count) if spans else (last, last)

    def _play(self) -> list[Voice]:
        tracks = [Track(self.data, start) for start in self.starts]
        tracks[0].room = 2
        voices: list[Voice | None] = [None] * VOICES  # who sounds, or sounded last
        idle = [0] * VOICES  # since when it is free
        out: list[Voice] = []
        stamp = 0

        def sounding(track=None):
            return [i for i, v in enumerate(voices) if v and v.ended is None and track in (None, v.track)]

        for tick in range(self.end + (self.AFTER if self.loop < self.end else 0)):
            for i in sounding():
                voices[i].left -= 1
                if not voices[i].left:
                    voices[i].ended = idle[i] = tick
            for number in TRACK_ORDER:
                for note, gate, velocity, bend, pan, name in tracks[number].notes(tick):
                    instrument = self.bank.instrument(name, note)
                    change = tick, self.bank.speed(instrument, note, bend), self.bank.sides(pan, velocity)
                    mine = sounding(number)
                    held = next((i for i in mine if name & LEGATO or voices[i].note == note), None)
                    if held is not None:
                        voice = voices[held]
                        voice.note, voice.left, voice.order = note, gate, stamp
                        stamp += 1
                        voice.changes.append(change)
                        continue
                    busy = sounding()
                    if len(busy) < VOICES:  # the one that has been free for longest
                        place = min((i for i in range(VOICES) if i not in busy), key=lambda i: (idle[i], -i))
                    else:
                        if tracks[number].room >= len(mine):  # somebody has more than their share
                            mine = [i for i in busy if len(sounding(voices[i].track)) > tracks[voices[i].track].room] or mine
                        place = min(mine or busy, key=lambda i: voices[i].order)
                    if voices[place]:
                        voices[place].cut = tick
                        if voices[place].ended is None:
                            voices[place].ended = tick
                    voices[place] = Voice(number, note, tick, instrument, gate, [change], order=stamp, rings=name & 127 == DRUMS)
                    stamp += 1
                    out.append(voices[place])
        return [voice for voice in out if voice.start < self.end]


def _smoothing() -> list[tuple[float, float, float, float]]:
    """How much each of four neighbouring samples counts, for 256 places between the middle two. The console smooths
    with a bell curve; this one is close to it, not the exact table."""
    table = []
    for i in range(256):
        parts = [math.exp(-((i / 256 - at) ** 2) / (2 * BELL**2)) for at in (-1, 0, 1, 2)]
        table.append(tuple(part / sum(parts) for part in parts))
    return table


BELL = 0.55
SMOOTHING = _smoothing()


def play_sample(sample, speed: float, count: int, bends=((0, 1.0),)) -> list[float]:
    """`count` samples at our rate, played at `speed` times 32 kHz. bends: (from which of our samples, change of speed)."""
    data, loop = sample
    step = speed * SAMPLE_RATE / RATE
    if loop is not None:
        turn = data[loop:]
        longest = count * step * max(change for _, change in bends)
        data = data + turn * (int(longest - len(data)) // len(turn) + 2)
    data = [0, *data, 0, 0]
    end, place = len(data) - 3, 1.0
    out: list[float] = []
    for (start, change), stop in zip(bends, [start for start, _ in bends[1:]] + [count]):
        pace = step * change
        for _ in range(start, min(stop, count)):
            whole = int(place)
            if whole >= end:
                return out
            a, b, c, d = SMOOTHING[int((place - whole) * 256)]
            out.append(data[whole - 1] * a + data[whole] * b + data[whole + 1] * c + data[whole + 2] * d)
            place += pace
    return out


def noise(note: int, count: int) -> list[float]:
    """The chip's noise: a row of random bits, a new one every so many samples."""
    every, bits, out = STEPS[note & 31] or count, 0x4000, []
    while len(out) < count:
        bits = bits >> 1 | ((bits ^ bits >> 1) & 1) << 14
        out += [float(bits if bits < 0x4000 else bits - 0x8000)] * every
    return out[:count]


def envelope(attack: int, sustain: int, count: int) -> list[float]:
    """Loudness 0-1 for every GRAIN samples: up, down to a level, then slowly on down."""
    rates = STEPS[(attack & 15) * 2 + 1], STEPS[(attack >> 4 & 7) * 2 + 16], STEPS[sustain & 31]
    rise = 1024 if attack & 15 == 15 else 32
    level, stage, floor = 0, 0, ((sustain >> 5) + 1) * 256
    out, due = [], rates[0]
    for now in range(0, count, GRAIN):
        while due and due <= now + GRAIN:
            if stage == 0:
                level += rise
                if level >= 0x7E0:
                    level, stage = min(level, 0x7FF), 1
            else:
                level = max(0, level - ((level - 1 >> 8) + 1))
            if stage == 1 and level <= floor:
                stage = 2
            due = due + rates[stage] if rates[stage] and level else 0
        out.append(level / 2048)
        if not level and stage:
            break
    return out


def sound_of(bank: Bank, instrument: Instrument, note: int, bends, count: int, play=play_sample) -> list[float]:
    """A note without its ending, for up to `count` samples. bends: (our sample, speed)."""
    frame = FRAME * RATE
    first = bends[0][1]
    points = [(at, speed / first) for at, speed in bends]
    if any(instrument.wave):
        base, waves = list(points), []
        place, now = 0, (instrument.delay or 256) * frame
        while now < count:
            waves.append((int(now), 1 + instrument.wave[place] / 256))
            place = place + 1 if place + 1 < len(instrument.wave) else max(0, instrument.again)
            now += frame
        times = sorted({at for at, _ in base} | {at for at, _ in waves})
        points, at_base, at_wave = [], 0, -1
        for time in times:
            while at_base + 1 < len(base) and base[at_base + 1][0] <= time:
                at_base += 1
            while at_wave + 1 < len(waves) and waves[at_wave + 1][0] <= time:
                at_wave += 1
            points.append((time, base[at_base][1] * (waves[at_wave][1] if at_wave >= 0 else 1)))
    shape = envelope(instrument.attack, instrument.sustain, count)
    count = min(count, len(shape) * GRAIN)
    if instrument.slot == NOISE:
        out = noise(note, count)
    else:
        out = play(bank.samples[instrument.slot], first, count, points)
    for i, level in enumerate(shape):
        before = shape[i - 1] if i else level
        steps = enumerate(out[i * GRAIN : (i + 1) * GRAIN])
        out[i * GRAIN : (i + 1) * GRAIN] = [value * (before + (level - before) * k / GRAIN) for k, value in steps]
    return out


def _echo(side: list[float], loop: int) -> list[float]:
    """The sound with its echo; the echo of the end carries on at the place it repeats from."""
    total, wet = len(side), [0.0] * ECHO_DELAY
    for start in range(0, total, ECHO_DELAY):  # each stretch is made from the one before it
        before = wet[start : start + ECHO_DELAY]
        wet += [dry + ECHO_AGAIN * old for dry, old in zip(side[start : start + ECHO_DELAY], before)]
    out = [dry + ECHO * echo for dry, echo in zip(side, wet)]
    for i, echo in enumerate(wet[total : total + min(ECHO_DELAY, total - loop)]):
        out[loop + i] += ECHO * echo
    return out


def joined(side: list[float], loop: int) -> list[float]:
    """What rings on at the place the song repeats from comes from the beginning and from the end: both lead into it."""
    count = min(2 * EASE, loop) if loop < len(side) else 0
    for i in range(count):
        first, last, part = side[loop - count + i], side[i - count], (i + 1) / count
        side[loop - count + i], side[i - count] = first + last * part, last + first * part
    return side


def tick_seconds(tempo: int) -> float:
    return TIMER * 60 // (tempo * TICKS) / TIMER


def _pcm(sides) -> bytes:
    out = array("h", bytes(len(sides[0]) * 4))
    for offset, side in enumerate(sides):
        out[offset::2] = array("h", [max(-32767, min(32767, int(value * GAIN))) for value in side])
    return out.tobytes()


def render(data: bytes, number: int) -> tuple[bytes, int]:
    """The song once through, as 16-bit stereo, and the byte it repeats from."""
    sides, loop = render_sides(data, number)
    return _pcm(sides), loop * 4


def render_sides(data: bytes, number: int, play=play_sample, wanted=lambda voice: True) -> tuple[list[list[float]], int]:
    """Left and right, and the sample it repeats from. Only the voices that are `wanted`."""
    song = Song(data, number)
    per_tick = tick_seconds(song.tempo) * RATE
    total, loop = int(song.end * per_tick), int(song.loop * per_tick)
    if loop == total:
        loop = total = total + RATE // 2  # room for the last notes to ring
    sides = [0.0] * total, [0.0] * total
    known: dict = {}
    frame = FRAME * RATE
    for voice in filter(wanted, song.voices):
        begin = int(voice.start * per_tick)
        ended = int((voice.ended if voice.ended is not None else song.end + song.AFTER) * per_tick) - begin
        ringing = LONGEST if voice.rings else ended + int(16 * frame)
        count = min(ringing, int(voice.cut * per_tick) - begin if voice.cut is not None else ringing, LONGEST)
        if count <= 0:
            continue
        bends = [(voice.changes[0][0], voice.changes[0][1])]
        for when, speed, _ in voice.changes[1:]:
            if speed != bends[-1][1]:
                bends.append((when, speed))
        bends = tuple((int(when * per_tick) - begin, speed) for when, speed in bends)
        noted = voice.note if voice.instrument.slot == NOISE else 0
        key = voice.instrument, noted, bends, count
        if key not in known:
            known[key] = sound_of(song.bank, voice.instrument, noted, bends, count, play)
        sound = known[key]
        # its loudness changes with a tied note, and falls once it has ended
        levels = [(int(when * per_tick) - begin, both) for when, _, both in voice.changes]
        softer, now = FIRST_FALL, (int((begin + ended) / frame) + 1) * frame - begin
        last = levels[-1][1]
        while now < count and softer > 0.001 and not voice.rings:
            levels.append((int(now), (last[0] * softer, last[1] * softer)))
            softer, now = softer * FALL, now + frame
        sound = sound[:count]
        for k in range(min(len(sound), EASE)):  # nothing is cut off in the middle of a wave: that clicks
            sound[-1 - k] *= k / EASE
        now_at = levels[0][1]
        for (start, both), stop in zip(levels, [at for at, _ in levels[1:]] + [count]):
            before, now_at = now_at, both
            for side, loud, old in zip(sides, both, before):
                level, old = loud * 127 / 256 / 128, old * 127 / 256 / 128
                part = [value * level for value in sound[start:stop]]
                if old != level:
                    for k in range(min(EASE, len(part))):
                        part[k] = sound[start + k] * (old + (level - old) * k / EASE)
                at = begin + start
                fits = part[: max(0, total - at)]
                side[at : at + len(fits)] = map(add, side[at : at + len(fits)], fits)
                rest = part[len(fits) :] if total > loop else []  # rings on
                at = loop + max(0, at - total)
                rest = rest[: max(0, total - at)]
                side[at : at + len(rest)] = map(add, side[at : at + len(rest)], rest)
    return [joined(_echo(side, loop), loop) for side in sides], loop


def render_effect(bank: Bank, number: int, play=play_sample) -> bytes:
    """A sound effect: one or two tracks that go by the frame, without echo."""
    memory = bank.memory
    body = _word(memory, EFFECTS_AT + number * 2)
    out: tuple[list[float], list[float]] = [], []
    for i in range(2):
        start = _word(memory, body + i * 2)
        if start >> 8 == 0xFF:
            continue
        track, tick, notes = Track(memory, body + start), 0, []
        while not track.over and track.repeats is None and tick < 600:
            for step in track.notes(tick):
                notes.append((tick, *step))
            tick += 1
        for (when, note, gate, velocity, bend, pan, name), after in zip(notes, [n[0] for n in notes[1:]] + [10**6]):
            instrument = bank.instrument(name, note)
            begin, count = int(when * FRAME * RATE), int(min(gate, after - when) * FRAME * RATE)
            voice = sound_of(bank, instrument, note, ((0, bank.speed(instrument, note, bend)),), count, play)
            fade = min(len(voice), RATE // 125)  # the chip lets go within 8 ms
            for k in range(fade):
                voice[-1 - k] *= k / fade
            for side, loud in zip(out, bank.sides(pan, velocity)):
                side += [0.0] * (begin + len(voice) - len(side))
                side[begin : begin + len(voice)] = [a + b * loud / 128 for a, b in zip(side[begin:], voice)]
    size = max(map(len, out), default=0)
    return _pcm([side + [0.0] * (size - len(side)) for side in out])


def song_file(folder: Path, number: int) -> Path:
    return folder / f"song_{number:02}_v{VERSION}.wav"


def save_song(data: bytes, number: int, folder: Path) -> Path:
    """Save as a WAV; the repeat point goes in a small file beside it."""
    folder.mkdir(parents=True, exist_ok=True)
    sound, loop = render(data, number)
    path = song_file(folder, number)
    path.with_suffix(".loop").write_text(str(loop))
    save_wave(path, sound)
    return path


def save_wave(path: Path, sound: bytes) -> None:
    """There is never half a file under its name."""
    temporary = path.with_suffix(".part")
    with wave.open(str(temporary), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(sound)
    temporary.replace(path)


class Player:
    """Plays what a scene asks for. Songs are made once, in another process, and kept in `folder`.

    `remixed` is ours, the other is the console's sound. A remix takes longer to make: until it is there the plain song plays.
    """

    def __init__(self, rom, folder: Path) -> None:
        import pygame

        from .remix import play_clear, remix_file

        self.pygame, self.rom_path, self.folder = pygame, rom.path, folder
        self.on, self.song, self.maker, self.muted, self.remixed = False, None, None, False, True
        self.repeat = None
        self.playing: Path | None = None
        self.place = 0.0  # seconds into the song
        self.failed: set[Path] = set()
        self.rest = 0  # frames until it looks again for something to make
        self.remix_file, self.play_clear = remix_file, play_clear
        try:
            pygame.mixer.init(RATE, -16, 2, 512)
        except pygame.error:
            return  # no sound device: play silently
        self.on = True
        pygame.mixer.set_reserved(1)
        self.music = pygame.mixer.Channel(0)
        self.songs = len(song_places(rom.data))
        self.bank = Bank(rom.data)
        self.effects: dict = {}
        for number in EFFECTS.values():
            for remixed in (True, False):
                self._effect(number, remixed)

    def _effect(self, number: int, remixed: bool):
        if (number, remixed) not in self.effects:
            sound = render_effect(self.bank, number, self.play_clear if remixed else play_sample)
            self.effects[number, remixed] = self.pygame.mixer.Sound(buffer=sound)
            self.effects[number, remixed].set_volume(LOUDNESS)
        return self.effects[number, remixed]

    def mute(self) -> None:
        self.muted = not self.muted
        if self.on:
            self.music.set_volume(0 if self.muted else LOUDNESS)

    def switch(self) -> None:
        """Between the remix and the console's sound; the song goes on where it is."""
        self.remixed = not self.remixed

    def update(self, song: int | None, sounds: list) -> None:
        """Call once per game frame. The sounds go by name or by their number in the ROM."""
        if not self.on:
            return
        for name in set(sounds):
            if not self.muted:
                self._effect(EFFECTS.get(name, name), self.remixed).play()
        if song != self.song:
            self.song, self.repeat, self.playing, self.place = song, None, None, 0.0
            self.music.stop()
        if song is not None:
            if self.playing:
                self.place += SECONDS
            wanted = [song_file(self.folder, song)]
            if self.remixed:
                wanted.insert(0, self.remix_file(self.folder, song))
            best = self.playing if self.playing == wanted[0] else next((path for path in wanted if path.exists()), None)
            if best and best != self.playing:
                self._start(best)
            elif self.repeat and self.music.get_queue() is None:
                self.music.queue(self.repeat)
        self._make(song)

    def _start(self, path: Path) -> None:
        """From the place where the song is."""
        try:
            with wave.open(str(path)) as file:
                sound = file.readframes(file.getnframes())
            loop = int(song_file(self.folder, self.song).with_suffix(".loop").read_text())
        except OSError:  # Windows may hold a new file for a moment: again in the next frame
            return
        at = int(self.place * RATE) * 4
        if at >= len(sound) and loop < len(sound):
            at = loop + (at - loop) % (len(sound) - loop)
        self.repeat = self.pygame.mixer.Sound(buffer=sound[loop:]) if loop < len(sound) else False
        self.playing = path
        if at < len(sound):
            self.music.play(self.pygame.mixer.Sound(buffer=sound[at:]), fade_ms=60 if at else 0)
        else:
            self.music.stop()  # it is over
        self.music.set_volume(0 if self.muted else LOUDNESS)

    def _next(self, song: int | None) -> tuple[Path, str, int] | None:
        """What to make: the song that plays, then its remix, then the other remixes for later."""
        jobs = []
        if song is not None:
            jobs.append((song_file(self.folder, song), "sound", song))
        if self.remixed:
            others = [number for number in range(self.songs) if number != song]
            jobs += [(self.remix_file(self.folder, n), "remix", n) for n in ([] if song is None else [song]) + others]
        return next((job for job in jobs if job[0] not in self.failed and not job[0].exists()), None)

    def _make(self, song: int | None) -> None:
        if self.maker is not None:
            job, process = self.maker
            if process.poll() is None:
                if job[2] == song or song is None or self.playing:
                    return
                process.terminate()  # something for later; this song is needed now
            elif process.returncode:
                self.failed.add(job[0])
            self.maker = None
        elif self.rest:
            self.rest -= 1
            return
        self.rest = REST
        job = self._next(song)
        if job and self.rom_path:
            command = [sys.executable, "-m", f"shubibinman.{job[1]}", str(self.rom_path.resolve()), str(self.folder), str(job[2])]
            quiet = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if job[1] == "remix":
                quiet |= getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
            self.maker = job, subprocess.Popen(command, cwd=Path(__file__).parents[1], creationflags=quiet)

    def close(self) -> None:
        if self.maker is not None and self.maker[1].poll() is None:
            self.maker[1].terminate()
            self.maker[1].wait()
        if self.on:
            self.pygame.mixer.quit()


if __name__ == "__main__":
    from .rom import load

    save_song(load(Path(sys.argv[1])).data, int(sys.argv[3]), Path(sys.argv[2]))
