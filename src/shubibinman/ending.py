"""The ending: home again by the harbour, the staff roll in the street where it all began, and the ranking.

The order, places and times are from the longplay in docs/findings.md, 2478-2646 s. The names are
the ones the original shows, read from the video and written in our letters, family name first.
"""
from __future__ import annotations

import pygame

from .app import SCREEN
from .blocks import read_block
from .cave import Painter
from .effects import EffectPainter
from .hero import AZUKI, RAITA
from .rom import Rom
from .sprites import (
    BOSS_PALETTE, DOCTOR, ENEMY_PALETTES, GALKO, HERO_PALETTE, NINJA, RABBIT, ROBOT, ROBOT_PALETTE,
)
from .stages import LayerRenderer, layer_infos, load_layer
from .talks import AT_THE_END, Talk, TalkPainter, language
from .text import GOLD, MISSING, PLACE_TILES, WHITE, TextPainter
from .tiles import decode_palette

FPS = 60.0988
WIDTH, HEIGHT = SCREEN
HARBOUR, NIGHT, STREET, CITY = 124, 147, 122, 127  # maps
NIGHT_TOP, CITY_TOP = 104, 112  # rows of those pictures at the top of the screen
FLOOR, TOP = 384, 208
SHIP_BLOCK, SHIP_PALETTE = 37, 0x2AA5A
HARBOUR_END, ROLL_START, ROLL_END = 38.0, 41.0, 168.0  # seconds from the start; the talk made it longer
HARBOUR_SONG, ROLL_SONG = 15, 16
BLUE = ((8, 57, 90), (60, 170, 210), (150, 240, 255))
PINK = ((90, 20, 50), (230, 110, 160), (255, 190, 220))
FADE = 0.4
TALK_FROM = 10.7  # when both have landed
# until this many texts are over, the scene waits at this moment: before Kagemaru comes, before he leaves, before the balloon
WAITS = ((4, 12.9), (9, 23.9), (11, 30.9), (12, 33.9))
# with one hero alone nobody else comes: Raita leaves and the professor has the last word; from Azuki the professor sneaks away
RAITA_WAITS, AZUKI_WAITS = ((9, 30.9), (10, 33.9)), ((6, 23.9), (10, 33.9))
RANKING, RANKS = 0x29135, 90  # ROM: decimal, four bytes each, lowest digits first
TABLE_START, TABLE_END, CLIMB_FRAMES, TABLE_ROWS = 171.0, 186.0, 4, 8  # the climb: 23 places in about 1.5 s
GRAY = ((40, 40, 40), (100, 100, 100), (150, 150, 150))
# the glow behind the city: height on the screen, colour
DUSK = ((0, (0, 0, 8)), (24, (0, 1, 16)), (54, (2, 3, 34)), (72, (47, 6, 46)), (96, (115, 13, 59)), (224, (160, 20, 66)))

# from, to, lines of (height, text, colors); spelled as in the original
CARDS = (
    (43.5, 51.0, ((64, "KAIZOU TYOUJIN SHUBIBINMAN ZERO", WHITE), (96, "STAFF", BLUE))),
    (51.5, 56.0, ((72, "DIRECTOR", BLUE), (96, "JINGUU TAKAYUKI", WHITE))),
    (56.5, 61.5, ((72, "GAME DESIGN", BLUE), (96, "KAWAKAMI NAOYA", WHITE))),
    (66.0, 70.5, ((72, "CHARACTER DESIGN", BLUE), (96, "SEKI TOMOMI", WHITE))),
    (71.0, 76.0, ((56, "PROGRAMER", BLUE), (80, "KAWAKAMI NAOYA", WHITE), (96, "TSUDA HIROFUMI", WHITE),
                  (112, "JINGUU TAKAYUKI", WHITE))),
    (80.0, 86.0, ((56, "GRAPHIC DESIGN", BLUE), (80, "SEKI TOMOMI", WHITE), (96, "JINGUU TAKAYUKI", WHITE),
                  (112, "TAZAKI MASAKO", WHITE), (128, "SUZUKI MASAYUKI", WHITE), (144, "SAITOU TAKAHIDE", WHITE))),
    (91.0, 96.5, ((56, "MUSIC STAFF  -TWO FIVE-", PINK), (80, "SOUND PRODUCER", BLUE), (96, "MIZOGUCHI ISAO", WHITE),
                  (120, "COMPOSER", BLUE), (136, "KOYANO KENICHI", WHITE), (152, "MIKAMI NAOKO", WHITE))),
    (97.0, 101.0, ((56, "MUSIC STAFF  -TWO FIVE-", PINK), (80, "SUPERVISOR", BLUE), (96, "IWADARE NORIYUKI", WHITE),
                   (120, "OPERATOR/SOUND EFFECT", BLUE), (136, "KASAHARA SANAE", WHITE))),
    (105.0, 111.5, ((56, "CAST (CHARACTER VOICE)", PINK), (76, "OKIAYU RYOUTAROU", WHITE), (84, "AS RAITA", BLUE),
                    (100, "KASAHARA RUMI", WHITE), (108, "AS AZUKI", BLUE), (124, "YOSHIMIZU TAKAHIRO", WHITE),
                    (132, "AS KAGEMARU", BLUE), (140, "AS PROF.JINGUJI", BLUE), (156, "TAKAGI MASAKO", WHITE),
                    (164, "AS COMMANDER GALKO", BLUE))),
    (112.0, 116.5, ((72, "TITLE NAMING", BLUE), (96, "ISHIWATA HIROSHI", WHITE))),
    (117.0, 122.0, ((56, "PROMOTER", BLUE), (80, "KOMORI TOSHIYUKI", WHITE), (96, "TERADA KOUICHIROU", WHITE),
                    (112, "YAMAGUCHI TAKESHI", WHITE), (128, "SATOU HIROAKI", WHITE))),
    (124.5, 129.0, ((56, "MANUAL/PACKAGE", BLUE), (80, "IWAMOTO NORIHIKO", WHITE), (96, "NANBA TAKESHI -ADVENT-", WHITE),
                    (112, "OOGAWA YOSHIYASU -ADVENT-", WHITE))),
    (132.0, 137.0, ((56, "SPECIAL THANKS", BLUE), (80, "ISHIZUKA AKIRA", WHITE), (96, "TAKARA NOBUYASU", WHITE),
                    (112, "MATSUZAWA TAKAHIRO", WHITE), (128, "MATSUMOTO MASAO", WHITE), (144, "HIDA TAIJI", WHITE),
                    (160, "YAMANAKA YOUKO", WHITE))),
    (138.0, 144.0, ((56, "SPECIAL THANKS", BLUE), (80, "KETSU KAIROU", WHITE), (96, "KATSUSAN", WHITE),
                    (112, "IWASAKI-CHAN", WHITE))),
    (145.5, 149.5, ((72, "PRODUCER", BLUE), (96, "YABUSAKI HISAYA", WHITE))),
    (150.5, 154.5, ((72, "EXECUTIVE PRODUCER", BLUE), (96, "SHIBUYA MICHIO", WHITE))),
    (157.0, 999.0, ((56, "THANK YOU FOR PLAYING TO THE END", WHITE),)),
    (158.0, 999.0, ((96, "THE  END", GOLD),)),
    (159.5, 999.0, ((152, "COPYRIGHT (C)1994 NCS CORP.", WHITE),)),
)

# who, from, to, x at the start, x at the end, frames, frames a second, height above the ground at the top of a hop.
# What they do during the roll is seen in the video a moment at a time; what lies between is ours.
HARBOUR_CAST = (
    ("doctor", 0.0, 38.0, 108, 108, (5,), 1, 0),
    ("azuki", 9.0, 10.4, 400, 262, "fall", 1, 70), ("raita", 9.2, 10.6, 430, 298, "fall", 1, 70),
    ("azuki", 10.4, 34.0, 262, 262, "stand", 1, 0), ("raita", 10.6, 34.0, 298, 298, "stand", 1, 0),
    ("kage", 13.0, 14.6, -20, 60, (3, 4, 5, 4), 12, 0), ("kage", 14.6, 24.0, 60, 60, (0,), 1, 0),
    ("kage", 24.0, 25.6, 60, -30, (3, 4, 5, 4), 12, 0),
    ("azuki", 34.0, 38.0, 262, 262, "lie", 1, 0), ("raita", 34.0, 38.0, 298, 298, "lie", 1, 0),
)
RAITA_CAST = (
    ("doctor", 0.0, 38.0, 108, 108, (5,), 1, 0), ("raita", 9.2, 10.6, 430, 298, "fall", 1, 70),
    ("raita", 10.6, 31.0, 298, 298, "stand", 1, 0), ("raita", 31.0, 32.4, 298, 440, "run", 1, 0),
)
AZUKI_CAST = (
    ("doctor", 0.0, 24.0, 108, 108, (5,), 1, 0), ("doctor", 24.0, 27.0, 108, -40, (0, 1, 2, 1), 8, 0),
    ("azuki", 9.0, 10.4, 400, 262, "fall", 1, 70), ("azuki", 10.4, 38.0, 262, 262, "stand", 1, 0),
)
ROLL_CAST = (
    ("raita", 41.0, 56.0, 116, 116, "stand", 1, 0), ("azuki", 41.0, 56.0, 278, 278, "stand", 1, 0),
    ("raita", 56.0, 58.0, 116, -40, "run", 1, 0), ("azuki", 56.0, 58.0, 278, 440, "run", 1, 0),
    ("acrobat", 60.5, 64.0, 440, 250, (17, 18, 19, 20), 12, 0), ("acrobat", 64.0, 69.5, 250, 250, (12, 10), 2, 0),
    ("acrobat", 69.5, 72.0, 250, 440, (17, 18, 19, 20), 12, 0),
    ("kage", 70.0, 71.4, -30, 120, (3, 4, 5, 4), 12, 0), ("kage", 71.4, 77.0, 120, 120, (0,), 1, 0),
    ("kage", 77.0, 78.4, 120, 120, (7,), 1, 130), ("kage", 78.4, 79.6, 120, -40, (3, 4, 5, 4), 12, 0),
    ("azuki", 75.5, 79.5, 440, 178, "run", 1, 0), ("azuki", 79.5, 86.5, 178, 178, "stand", 1, 0),
    ("raita", 86.0, 87.8, -30, 150, "run", 1, 0), ("azuki", 86.5, 90.0, 178, 178, "stand", 1, 0),
    ("raita", 87.8, 90.0, 150, 150, "stand", 1, 0),
    ("raita", 90.0, 104.0, 150, 150, "lie", 1, 0), ("azuki", 90.0, 101.0, 178, 178, "stand", 1, 0),
    ("azuki", 101.0, 103.6, 178, 440, "run", 1, 0),
    ("galko", 101.5, 104.0, -20, 124, (9, 10, 11, 12), 8, 0), ("galko", 104.0, 111.0, 124, 124, (1, 2), 2, 0),
    ("galko", 111.0, 114.0, 124, -40, (9, 10, 11, 12), 8, 0), ("raita", 104.0, 106.0, 150, 150, "stand", 1, 0),
    ("raita", 106.0, 108.5, 150, 440, "run", 1, 0),
    ("doctor", 113.5, 121.5, 440, -40, (0, 1, 2, 1), 8, 0),
    ("raita", 122.0, 124.0, -30, 184, "run", 1, 0), ("azuki", 122.0, 124.0, 440, 212, "run", 1, 0),
    ("raita", 124.0, 129.0, 184, 184, "stand", 1, 0), ("azuki", 124.0, 129.0, 212, 212, "stand", 1, 0),
    ("robot", 127.0, 129.4, -30, 184, (3, 2, 3, 4), 8, 0), ("robot2", 127.0, 129.4, 440, 212, (3, 2, 3, 4), 8, 0),
    ("raita", 129.0, 130.6, 184, 184, "fall", 1, 80), ("azuki", 129.0, 130.6, 212, 212, "fall", 1, 80),
    ("robot", 129.4, 130.2, 184, 184, (0,), 1, 0), ("robot2", 129.4, 130.2, 212, 212, (0,), 1, 0),
    ("robot", 130.2, 131.8, 184, 60, (8,), 1, 0), ("robot2", 130.2, 131.8, 212, 340, (8,), 1, 0),
    ("raita", 130.6, 145.0, 184, 184, "stand", 1, 0), ("azuki", 130.6, 145.0, 212, 212, "stand", 1, 0),
    ("raita", 145.0, 147.6, 184, 450, "run", 1, 0), ("azuki", 145.0, 147.3, 212, 450, "run", 1, 0),
    ("robot", 152.5, 155.5, -30, 126, (3, 2, 3, 4), 8, 0), ("robot2", 152.5, 155.5, 440, 274, (3, 2, 3, 4), 8, 0),
    ("robot", 155.5, 999.0, 126, 126, (0, 9), 2, 0), ("robot2", 155.5, 999.0, 274, 274, (0, 9), 2, 0),
)
SETS = {
    "raita": (RAITA.sprites, HERO_PALETTE), "azuki": (AZUKI.sprites, HERO_PALETTE), "kage": (NINJA, 0x0C58CB),
    "galko": (GALKO, BOSS_PALETTE), "doctor": (DOCTOR, ENEMY_PALETTES[DOCTOR.name]), "robot": (ROBOT, ROBOT_PALETTE),
    "robot2": (ROBOT, ROBOT_PALETTE), "acrobat": (RABBIT, 0x29DFB),
}


def ranking(data: bytes) -> list[int]:
    """The scores to beat, best first."""
    return [int(data[at : at + 4][::-1].hex()) for at in range(RANKING, RANKING + RANKS * 4, 4)]


class EndingScene:
    """`done` once it is over, or when somebody presses a button after THE END (or Start before)."""

    def __init__(self, rom: Rom, scores: tuple[int | None, int | None] = (0, 0)) -> None:
        self.data = data = rom.data
        self.scores = scores
        self.frames = 0
        self.done = False
        self.sounds: list[str] = []
        self.previous: frozenset[str] = frozenset({"start"})
        maps = {info.map: info for _, info in layer_infos(data)}
        self.harbour, self.night, self.street, self.city = (
            LayerRenderer(load_layer(data, maps[number])) for number in (HARBOUR, NIGHT, STREET, CITY)
        )
        self.text = TextPainter(data)
        ship, colors = read_block(data, SHIP_BLOCK), decode_palette(data, SHIP_PALETTE)
        self.ship = EffectPainter._picture(ship, colors, 0x00, 10, 4)
        self.ship.fill((0, 0, 0, 0), (64, 16, 16, 16))  # a part of the next picture
        self.balloon = EffectPainter._picture(ship, colors, 0x49, 3, 4)
        self.rider = EffectPainter._picture(ship, colors, 0x4C, 2, 3)
        self._cache: dict = {}
        self.players = [number for number, score in enumerate(scores) if score is not None]
        self.waits, self.cast = (WAITS, HARBOUR_CAST) if len(self.players) > 1 else \
            ((RAITA_WAITS, RAITA_CAST), (AZUKI_WAITS, AZUKI_CAST))[self.players[0]]
        self.talk = Talk(data, AT_THE_END, heroes=sum(number + 1 for number in self.players))
        self.window = TalkPainter(data)
        self.ranking = ranking(data)

    @property
    def time(self) -> float:
        return self.frames / FPS

    @property
    def song(self) -> int | None:
        if self.time < HARBOUR_END:
            return HARBOUR_SONG
        return ROLL_SONG if self.time >= ROLL_START else None

    def update(self, held: frozenset[str]) -> None:
        self.sounds = []
        pressed, self.previous = held - self.previous, held
        talking = self.time >= TALK_FROM and not self.talk.done
        if talking:
            self.talk.update(pressed)
        if not any(self.talk.number < count and self.time >= moment for count, moment in self.waits):
            self.frames += 1
        if self.time >= TABLE_START:
            self.done = bool(pressed) or self.time > TABLE_END
        elif not talking and ("start" in pressed or pressed and self.time > ROLL_END - 8):
            self.frames = int(TABLE_START * FPS) + 1

    def _figure(self, who: str, frame: int, turned: bool):
        key = who, frame, turned
        if key not in self._cache:
            sprites, palette = SETS[who]
            picture, (x, y) = Painter.set_picture(self.data, sprites, frame, decode_palette(self.data, palette))
            if turned:
                picture, x = pygame.transform.flip(picture, True, False), picture.get_width() - x
            self._cache[key] = picture, x, y
        return self._cache[key]

    def _frame(self, who: str, frames, rate: int, since: float) -> int:
        moves = {"raita": RAITA, "azuki": AZUKI}.get(who)
        if isinstance(frames, str):
            if frames == "run":
                return moves.run[int(since * 10) % len(moves.run)]
            return {"stand": moves.stand, "lie": moves.lying, "fall": moves.jump}[frames]
        return frames[int(since * rate) % len(frames)]

    def _draw_cast(self, screen: pygame.Surface, cast) -> None:
        for who, begin, end, x0, x1, frames, rate, hop in cast:
            if not begin <= self.time < end:
                continue
            part = (self.time - begin) / (end - begin)
            up = hop * (1 - (2 * part - 1) ** 2) if hop else 0
            left = x1 < x0 if x0 != x1 else x0 > WIDTH // 2
            picture, x, y = self._figure(who, self._frame(who, frames, rate, self.time - begin), left)
            screen.blit(picture, (int(x0 + (x1 - x0) * part) - x, int(FLOOR - TOP - up) - y))

    def draw(self, screen: pygame.Surface) -> None:
        screen.fill((0, 0, 0))
        time = self.time
        if time < HARBOUR_END:
            self._draw_dusk(screen)
            self.night.draw(screen, 0, NIGHT_TOP, wrap=True)
            self._draw_ship(screen, time)
            self.harbour.draw(screen, 0, TOP + 8)
            self._draw_cast(screen, self.cast)
            self._shade(screen, min(time, HARBOUR_END - time) / FADE)
            if time >= TALK_FROM and not self.talk.done:
                self.window.draw(screen, self.talk.say, self.talk.shown)
        elif time >= ROLL_START:
            self.city.draw(screen, 40, CITY_TOP, wrap=True)
            self.street.draw(screen, 40, TOP)
            self._draw_cast(screen, ROLL_CAST)
            screen.fill((150, 150, 160), special_flags=pygame.BLEND_RGB_MULT)  # the original turns the light down too
            self._shade(screen, (time - ROLL_START) / FADE)
            if time >= TABLE_START:
                screen.fill((150, 150, 160), special_flags=pygame.BLEND_RGB_MULT)
                self._draw_table(screen, int((time - TABLE_START) * FPS) // CLIMB_FRAMES)
                self._shade(screen, (TABLE_END - time) / FADE)
                return
            for begin, end, lines in CARDS:
                if begin <= time < end:
                    self._draw_card(screen, lines, time - begin, end - time)
            for number, (score, x) in enumerate(zip(self.scores, (30, WIDTH - 62))):
                if score is None:
                    continue
                self.text.write(screen, f"{score:6}", x, 1)

    def _draw_table(self, screen, climbed: int) -> None:
        """One list with both players in it, shown twice; each side scrolls up from the end to its own player."""
        names = sorted([(-score, 0, None) for score in self.ranking] + [(-score, 1, who) for who, score in enumerate(self.scores) if score is not None],
                       key=lambda entry: entry[:2])
        for player, (score, colors) in enumerate(zip(self.scores, (BLUE, PINK))):
            if score is None:
                continue
            left = WIDTH // 2 - 128 + player * 128 + 8 if len(self.players) > 1 else WIDTH // 2 - 52
            mine = self.place(player)
            first = max(1, min(mine - 3, len(names) + 1 - TABLE_ROWS), RANKS - climbed)  # the place in the top row
            self.text.write(screen, f"PLAYER{player + 1}", left + 8, 30, colors)
            for y, words in ((46, f"{score:11}"), (62, "RANK  SCORE")):
                self.text.write(screen, words, left + 8, y)
            for y in (74, 146):
                screen.fill((230, 230, 230), (left, y, 104, 1))
            for row, (points, _, who) in enumerate(names[first - 1 : first - 1 + TABLE_ROWS]):
                shade = GRAY if who is None else (BLUE, PINK)[who]
                self.text.write(screen, f"{first + row:3}{-points:8}", left + 8, 78 + row * 8, shade)
            if language.english:
                self.text.write(screen, "PLACE", left + 8, 150)
            else:
                self.text.tiles_at(screen, PLACE_TILES, left + 16, 150)
            self.text.write(screen, f"{max(mine, first + 1):2}/{RANKS}", left + 56, 150)

    def place(self, player: int) -> int:
        """Where a player stands among all the scores."""
        mine, other = self.scores[player], self.scores[1 - player]
        other = -1 if other is None else other
        return 1 + sum(score >= mine for score in self.ranking) + (other > mine or other == mine and player == 1)

    @staticmethod
    def _draw_dusk(screen: pygame.Surface) -> None:
        for (y0, low), (y1, high) in zip(DUSK, DUSK[1:]):
            for y in range(y0, y1):
                part = (y - y0) / (y1 - y0)
                screen.fill([int(a + (b - a) * part) for a, b in zip(low, high)], (0, y, WIDTH, 1))

    def _draw_ship(self, screen: pygame.Surface, time: float) -> None:
        if time < 7:  # it flies off, smaller and smaller
            size = max(0.15, 1 - time / 8)
            ship = pygame.transform.scale(self.ship, (int(80 * size), int(32 * size)))
            screen.blit(ship, (int(300 - time * 34), int(52 - time * 5)))
        if time > 31 and len(self.players) > 1:
            x, y = 330 - (time - 31) * 8, 70 - (time - 31) * 12
            screen.blit(self.balloon, (int(x), int(y)))
            screen.blit(self.rider, (int(x) - 4, int(y) + 28))

    def _draw_card(self, screen: pygame.Surface, lines, since: float, left: float) -> None:
        shown = int(since * 24)  # it is typed letter by letter, and goes the same way
        for y, text, colors in lines:
            part = text[: min(shown, int(left * 40))]
            shown = max(0, shown - len(text))
            self.text.write(screen, part, (WIDTH - len(text) * 8) // 2, y, colors)

    @staticmethod
    def _shade(screen: pygame.Surface, light: float) -> None:
        if light < 1:
            screen.fill((int(255 * max(0, light)),) * 3, special_flags=pygame.BLEND_RGB_MULT)
