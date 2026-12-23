"""The title screen and its menu.

The art comes from the ROM. How it is put together, its colours and its timing were measured from a video of the original
(docs/findings.md, "Title screen"); the arrangement for a wider screen is ours.
"""
from __future__ import annotations

import pygame

from .app import SCREEN
from .blocks import read_block
from .english import TITLE
from .rom import Rom
from .talks import language
from .text import TextPainter
from .tiles import decode_tile

SKYLINE_BLOCK, MENU_BLOCK, HEROES_BLOCK, LOGO_BLOCK = 197, 200, 212, 215
SONG = 20  # "Opening"; in the original it began with the scenes before the title and plays on
FADE_IN, FADE_OUT = 20, 18  # frames
BLINK, CHOICE_BLINK = 16, 32  # frames on, and as many off
FLASH_FRAMES, FLASH = 60, 2  # after choosing
DIM, DIM_FRAMES = 64, 16  # the menu takes this much light from everything behind the logo
IDLE_FRAMES = 1800  # PLACEHOLDER: then the game shows itself
WIDTH, HEIGHT = SCREEN
MIDDLE = (WIDTH - 256) // 2  # the original is 256 wide: logo and texts stay in the middle
NAME_MIDDLE, NAME_TOP = 150, 134  # the English name; the original has none
RIGHT = WIDTH - 256  # and the heroes at the right edge, which cuts them off

# (row, column, first tile, tiles), in squares of 8 pixels
LABEL = ((4, 7, 208, 8), (5, 7, 224, 8))
LOGO = (
    (6, 5, 0, 11), (7, 5, 16, 11), (8, 4, 32, 12), (9, 4, 48, 12), (10, 4, 64, 12), (11, 3, 80, 12), (12, 2, 96, 8),
    (13, 2, 11, 5), (14, 2, 27, 5),
    (1, 21, 122, 2), (2, 19, 76, 4), (2, 24, 189, 3), (3, 19, 92, 4), (3, 23, 204, 4), (4, 17, 112, 10), (5, 17, 128, 10),
    (6, 16, 144, 10), (7, 16, 160, 10), (8, 16, 176, 12), (9, 16, 192, 12), (10, 16, 104, 8), (10, 24, 44, 4),
    (11, 20, 124, 4), (11, 24, 60, 4), (12, 18, 138, 6), (13, 19, 155, 3), (14, 19, 171, 3), (15, 19, 158, 2), (16, 19, 174, 2),
)
COPYRIGHT = ((25, 8, 240, 16),)
HEROES = (
    (14, 16, 0, 12), (15, 16, 16, 12), *((row, 16, (row - 14) * 16, 16) for row in range(16, 25)),
    (25, 16, 176, 13), (26, 16, 192, 13), (27, 16, 208, 13),
    (16, 13, 12, 3), (17, 13, 28, 3), (18, 15, 15, 1), (19, 12, 254, 2), (19, 14, 207, 1), (19, 15, 31, 1),
    (20, 12, 234, 4), (21, 12, 250, 4), (22, 12, 230, 4), (23, 10, 244, 6), (24, 11, 189, 3), (24, 14, 238, 2),
    (25, 11, 224, 5), (26, 11, 240, 4),
)
PRESS_START = ((22, 10, 152, 5), (22, 16, 187, 5))
CHOICES = (  # lit and unlit
    (((19, 11, 88, 7),), ((19, 11, 80, 7),)),
    (((21, 11, 120, 8),), ((21, 11, 112, 8),)),
)
WINDOW = (17, 9, 7, 12)  # row, column, height, width
HEROES_AT, NAMES = (MIDDLE + 88, 148), ("RAITA", "AZUKI")  # our own choice, in the same window
WINDOW_TILE = 144  # five tiles wide and four high, the inner ones empty

LOGO_COLORS = {
    1: (255, 231, 0), 2: (231, 181, 33), 3: (165, 123, 16), 4: (165, 57, 24), 5: (156, 49, 8), 6: (99, 49, 0),
    7: (41, 198, 49), 8: (57, 132, 49), 9: (0, 74, 16), 11: (214, 214, 214), 12: (189, 181, 173), 13: (140, 140, 140),
    14: (16, 8, 0),
}
LABEL_COLORS = {1: (8, 57, 74), 2: (90, 222, 231)}
TEXT_COLORS = {
    1: (8, 8, 16), 2: (123, 206, 206), 3: (247, 247, 247), 4: (90, 41, 41), 5: (206, 148, 148), 6: (255, 214, 214),
}
CHOICE_COLORS = {1: (0, 8, 16), 5: (140, 206, 231), 6: (222, 255, 255)}
UNLIT_COLORS = {1: (0, 8, 16), 2: (24, 74, 115), 3: (49, 99, 132)}
LIT, UNLIT = tuple(CHOICE_COLORS.values()), tuple(UNLIT_COLORS.values())  # the same for the small letters
SIDE_COLORS = {1: (0, 0, 8), 2: (74, 222, 255), 5: (8, 74, 132), 6: (41, 90, 148), 9: (74, 222, 255), 14: (49, 148, 239)}
EDGE_COLORS = {1: (0, 0, 8), 2: (66, 239, 156), 5: (8, 74, 132), 6: (66, 156, 189), 9: (24, 181, 123), 14: (0, 107, 90)}
HERO_COLORS = {
    1: (8, 8, 8), 2: (16, 173, 33), 3: (206, 41, 33), 4: (231, 107, 140), 5: (66, 66, 115), 6: (90, 107, 206),
    7: (239, 198, 49), 8: (140, 156, 181), 9: (107, 107, 148), 10: (66, 24, 24), 11: (99, 57, 8), 12: (156, 90, 57),
    13: (222, 123, 99), 14: (255, 189, 132), 15: (231, 222, 214),
}

# One line per 8 pixels, 32 squares of: tile (2 hex digits), 1 = mirrored / 2 = upside down / 3 = both, palette. "...." is sky.
SKYLINE = (
    "................................................................"
    "................................................................",
    "........................710F................................710F"
    "................................................................",
    "........720F................................720F................"
    "720F............................710F................720F........",
    "........................................710F........710F........"
    "................................................................",
    "....................................720F....................710F"
    "........................720F............720F....................",
    "................710F........720F................................"
    "................720F........................................720F",
    "................................................710F............"
    "................................................................",
    "................................................................"
    "720F............720F............710F............................",
    "....................................710F........................"
    "................................................................",
    "....7101....................................................1005"
    "....1015........................................................",
    "....................................................7201....0404"
    "050406047035........................................7101........",
    "........7201....1005....1015............1005........72014E051403"
    "15031604030510051015................7201........................",
    "............70250403050306034E35........04030603....1005....2401"
    "150126010325040306034E3510051015........1005....1015....1015....",
    "....10155F055F35140415041604100510154E25140416041005010802082409"
    "0403060303052401260110050108020810055F1504030503060310050403080C",
    "04080608....5F3524011501260101080208100524012601040306031208340E"
    "14042601030E34090403080D110804030603....140415041604010811061206",
    "24082608080D030E24091509260911080404080D2409260914041604120E290E"
    "240D260D130E0B0E11061206110E140416040108240115042601110E11061206",
    "240E0404080D0C0D240E150E260E110E11061206240E0404060428020C0D330D"
    "240E260E0C1D330D270328020C07240126010404080D15012609080427042802",
    "240E110612061C0C240E040D080D0C072703280233071404160438011C0A1B01"
    "12060404080D1C073703380B2C0727032802110612061501260E120637030F00",
    "2C03270328022C073307110612061D07370309042C07240426013A002C072B01"
    "3307110612062C0737030404080D370309042703280215010404080D51070404",
    "3B0A3703040D080C4B1C370312062C03090337031D0737011206040308035501"
    "2C032703280351072C0709040A041D03501D3703380B501C110612061C0A270C",
    "501D60021106120604033B0038035B1A3307501D2C043B00380327032803510D"
    "4C0A370328032C071E0A2703600D5B0A1C0D1C0A040306031D07330D1C072C07",
    "480C700B370B0A03270360022F0A040308022F1A3E0A1D074910370338035D1C"
    "1D0748031C071D0704030804700B2C034B0C590A14041604480D500D510D520D",
    "5802501D370312062C07700B1D0727032802500D551A46024702590A520D3D2A"
    "501D5804040D0802270228022C0351075B0D2F0A2703280258022F0A46024702",
    "4B1A4D103B003803040D080A4B1A4D10500D591A651A560B570B1C072C074602"
    "4702500D270C1A0B370B380B1D074D00501D040D08024D004B0C300C3703570B",
    "2F1A301A4D105002110612065B1A040408042F1A751A440A540A520D2F1C560B"
    "570B4602660248035107750A2F0A590A1E0C270228025107500D2F0A300A2F0A",
    "301A4D104910760B0D074B1C4D1027032804500D4602470D49101D075F1A5E1A"
    "5E0A560B760B5803590C440C590A5E0A1C0A370B040408044D00300A4D00300A",
    "1C0A1D071E1A2F1C591C5B1C501C3703380B5107560B480A500C440C540C550C"
    "5107440A750C5C0C590C540C550C540C550C3D0C27032804590C590C2F0C590C",
    "27032804500D4602470D49101D075F1A5E1A5E0A560B760B5803590C440C590A"
    "5E0A1C0A370B040408044D00300A4D00300A301A4D104910760B0D074B1C4D10",
)
SKYLINE_COLORS = (  # colours 1-3
    ((41, 33, 24), (57, 66, 57), (41, 33, 24)),
    ((165, 181, 165), (66, 99, 82), (24, 41, 24)),
    ((165, 181, 156), (49, 74, 66), (24, 33, 24)),
    ((156, 148, 132), (82, 74, 74), (33, 24, 8)),
    ((148, 148, 123), (82, 82, 66), (24, 24, 8)),
    ((57, 49, 57), (24, 33, 41), (24, 41, 57)),
    ((82, 82, 66), (148, 156, 132), (24, 24, 8)),
    ((181, 181, 148), (57, 74, 49), (41, 33, 8)),
    ((231, 206, 107), (181, 148, 57), (90, 66, 8)),
    ((173, 206, 165), (82, 123, 82), (33, 66, 24)),
    ((165, 173, 140), (57, 66, 57), (41, 33, 16)),
    ((140, 189, 132), (49, 66, 66), (24, 33, 33)),
    ((181, 189, 156), (66, 74, 57), (41, 33, 24)),
    ((165, 181, 140), (57, 74, 49), (33, 33, 16)),
    ((198, 222, 173), (156, 181, 123), (66, 90, 41)),
    ((170, 170, 170), (90, 110, 110), (41, 49, 49)),
)
GLOW = (  # the sky behind it, every 8 lines
    (16, 0, 8), (16, 0, 8), (24, 8, 16), (24, 8, 16), (24, 16, 24),
    (24, 16, 24), (24, 24, 33), (24, 24, 33), (24, 24, 41), (24, 33, 41),
    (24, 33, 49), (24, 41, 49), (24, 41, 49), (24, 49, 57), (24, 49, 57),
    (24, 49, 57), (24, 49, 57), (24, 49, 57), (24, 49, 57), (24, 49, 57),
    (24, 49, 57), (24, 49, 57), (24, 49, 57), (24, 49, 57), (24, 49, 57),
    (24, 49, 57), (24, 49, 57), (24, 49, 57),
)


class TitlePainter:
    def __init__(self, data: bytes) -> None:
        logo, menu = read_block(data, LOGO_BLOCK), read_block(data, MENU_BLOCK)
        self.text = TextPainter(data)
        self.sky = self.skyline(data)
        self.heroes = self._assemble(read_block(data, HEROES_BLOCK), HEROES, HERO_COLORS)
        self.logo = self._assemble(logo, LOGO, LOGO_COLORS)
        self.logo.blit(self._assemble(logo, LABEL, LABEL_COLORS), (0, 0))
        self.copyright = self._assemble(logo, COPYRIGHT, TEXT_COLORS)
        self.press_start = self._assemble(menu, PRESS_START, TEXT_COLORS)
        self.choices = [
            (self._assemble(menu, lit, CHOICE_COLORS), self._assemble(menu, unlit, UNLIT_COLORS)) for lit, unlit in CHOICES
        ]
        self.window = self._window(menu)

    @staticmethod
    def _put(surface: pygame.Surface, pixels: bytes, colors, x: int, y: int, flips: int = 0) -> None:
        for i, color in enumerate(pixels):
            if color:
                across, down = i % 8, i // 8
                surface.set_at((x + (7 - across if flips & 1 else across), y + (7 - down if flips & 2 else down)), colors[color])

    def _assemble(self, tiles: bytes, runs, colors) -> pygame.Surface:
        surface = pygame.Surface((256, HEIGHT), pygame.SRCALPHA)
        for row, column, first, count in runs:
            for i in range(count):
                self._put(surface, decode_tile(tiles, (first + i) * 32), colors, (column + i) * 8, row * 8)
        return surface

    def _window(self, tiles: bytes) -> pygame.Surface:
        surface = pygame.Surface((256, HEIGHT), pygame.SRCALPHA)
        top, left, height, width = WINDOW
        for row in range(height):
            for column in range(width):
                down = 0 if row == 0 else 3 if row == height - 1 else 1
                across = 0 if column == 0 else 4 if column == width - 1 else 1
                if (down, across) == (1, 1):
                    continue
                colors = EDGE_COLORS if across == 1 else SIDE_COLORS
                pixels = decode_tile(tiles, (WINDOW_TILE + down * 16 + across) * 32)
                self._put(surface, pixels, colors, (left + column) * 8, (top + row) * 8)
        return surface

    @classmethod
    def skyline(cls, data: bytes) -> pygame.Surface:
        """It repeats after 256 pixels, so it fills any width."""
        tiles = read_block(data, SKYLINE_BLOCK)
        surface = pygame.Surface((WIDTH, HEIGHT))
        for row, line in enumerate(SKYLINE):
            surface.fill(GLOW[row], (0, row * 8, WIDTH, 8))
            for column in range(-(-WIDTH // 8)):
                square = line[column % 32 * 4 :][:4]
                if square != "....":
                    pixels = decode_tile(tiles, int(square[:2], 16) * 16, 2)
                    colors = (None, *SKYLINE_COLORS[int(square[3], 16)])
                    cls._put(surface, pixels, colors, column * 8, row * 8, int(square[2]))
        return surface


class TitleScene:
    def __init__(self, rom: Rom) -> None:
        self.painter = TitlePainter(rom.data)
        self.previous: frozenset[str] = frozenset({"start"})  # a button still held from before does not count
        self.sounds: list[str] = []
        self.song = SONG
        self.time = 0
        self.menu = 0  # frames since the menu opened; 0 is closed
        self.blink = 0  # frames since the choice last changed
        self.choice = 0  # 0 is one player, 1 is two
        self.asking = False  # which hero a single player wants
        self.hero = 0  # 0 is Raita, 1 is Azuki
        self.chosen = 0  # frames since choosing
        self.idle = 0

    @property
    def done(self) -> bool:
        return self.chosen > FLASH_FRAMES + FADE_OUT

    def update(self, held: frozenset[str]) -> None:
        pressed = held - self.previous
        self.previous = held
        self.time += 1
        self.idle = 0 if held else self.idle + 1
        if self.chosen:
            self.chosen += 1
        elif not self.menu:
            if pressed & {"start", "A", "B", "X", "Y"} and self.time > FADE_IN:
                self.menu = 1
        else:
            self.menu += 1
            self.blink += 1
            if pressed & {"up", "down", "select"}:
                if self.asking:
                    self.hero = 1 - self.hero
                else:
                    self.choice = 1 - self.choice
                self.blink = 0  # shown lit at once
            elif pressed & {"start", "A", "B", "X", "Y"}:
                if self.choice == 0 and not self.asking:
                    self.asking, self.blink = True, 0
                else:
                    self.chosen = 1

    def back(self) -> bool:
        """From the heroes to the number of players. False if that is not where we are."""
        if not self.asking or self.chosen:
            return False
        self.asking, self.blink = False, 0
        return True

    def _lit(self, number: int) -> bool:
        if number != (self.hero if self.asking else self.choice):
            return False
        if self.chosen:
            return self.chosen // FLASH % 2 == 0
        return self.blink // CHOICE_BLINK % 2 == 0

    def draw(self, screen) -> None:
        painter = self.painter
        screen.blit(painter.sky, (0, 0))
        screen.blit(painter.heroes, (RIGHT, 0))
        if self.menu:
            dim = DIM * min(self.menu, DIM_FRAMES) // DIM_FRAMES
            screen.fill((dim, dim, dim), special_flags=pygame.BLEND_RGB_SUB)
        screen.blit(painter.logo, (MIDDLE, 0))
        screen.blit(painter.copyright, (MIDDLE, 0))
        if language.english and not self.menu:
            for line, name in enumerate(TITLE):
                painter.text.write(screen, name, NAME_MIDDLE - len(name) * 4, NAME_TOP + line * 12)
        if self.menu:
            screen.blit(painter.window, (MIDDLE, 0))
            if self.asking:
                x, y = HEROES_AT
                for number, name in enumerate(NAMES):
                    painter.text.face(screen, number, x, y + number * 18)
                    painter.text.write(screen, name, x + 24, y + 4 + number * 18, LIT if self._lit(number) else UNLIT)
            else:
                for number, (lit, unlit) in enumerate(painter.choices):
                    screen.blit(lit if self._lit(number) else unlit, (MIDDLE, 0))
        elif self.time // BLINK % 2:
            screen.blit(painter.press_start, (MIDDLE, 0))
        light = min(self.time * 255 // FADE_IN, 255)
        if self.chosen > FLASH_FRAMES:
            light = max(0, 255 - (self.chosen - FLASH_FRAMES) * 255 // FADE_OUT)
        if light < 255:
            screen.fill((light,) * 3, special_flags=pygame.BLEND_MULT)
