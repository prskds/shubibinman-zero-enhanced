"""The ending: home again by the harbour, the staff roll in the street where it all began, and the ranking.

The order, places and times are from the longplay in docs/findings.md, 2478-2646 s. The names are
the ones the original shows, read from the video and written in our letters, family name first.
"""
from __future__ import annotations

import pygame

from .app import SCREEN
from .rom import Rom
from .stage import StagePainter, between
from .stages import LayerRenderer, layer_infos, load_layer
from .talks import AT_THE_END, BOTH_HEROES, STAFF_ROLL, TalkPainter, language
from .text import GOLD, MISSING, PLACE_TILES, WHITE, TextPainter

FPS = 60.0988
WIDTH, HEIGHT = SCREEN
HARBOUR, STREET = 124, 122  # maps
HARBOUR_END, ROLL_START, ROLL_END = 38.0, 41.0, 168.0  # seconds; the scenes themselves take as long as they take
HARBOUR_SONG, ROLL_SONG = 15, 16
BLUE = ((8, 57, 90), (60, 170, 210), (150, 240, 255))
PINK = ((90, 20, 50), (230, 110, 160), (255, 190, 220))
FADE = 0.4
RANKING, RANKS = 0x29135, 90  # ROM: decimal, four bytes each, lowest digits first
TABLE_START, TABLE_END, CLIMB_FRAMES, TABLE_ROWS = 171.0, 186.0, 4, 8  # the climb: 23 places in about 1.5 s
GRAY = ((40, 40, 40), (100, 100, 100), (150, 150, 150))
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

# The cards appear as the script calls for them, one group at a time; these are the times above at which each group begins.
GROUPS = (43.5, 51.5, 56.5, 66.0, 71.0, 80.0, 91.0, 105.0, 112.0, 117.0, 124.5, 132.0, 145.5, 157.0, 999.0)
LAST_CARD = 14 * 60  # frames the last one stays before the ranking comes


def ranking(data: bytes) -> list[int]:
    """The scores to beat, best first."""
    return [int(data[at : at + 4][::-1].hex()) for at in range(RANKING, RANKING + RANKS * 4, 4)]


class EndingScene:
    """`done` once it is over, or when somebody presses a button after THE END (or Start before)."""

    def __init__(self, rom: Rom, scores: tuple[int | None, int | None] = (0, 0), painter=None) -> None:
        from .demo import SpritePainter

        self.data = data = rom.data
        self.scores = scores
        self.frames = 0
        self.done = False
        self.sounds: list = []
        self.previous: frozenset[str] = frozenset({"start"})
        self.maps = {info.map: info for _, info in layer_infos(data)}
        self.renderers: dict[int, LayerRenderer] = {}
        self.text = TextPainter(data)
        self.window = TalkPainter(data)
        self.painter = StagePainter(data, painter or SpritePainter(data), self._renderer)
        self.players = [number for number, score in enumerate(scores) if score is not None]
        there = sum(number + 1 for number in self.players)
        self.harbour = between(data, AT_THE_END, HARBOUR, there, self._renderer(HARBOUR).layer, WIDTH)
        self.roll = between(data, STAFF_ROLL, STREET, BOTH_HEROES, self._renderer(STREET).layer, WIDTH)
        self.ranking = ranking(data)

    def _renderer(self, number: int) -> LayerRenderer:
        if number not in self.renderers:
            self.renderers[number] = LayerRenderer(load_layer(self.data, self.maps[number]))
        return self.renderers[number]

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
        if not self.harbour.done:
            self.harbour.update(pressed)
            self.sounds = self.harbour.sounds
            self.frames = min(self.frames + 1, int(HARBOUR_END * FPS) - 1)
            if self.harbour.done:
                self.frames = int(HARBOUR_END * FPS) + 1
            return
        self.frames += 1
        if self.time >= TABLE_START:
            self.done = bool(pressed) or self.time > TABLE_END
        elif self.time >= ROLL_START:
            self.roll.update(())
            self.frames = min(self.frames, int(ROLL_END * FPS))
            since = self.roll.frames - self.roll.cards[-1][0] if len(self.roll.cards) == len(GROUPS) - 1 else 0
            if "start" in pressed or pressed and since > LAST_CARD // 2 or since > LAST_CARD:
                self.frames = int(TABLE_START * FPS) + 1

    @property
    def card_time(self) -> float:
        """Where in the list of cards the roll is."""
        cards = self.roll.cards
        if not cards:
            return 0.0
        begin, end = GROUPS[len(cards) - 1 : len(cards) + 1]
        since = (self.roll.frames - cards[-1][0]) / FPS
        length = (self.roll.signal - cards[-1][0]) / FPS
        if end > 900 or not length:
            return begin + since
        return begin + since * (end - begin) / length if since < length else end - 0.01

    def draw(self, screen: pygame.Surface) -> None:
        screen.fill((0, 0, 0))
        time = self.time
        if not self.harbour.done:
            self._draw_stage(screen, self.harbour)
        elif time >= ROLL_START:
            self._draw_stage(screen, self.roll)
            screen.fill((150, 150, 160), special_flags=pygame.BLEND_RGB_MULT)  # the original turns the light down too
            if time >= TABLE_START:
                screen.fill((150, 150, 160), special_flags=pygame.BLEND_RGB_MULT)
                self._draw_table(screen, int((time - TABLE_START) * FPS) // CLIMB_FRAMES)
                self._shade(screen, (TABLE_END - time) / FADE)
                return
            now = self.card_time
            for begin, end, lines in CARDS:
                if begin <= now < end:
                    self._draw_card(screen, lines, now - begin, end - now)
            for number, (score, x) in enumerate(zip(self.scores, (30, WIDTH - 62))):
                if score is None:
                    continue
                self.text.write(screen, f"{score:6}", x, 1)

    def _draw_stage(self, screen: pygame.Surface, stage) -> None:
        self.painter.background(screen, stage)
        self.painter.cast(screen, stage)
        self.painter.finish(screen, stage, self.window)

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
