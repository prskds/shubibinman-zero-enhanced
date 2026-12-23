"""What `py run.py` shows, from the opening to the game."""
from __future__ import annotations

from .demo import DemoScene
from .ending import EndingScene
from .opening import OpeningScene
from .rom import Rom
from .title import IDLE_FRAMES, SONG, TitleScene


class GameScene:
    """The opening, the title, the game, the ending, then the title again."""

    song: int | None = SONG

    def __init__(self, rom: Rom, level: int | None = None) -> None:
        self.rom = rom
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
        return self.scene.sounds

    def update(self, held: frozenset[str]) -> None:
        if self.opening:
            self.opening.update(held | self.second)
            if self.opening.done:
                self.opening, self.title = None, TitleScene(self.rom)
                self.title.previous = held | {"start"}
        elif self.title:
            self.title.update(held | self.second)
            if self.title.done:
                self.game = DemoScene(self.rom)
                self.game.start(two_players=self.title.choice == 1, held=held)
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
