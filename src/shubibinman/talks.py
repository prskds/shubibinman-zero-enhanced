"""What the characters say to each other. The scripts, the lettering and the portraits are read from the ROM at run time;
the original text is not in this program, only our own English for it (english.py). How a script is built is described in
docs/findings.md, "Talks".
"""
from __future__ import annotations

import struct
import textwrap
from dataclasses import dataclass, replace

import pygame

from .english import TALKS
from .text import TextPainter
from .tiles import decode_palette, decode_tile

BANK, FONT_BANK, COLOR_BANK = 0xB0000, 0xC0000, 0x10000
FONT = 0xCAEF0  # pairs of a character and where its picture is, counted from here
LETTER, COLUMNS, LINES = 16, 13, 2
ENGLISH_COLUMNS, ENGLISH_LINES, ENGLISH_STEP = 30, 3, 11
FACE = 32
BOTH_HEROES = 3  # what the scripts ask for to see who is there: 1 Raita, 2 Azuki, 3 both
WHO_IS_THERE = 0x7FEF4E
END, NEW_LINE, CLEAR, PLACE = 0x8196, 0x5C6E, 0x5C6C, 0x5C63
MOST_STEPS, MOST_VISITS = 6000, 40
ASKS_TO_SKIP = 0xCC5ADC
PLAYS_SONG = 0x81D5  # counted from 1 there


class Language:
    english = True


language = Language()  # T changes it at any time


@dataclass(frozen=True)
class Say:
    """One text in the window. `face` is where the portrait is described, None before the first."""

    face: int | None
    lines: tuple[tuple[int, ...], ...]  # characters
    pause: int  # frames to wait afterwards
    speed: int  # frames for each character
    at: int = 0  # where the text is, which is what the English goes by
    song: int | None = None  # what plays meanwhile; None: no change so far

    def shown_lines(self) -> tuple:
        """The lines in the chosen language: strings in English, tuples of characters in Japanese."""
        if language.english and self.at in TALKS:
            return tuple(textwrap.wrap(TALKS[self.at], ENGLISH_COLUMNS))
        return self.lines

    def frames(self) -> int:
        """How long it takes to appear; both languages take about as long."""
        english = self.shown_lines() is not self.lines
        return sum(map(len, self.shown_lines())) * self.each(english)

    def each(self, english: bool) -> int:
        return max(1, self.speed // 2 if english else self.speed)


class Script:
    """Follows one script from beginning to end and keeps what is said. Its other commands move the characters about; that is
    left out, so whatever such a command would report is taken to be: done."""

    LENGTHS = {
        0x06F0: 5, 0x0D20: 4, 0x0D32: 4, 0x0D62: 2, 0x077D: 4, 0x0DBB: 12, 0x0E6A: 16, 0x100E: 7, 0x1033: 7, 0x105A: 7, 0x1082: 11, 0x10AA: 7,
        0x10D7: 4, 0x10F3: 4, 0x110F: 4, 0x112B: 4, 0x1147: 4, 0x1163: 4, 0x117F: 4, 0x119B: 4, 0x1243: 8, 0x1262: 8, 0x1281: 8,
        0x12A0: 8, 0x12BF: 8, 0x0ADD: 4, 0x0AC1: 4, 0x086E: 2, 0x07E1: 4, 0x074E: 2, 0x082A: 2, 0x084C: 2, 0x0772: 2, 0x0DA7: 2, 0x0D93: 2,
    }

    def __init__(self, data: bytes, start: int, heroes: int = BOTH_HEROES) -> None:
        self.data = data
        self.said: list[Say] = []
        self.finished = False
        self._run(start, heroes)

    def _word(self, at: int) -> int:
        return struct.unpack_from("<H", self.data, BANK + at)[0]

    def _run(self, at: int, heroes: int) -> None:
        memory = {WHO_IS_THERE: heroes}
        numbers, back, visits = [0, 0, 0, 0], [], {}
        face, speed, song = None, 4, None
        for _ in range(MOST_STEPS):
            command = self._word(at)
            if command == 0x073A:
                self.finished = True
                return
            if command not in self.LENGTHS:
                return
            after = at + self.LENGTHS[command]
            visits[at] = visits.get(at, 0) + 1
            stuck = visits[at] > MOST_VISITS  # waiting for something that only happens in the original: go on
            if command == 0x0D20:
                after = self._word(at + 2)
            elif command == 0x0D32:
                back.append(after)
                after = self._word(at + 2)
            elif command == 0x0D62:
                if not back:
                    return
                after = back.pop()
            elif command == 0x077D and self.said:
                last = self.said[-1]
                self.said[-1] = replace(last, pause=last.pause + self._word(at + 2))
            elif command == 0x0DBB:
                if at == PLAYS_SONG:
                    song = numbers[0] - 1
                numbers[0] = 0
            elif command == 0x0E6A:
                skipping = self._where(at + 2) == ASKS_TO_SKIP  # has anybody pressed a button to leave the scene out?
                after = self._word(at + (14 if stuck != skipping else 12))
            elif command in (0x100E, 0x1033):
                where, value = self._where(at + 4), self._word(at + 2)
                memory[where] = value if command == 0x100E else memory.get(where, 0) + value & 0xFFFF
            elif command == 0x1082:
                same = memory.get(self._where(at + 8), 0) == self._word(at + 2)
                after = self._word(at + (4 if same != stuck else 6))
            elif command == 0x10AA:
                after = self._choose(self._word(at + 2), memory.get(self._where(at + 4), 0)) or after
            elif command in (0x10D7, 0x10F3, 0x110F, 0x112B):
                numbers[(0x10D7, 0x10F3, 0x110F, 0x112B).index(command)] = self._word(at + 2)
            elif command in (0x1147, 0x1163, 0x117F, 0x119B):
                which = (0x1147, 0x1163, 0x117F, 0x119B).index(command)
                numbers[which] = numbers[which] + self._word(at + 2) & 0xFFFF
            elif command in (0x1243, 0x1262, 0x1281, 0x12A0):
                same = numbers[(0x1243, 0x1262, 0x1281, 0x12A0).index(command)] == self._word(at + 2)
                after = self._word(at + (4 if same != stuck else 6))
            elif command == 0x12BF:  # waits for an actor to finish
                after = self._word(at + 6)
            elif command == 0x07E1:
                face = self._word(at + 2)
            elif command == 0x0772:
                face = None
            elif command == 0x0AC1:
                speed = self._word(at + 2)
            elif command == 0x0ADD:
                self.said.append(Say(face, self._text(self._word(at + 2)), 0, speed, self._word(at + 2), song))
            at = after

    def _where(self, at: int) -> int:
        return int.from_bytes(self.data[BANK + at : BANK + at + 3], "little")

    def _choose(self, table: int, value: int) -> int | None:
        for at in range(table, table + 32, 4):
            found = self._word(at)
            if found == value:
                return self._word(at + 2)
            if found >= 0x8000:  # for everything else
                return self._word(at + 2)
        return None

    def _text(self, at: int) -> tuple[tuple[int, ...], ...]:
        lines: list[list[int]] = [[]]
        for _ in range(200):
            code = int.from_bytes(self.data[BANK + at : BANK + at + 2], "big")
            at += 2
            if code == END:
                break
            if code == NEW_LINE:
                lines.append([])
            elif code == CLEAR:
                lines = [[]]
            elif code == PLACE:
                at += 2
            else:
                lines[-1].append(code)
        return tuple(tuple(line) for line in lines)


# Which script belongs where; found through the code that starts each one (ROM 0x26B7A-0x27180) and the map it loads.
BEFORE = {  # a boss, or whatever else the area begins with
    "boss": 0x9C42, "great hall": 0xA1D5, "octopus": 0xA3AB, "roof": 0xA792, "lava cave": 0xA94C, "pit head": 0xAA33,
    "big top": 0xAC77, "gallery": 0xB1F8, "machine room": 0xB864, "stage": 0xC27C, "last duel": 0xC486, "reactor": 0xC9F6,
}
AFTER = {
    "boss": 0x9D41, "great hall": 0xA2FA, "octopus": 0xA4C7, "roof": 0xA8AC, "pit head": 0xAB8A, "big top": 0xAE2B,
    "gallery": 0xB340, "machine room": 0xB91A, "stage": 0xC322, "last duel": 0xC593, "reactor": 0xCBA8,
}
LABORATORY, HARBOUR, HIDEOUT, CORRIDOR, DECK = 189, 124, 138, 146, 103  # maps
VIEWS = {LABORATORY: (0, 210), HARBOUR: (0, 200), HIDEOUT: (100, 180), CORRIDOR: (0, 170), DECK: (1100, 150)}  # which part of those maps is seen: left, top
BETWEEN = {  # on the way to an area, somewhere else: script, map
    "museum": ((0x9E76, LABORATORY),), "forest": ((0xA550, LABORATORY),),
    "palace": ((0xAE82, LABORATORY), (0xAF5B, HARBOUR)), "machine room": ((0xB39A, HIDEOUT),), "hull": ((0xC05F, HARBOUR),),
    "reactor": ((0xC70A, CORRIDOR),), "iron face": ((0xCD59, DECK),),
}
AT_THE_END = 0xD086  # in the ending


class TalkPainter:
    """The window. Where it stands and how it is framed is ours, to suit the wide view."""

    HEIGHT, MARGIN = FACE + 12, 6
    WIDTH = FACE + max(COLUMNS * LETTER, ENGLISH_COLUMNS * 8) + 20
    BACK, FRAME = (16, 16, 56), (232, 232, 248)
    COLORS = ((0, 0, 0), (96, 96, 144), (176, 176, 216), (255, 255, 255))

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.text = TextPainter(data)
        self._letters: dict = {}
        self._faces: dict = {}
        self._places: dict[int, int] = {}
        at = FONT
        while (code := struct.unpack_from("<H", data, at)[0]) < 0x8000:
            self._places[code] = FONT + struct.unpack_from("<H", data, at + 2)[0]
            at += 4

    def _picture(self, at: int, across: int, size: int, bits: int, colors) -> pygame.Surface:
        picture = pygame.Surface((across * 8, across * 8), pygame.SRCALPHA)
        for tile in range(across * across):
            for i, color in enumerate(decode_tile(self.data, at + tile * size, bits)):
                if color:
                    picture.set_at((tile % across * 8 + i % 8, tile // across * 8 + i // 8), colors[color])
        return picture

    def letter(self, code: int) -> pygame.Surface | None:
        place = self._places.get(code & 0x7FFF)
        if place is None:
            return None
        if code not in self._letters:
            self._letters[code] = self._picture(place, 2, 16, 2, self.COLORS)
        return self._letters[code]

    def face(self, at: int) -> pygame.Surface:
        if at not in self._faces:
            tiles, _, colors = struct.unpack_from("<HBH", self.data, BANK + at)
            self._faces[at] = self._picture(FONT_BANK + tiles, 4, 32, 4, decode_palette(self.data, COLOR_BANK + colors))
        return self._faces[at]

    def draw(self, screen, say: Say, shown: int, top: int = 40) -> None:
        left = (screen.get_width() - self.WIDTH) // 2
        screen.fill(self.FRAME, (left, top, self.WIDTH, self.HEIGHT))
        screen.fill(self.BACK, (left + 1, top + 1, self.WIDTH - 2, self.HEIGHT - 2))
        if say.face is not None:
            screen.blit(self.face(say.face), (left + self.MARGIN, top + self.MARGIN))
        for row, line in enumerate(say.shown_lines()):
            if isinstance(line, str):
                place = left + self.MARGIN + FACE + 8, top + self.MARGIN + 1 + row * ENGLISH_STEP
                self.text.write(screen, line[:max(0, shown)], *place)
                shown -= len(line)
                continue
            for column, code in enumerate(line[:max(0, shown)]):
                letter = self.letter(code)
                if letter:
                    screen.blit(letter, (left + self.MARGIN + FACE + 8 + column * LETTER, top + self.MARGIN + row * LETTER))
            shown -= len(line)


class Talk:
    """One talk on the screen. A or jump hurries it along, Enter leaves it out."""

    SHORTEST, LONGEST = 40, 120  # frames a text stays when all of it is there; the original goes on after 15 to 460

    def __init__(self, data: bytes, start: int, place: int | None = None, heroes: int = BOTH_HEROES) -> None:
        self.said = Script(data, start, heroes).said
        self.place = place  # the map it happens on, if not the present one
        self.number, self.time = 0, 0

    @property
    def done(self) -> bool:
        return self.number >= len(self.said)

    @property
    def say(self) -> Say:
        return self.said[self.number]

    @property
    def song(self) -> int | None:
        return self.said[min(self.number, len(self.said) - 1)].song if self.said else None

    @property
    def shown(self) -> int:
        """How many characters are there so far."""
        return self.time // self.say.each(self.say.shown_lines() is not self.say.lines)

    def update(self, pressed) -> None:
        if self.done:
            return
        if "start" in pressed:
            self.number = len(self.said)
            return
        self.time += 1
        whole = self.say.frames()
        hurry = bool({"A", "B", "Y"} & set(pressed))
        if self.time < whole:
            if hurry:
                self.time = whole
        elif hurry or self.time >= whole + max(self.SHORTEST, min(self.LONGEST, self.say.pause)):
            self.number, self.time = self.number + 1, 0
