"""Music and sound effects, from the ROM's samples and note lists.

Only sound *data* is read: samples (BRR, a publicly documented console format) and songs, whose
layout was worked out from the data itself. The console's sound program is never read: drums, octaves, loudness
and echo were measured by comparing with a recording of the soundtrack. See docs/findings.md.
Values marked PLACEHOLDER have not been measured.
"""
from __future__ import annotations

import math
import subprocess
import sys
import wave
from array import array
from operator import add
from pathlib import Path

RATE = 32000  # what we play at: the same as the console
SAMPLE_RATE = 32000  # the console's
SONG_BANKS = (0xD8000, 0xE0000, 0xE8000)
UPLOAD, COMMON_BANK = 0xD0000, 0x1600  # chunks for addresses below 0x1600 are the sound program: skipped
SAMPLE_BANKS = ((0xF0000, 0, 6), (0xF8000, 24, 31), (0xA8000, 46, 52))  # offset, first slot, slot of the filler
DRUMS = 127  # this instrument's notes are drums, numbered as in General MIDI
# drum note: (sample slot, semitones against 32 kHz, loudness in dB). Fitted to the soundtrack recording.
KIT = {
    36: (2, 0, 10.7), 38: (4, -4, 0.4), 40: (4, -4, 0.4), 42: (6, -4, 3),
    41: (5, -18, 6), 45: (5, -8.5, 6), 48: (5, -2, 6), 50: (5, 2.5, 6),
    46: (8, 2, 4), 69: (4, 8, -2),  # PLACEHOLDER: too rare in the recording to be sure
}
# The note each instrument sounds at 32 kHz: from the length of its waves, and the octave from the recording.
TUNING = {
    0: 76.2, 1: 83.0, 12: 53.8, 13: 36.2, 14: 36.1, 15: 72.0, 16: 84.5, 17: 83.0, 18: 71.97,
    19: 84.4, 20: 75.94, 21: 84.3, 22: 72.23, 23: 79.01, 24: 72.1, 25: 88.91, 26: 84.36, 27: 77.2, 28: 65.9,
    29: 80.87, 30: 40.05, 31: 84.0, 32: 48.15, 33: 83.0, 34: 83.0,
}
# dB, against the ordinary lead instruments; fitted to 33 clips. Those left out were ordinary or too rare to tell.
LEVELS = {
    1: -1.5, 12: 6, 13: 1.5, 14: 2, 15: -3.5, 16: 4, 17: -2, 18: -5.5, 19: 0.5, 21: 1, 22: -3, 23: 4,
    27: -13, 28: -3, 29: -2, 31: 2, 32: 0.5, 33: 2, 34: 0.5,
}
ECHO_DELAY, ECHO, ECHO_AGAIN = 1543, 0.28, 0.2  # samples, strength of the first repeat, and of each one after it
FADE_PER_SECOND = 0.9  # the best of five against the recording: how much of a held note is left after a second
TAIL = 1e-20  # the same after a note has ended, until the next one on its track
DRUM_FADE = 0.3  # the same for drums, which ring until the next one
FADES = {14: 0.2, 18: 0.2, 29: 0.4}  # instruments that fade faster than the rest
SNARES, SNARE_FADE = (38, 40), 0.003
RELEASE = 0.005  # PLACEHOLDER, seconds: how quickly a note is cut off
TICKS = 48  # per beat
# The console's timer counts whole steps of 1/8000 s, so a tick is rounded down to them; the songs in the recording
# also run this much quicker than that. Measured on 24 clips of 16 songs; see docs/findings.md.
TIMER, QUICKER = 8000, 0.986
BEND = 12 / 128  # semitones: slides of 126 and -128 end on the note an octave away
LONGEST = 2 * RATE  # no need to follow a fading sound further
LOUDNESS = 0.55
VERSION = 4  # raise this when songs should be made again
# (slot, speed against 32 kHz, loudness, seconds or None for its own length). Matched with video B by
# comparing spectrograms, except where noted; see docs/findings.md. Jumps make no sound that could be found.
EFFECTS = {
    "swing": (35, 0.2, 0.5, None), "hit": (36, 0.2, 0.9, None),
    "raita hurt": (52, 0.3775, 0.8, None), "azuki hurt": (57, 0.4, 0.8, None),
    "blast": (49, 0.2, 0.8, 0.7),  # the closest of those compared, not a sure match
    "shot": (37, 0.4, 0.5, None),  # PLACEHOLDER
}
# Picking something up plays notes rather than a sample: (MIDI note, frames), measured at 139.8 s.
PICKUP_SLOT, PICKUP = 33, ((84, 7), (88, 3), (96, 5), (88, 4))  # PLACEHOLDER slot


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


def load_samples(data: bytes) -> dict[int, tuple[list[int], int | None]]:
    """slot: (samples, where it loops back to). The four banks fill one row of 64 slots."""
    memory = bytearray(0x10000)
    at = UPLOAD
    while 0 < (size := _word(data, at)) <= 0x2000:
        target = _word(data, at + 2)
        if target >= COMMON_BANK:
            memory[target : target + size] = data[at + 4 : at + 4 + size]
        at += 4 + size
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


class Song:
    """notes: (start, length, note, volume 0-1, instrument, pan 0-127, bends, room) in ticks; it repeats from `loop`
    to `end`, or plays once if they are equal. bends: (ticks since the start, semitones), changes of pitch while it
    sounds. room: until the track's next note, which cuts this one off.
    """

    ARGUMENTS = {0xF7: 1, 0xF8: 1, 0xF9: 0, 0xFA: 1, 0xFC: 1, 0xFD: 1, 0xFE: 0}

    def __init__(self, data: bytes, number: int) -> None:
        place = song_places(data)[number]
        size, body = _word(data, place), place + 2
        self.tempo = data[body]  # beats per minute
        count = (_word(data, body + 1) - 1) // 2
        starts = [_word(data, body + 1 + i * 2) for i in range(count)] + [size]
        tracks = [self._track(data, body + a, body + b) for a, b in zip(starts, starts[1:])]
        spans = [(loop, end) for _, loop, end in tracks if end > loop]
        last = max((end for _, _, end in tracks), default=0)
        self.loop, self.end = max(spans, key=spans.count) if spans else (last, last)
        self.notes = []
        for notes, loop, end in tracks:
            turn = end - loop
            for start, *rest in notes:
                while start < self.end:
                    self.notes.append((start, *rest))
                    if start < loop or not turn:
                        break
                    start += turn

    def _track(self, data: bytes, at: int, end: int):
        """One pass through a track: its notes, the tick it repeats from and the tick it ends."""
        time = length = gate = velocity = 0
        tied = False
        instrument, pan, volume, bend = 0, 64, 127, 0.0
        notes: list[list] = []
        loops: list[list[int]] = []  # place, times round, tick
        turn = None
        while at < end:
            byte = data[at]
            at += 1
            if byte in self.ARGUMENTS:
                value = data[at]
                at += self.ARGUMENTS[byte]
                if byte == 0xF7:
                    volume = value
                elif byte == 0xF9:
                    loops.append([at, 0, time])
                elif byte == 0xF8 and loops:
                    loops[-1][1] += 1
                    if not value:
                        turn = loops[-1][2]
                        break
                    if loops[-1][1] < value:
                        at = loops[-1][0]
                    else:
                        loops.pop()
                elif byte == 0xFA:
                    pan = value
                elif byte == 0xFC:
                    instrument = value
                elif byte == 0xFD:
                    bend = (value - 256 if value > 127 else value) * BEND
                elif byte == 0xFE:
                    break
                continue
            if byte >= 0xF0:
                raise ValueError(f"unknown music command {byte:02X}")
            if byte == 0:
                length = data[at]
                at += 1
            elif 0 < byte < 0x80:
                length, gate, velocity = data[at : at + 3]
                at += 3
            if byte & 0x7F:
                pitch, held = byte & 0x7F, notes[-1] if notes else None
                # a note held past its end goes on in the next one, if that is the same note: ties and slides
                if held and tied and held[2] == pitch and held[4] == instrument != DRUMS and held[0] + held[1] > time:
                    held[1] = time - held[0] + gate
                    held[6] += ((time - held[0], bend),)
                else:
                    notes.append([time, gate, pitch, velocity * volume / 127 / 127, instrument, pan, ((0, bend),)])
                tied = gate > length > 0
            else:
                tied = False
            time += length
        later = time
        for i in range(len(notes) - 1, -1, -1):  # notes that start together are one chord
            if i + 1 < len(notes) and notes[i + 1][0] > notes[i][0]:
                later = notes[i + 1][0]
            notes[i].append(max(later - notes[i][0], notes[i][1]))
        return notes, time if turn is None else turn, time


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


def play_sample(
    sample, speed: float, count: int, fade: float = 1.0, bends=((0, 1.0),), held: int | None = None
) -> list[float]:
    """`count` samples at our rate, played at `speed` times 32 kHz, fading by `fade` per second, and by TAIL once it
    has been `held` that many samples. bends: (from which of our samples, change of speed)."""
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
                break
            a, b, c, d = SMOOTHING[int((place - whole) * 256)]
            out.append(data[whole - 1] * a + data[whole] * b + data[whole + 1] * c + data[whole + 2] * d)
            place += pace
    count = len(out)
    if fade < 1 or held is not None:
        size = RATE // 100
        for start in range(0, count, size):
            level = fade ** (start / RATE)
            if held is not None and start > held:
                level *= TAIL ** ((start - held) / RATE)
            out[start : start + size] = [value * level for value in out[start : start + size]]
    ending = min(count, int(RELEASE * RATE))
    for i in range(ending):
        out[count - 1 - i] *= i / ending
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


def tick_seconds(tempo: int) -> float:
    return TIMER * 60 // (tempo * TICKS) / TIMER * QUICKER


def render(data: bytes, number: int) -> tuple[bytes, int]:
    """The song once through, as 16-bit stereo, and the byte it repeats from."""
    song, samples = Song(data, number), load_samples(data)
    per_tick = tick_seconds(song.tempo) * RATE
    total, loop = int(song.end * per_tick), int(song.loop * per_tick)
    if loop == total:
        loop = total = total + RATE // 2  # room for the last notes to ring
    sides = [0.0] * total, [0.0] * total
    voices: dict = {}
    for start, length, note, volume, instrument, pan, bends, room in song.notes:
        if instrument == DRUMS:
            if note not in KIT:
                continue
            slot, semitones, louder = KIT[note]
            speed, bends, held, fade = 2 ** (semitones / 12), ((0, 0.0),), None, SNARE_FADE if note in SNARES else DRUM_FADE
        else:
            slot, speed = instrument, 2 ** ((note - TUNING.get(instrument, 72)) / 12)
            louder = LEVELS.get(instrument, 0)
            held, fade = int(length * per_tick), FADES.get(instrument, FADE_PER_SECOND)
        count = min(int(room * per_tick), (held or 0) + LONGEST)
        if slot not in samples or count <= 0:
            continue
        key = slot, speed, count, bends, held
        if key not in voices:
            voices[key] = play_sample(
                samples[slot], speed, count, fade,
                [(int(tick * per_tick), 2 ** (bend / 12)) for tick, bend in bends], held,
            )
        voice, begin = voices[key], int(start * per_tick)
        for side, share in zip(sides, (min(1, (127 - pan) / 64), min(1, pan / 64))):
            level = volume * share * 10 ** (louder / 20)
            part = [value * level for value in voice]
            fits = part[: total - begin]
            side[begin : begin + len(fits)] = map(add, side[begin : begin + len(fits)], fits)
            rest = part[total - begin : total - begin + total - loop] if total > loop else []  # rings on
            side[loop : loop + len(rest)] = map(add, side[loop : loop + len(rest)], rest)
    sides = [_echo(side, loop) for side in sides]
    peak = max(max(map(abs, side), default=0) for side in sides) or 1
    out = array("h", bytes(total * 4))
    for offset, side in enumerate(sides):
        out[offset::2] = array("h", [int(value * 32000 / peak) for value in side])
    return out.tobytes(), loop * 4


def song_file(folder: Path, number: int) -> Path:
    return folder / f"song_{number:02}_v{VERSION}.wav"


def save_song(data: bytes, number: int, folder: Path) -> Path:
    """Save as a WAV; the repeat point goes in a small file beside it."""
    folder.mkdir(parents=True, exist_ok=True)
    sound, loop = render(data, number)
    path = song_file(folder, number)
    temporary = path.with_suffix(".part")
    with wave.open(str(temporary), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(sound)
    path.with_suffix(".loop").write_text(str(loop))
    temporary.replace(path)
    return path


class Player:
    """Plays what a scene asks for. Songs are made once, in another process, and kept in `folder`."""

    def __init__(self, rom, folder: Path) -> None:
        import pygame

        self.pygame, self.rom_path, self.folder = pygame, rom.path, folder
        self.on, self.song, self.maker, self.muted = False, None, None, False
        self.repeat = None
        self.failed: set[int] = set()
        try:
            pygame.mixer.init(RATE, -16, 2, 512)
        except pygame.error:
            return  # no sound device: play silently
        self.on = True
        pygame.mixer.set_reserved(1)
        self.music = pygame.mixer.Channel(0)
        samples = load_samples(rom.data)
        self.effects = {name: self._effect(samples, *how) for name, how in EFFECTS.items()}
        notes: list[float] = []
        for note, frames in PICKUP:
            speed = 2 ** ((note - TUNING[PICKUP_SLOT]) / 12)
            notes += play_sample(samples[PICKUP_SLOT], speed, int(frames / 60 * RATE))
        self.effects["pickup"] = self._sound(notes, 0.35)

    def _effect(self, samples, slot: int, speed: float, loudness: float, seconds: float | None):
        if seconds is None:
            sample, seconds = (samples[slot][0], None), len(samples[slot][0]) / SAMPLE_RATE / speed
            return self._sound(play_sample(sample, speed, int(seconds * RATE)), loudness)
        count = int(seconds * RATE)
        voice = play_sample(samples[slot], speed, count)
        return self._sound([value * (1 - i / count) for i, value in enumerate(voice)], loudness)

    def _sound(self, voice: list[float], loudness: float):
        peak = max(map(abs, voice), default=1) or 1
        sound = array("h", bytes(len(voice) * 4))
        sound[0::2] = sound[1::2] = array("h", [int(value * 32000 * loudness / peak) for value in voice])
        return self.pygame.mixer.Sound(buffer=sound.tobytes())

    def mute(self) -> None:
        self.muted = not self.muted
        if self.on:
            self.music.set_volume(0 if self.muted else LOUDNESS)

    def update(self, song: int | None, sounds: list[str]) -> None:
        """Call once per game frame."""
        if not self.on:
            return
        for name in set(sounds):
            if not self.muted:
                self.effects[name].play()
        if song != self.song:
            self.song, self.repeat = song, None
            self.music.stop()
        if song is None:
            return
        if self.repeat is None:
            if song_file(self.folder, song).exists():
                self._start(song)
            else:
                self._make(song)
        elif self.repeat and self.music.get_queue() is None:
            self.music.queue(self.repeat)

    def _start(self, song: int) -> None:
        path = song_file(self.folder, song)
        with wave.open(str(path)) as file:
            sound = file.readframes(file.getnframes())
        loop = int(path.with_suffix(".loop").read_text())
        whole = self.pygame.mixer.Sound(buffer=sound)
        self.repeat = self.pygame.mixer.Sound(buffer=sound[loop:]) if loop < len(sound) else False
        self.music.play(whole)
        self.music.set_volume(0 if self.muted else LOUDNESS)

    def _make(self, song: int) -> None:
        if self.maker is not None:
            number, process = self.maker
            if process.poll() is None:
                return
            if process.returncode:
                self.failed.add(number)
            self.maker = None
        elif song not in self.failed and self.rom_path:
            command = [sys.executable, "-m", "shubibinman.sound", str(self.rom_path.resolve()), str(self.folder), str(song)]
            hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self.maker = song, subprocess.Popen(command, cwd=Path(__file__).parents[1], creationflags=hidden)

    def close(self) -> None:
        if self.maker is not None and self.maker[1].poll() is None:
            self.maker[1].terminate()
        if self.on:
            self.pygame.mixer.quit()


if __name__ == "__main__":
    from .rom import load

    save_song(load(Path(sys.argv[1])).data, int(sys.argv[3]), Path(sys.argv[2]))
