"""What `py run.py` shows, from the opening to the game."""
from __future__ import annotations

import pygame

from .controls import Controls
from .demo import DemoScene
from .ending import EndingScene
from .menu import GO_ON, QUIT, TITLE, Menu
from .opening import OpeningScene
from .rom import Rom
from .saves import Saves
from .text import TextPainter
from .title import IDLE_FRAMES, SONG, TitleScene


class GameScene:
    """The opening, the title, the game, the ending, then the title again."""

    song: int | None = SONG

    def __init__(self, rom: Rom, level: int | None = None, saves: Saves | None = None) -> None:
        self.rom = rom
        self.saves = saves or Saves()
        self.menu: Menu | None = None
        self.controls = Controls()
        self.text = TextPainter(rom.data)
        self.held: frozenset[str] = frozenset()
        self.used: frozenset[str] = frozenset()  # still held from the menu; does not count until let go
        self.quit = False
        self.opening = OpeningScene(rom) if level is None else None
        self.title: TitleScene | None = None
        self.game = None if level is None else DemoScene(rom, level)
        if self.game:  # begins like a game from the title: with what is told before the level, and nobody playing by itself
            self.game.start(two_players=False)
        self.ending: EndingScene | None = None
        self.from_title = level is None
        self.second: frozenset[str] = frozenset()  # the second player's buttons

    @property
    def scene(self):
        return self.opening or self.title or self.ending or self.game

    @property
    def two_players(self) -> bool:
        return bool(self.game and self.game.two_players)

    @property
    def sounds(self) -> list[str]:
        return [] if self.menu else self.scene.sounds

    def escape(self) -> None:
        """Esc opens the menu, goes a page back in it, and closes it. On the title it leaves the choice of a hero first."""
        if self.menu is None and self.scene is self.title and self.title.back():
            return
        if self.menu is None:
            self.menu = Menu(self.saves, None if self.opening or self.title or self.ending else self.game.state, self.held, self.controls)
        elif not self.menu.back():
            self._close()

    def _close(self) -> None:
        self.menu, self.used = None, self.held

    def _chosen(self, choice) -> None:
        self._close()
        if choice == QUIT:
            self.quit = True
        elif choice == TITLE:
            self.opening = self.ending = self.game = None
            self.title, self.from_title = TitleScene(self.rom), True
        elif choice != GO_ON:
            self.opening = self.ending = self.title = None
            self.game = self.game or DemoScene(self.rom)
            self.game.go_on(choice)
            self.from_title = True

    def update(self, held: frozenset[str]) -> None:
        self.held = held | self.second
        if self.menu:
            choice = self.menu.update(self.held)
            if choice is not None:
                self._chosen(choice)
                self.song = self.scene.song
            return
        self.used &= self.held
        held, self.second = held - self.used, self.second - self.used
        if self.opening:
            self.opening.update(held | self.second)
            if self.opening.done:
                self.opening, self.title = None, TitleScene(self.rom)
                self.title.previous = held | {"start"}
        elif self.title:
            self.title.update(held | self.second)
            if self.title.done:
                self.game = DemoScene(self.rom)
                self.game.start(two_players=self.title.choice == 1, held=held, hero=self.title.hero)
                self.title = None
            elif self.title.idle > IDLE_FRAMES:
                self.game, self.title = DemoScene(self.rom), None
        elif self.ending:
            self.ending.update(held | self.second)
            if self.ending.done:
                self.ending, self.game, self.title = None, None, TitleScene(self.rom)
                self.title.previous = held | {"start"}
                self.from_title = True
        elif self.game.won:
            self.ending, self.game.won = EndingScene(self.rom, self.game.won), None
        elif self.from_title and (self.game.finished or self.game.playing_itself and held):
            self.game, self.title = None, TitleScene(self.rom)
            self.title.previous = held | {"start"}
        else:
            self.game.second = self.second
            self.game.update(held)
        self.song = self.scene.song

    def draw(self, screen) -> None:
        self.scene.draw(screen)
        if self.menu:
            screen.fill((90, 90, 100), special_flags=pygame.BLEND_MULT)
            self.menu.draw(screen, self.text)
