"""The menu behind Esc: go on, save, load, back to the title, quit. Our own; the original has none."""
from __future__ import annotations

from .saves import PLACES, Saves
from .text import GOLD, WHITE

GO_ON, SAVE, LOAD, TITLE, QUIT, BACK = "CONTINUE", "SAVE GAME", "LOAD GAME", "TITLE SCREEN", "QUIT", "BACK"
GRAY = ((40, 40, 48), (90, 90, 104), (130, 130, 146))
CONFIRM = frozenset({"start", "A", "B", "Y"})
WIDTH, LINE = 312, 16
FRAME, INSIDE = (176, 188, 232), (14, 14, 48)


class Menu:
    """`update` says what was chosen: GO_ON, TITLE, QUIT, or a saved game to go on with; None while still choosing."""

    def __init__(self, saves: Saves, state: dict | None, held: frozenset[str]) -> None:
        self.saves = saves
        self.state = state  # of the present game, None if there is nothing to save
        self.previous = held
        self.page = None  # or SAVE, LOAD
        self.at = 0
        self.message = ""
        self.sure = False  # asked before writing over a saved game

    def _games(self) -> list[dict | None]:
        return [self.saves.load(place) for place in range(PLACES)]

    @property
    def lines(self) -> list[tuple[str, bool]]:
        """The words, and whether they can be chosen."""
        if self.page is None:
            return [(GO_ON, True), (SAVE, self.state is not None), (LOAD, any(self._games())), (TITLE, True), (QUIT, True)]
        games = [(f"{place + 1}  {self.saves.describe(game)}", game is not None or self.page == SAVE)
                 for place, game in enumerate(self._games())]
        return games + [(BACK, True)]

    def _open(self, page: str | None, at: int = 0) -> None:
        self.page, self.at, self.message, self.sure = page, at, "", False
        if not self.lines[self.at][1]:
            self._step(1)

    def _step(self, way: int) -> None:
        lines = self.lines
        self.message, self.sure = "", False
        for _ in lines:
            self.at = (self.at + way) % len(lines)
            if lines[self.at][1]:
                return

    def back(self) -> bool:
        """Esc: one page back. False if there was none."""
        if self.page is None:
            return False
        self._open(None, 1 if self.page == SAVE else 2)
        return True

    def update(self, held: frozenset[str]):
        pressed, self.previous = held - self.previous, held
        if "up" in pressed:
            self._step(-1)
        elif "down" in pressed:
            self._step(1)
        elif pressed & CONFIRM:
            return self._choose()
        return None

    def _choose(self):
        word, possible = self.lines[self.at]
        if not possible:
            return None
        if self.page is None:
            if word not in (SAVE, LOAD):
                return word
            self._open(word)
        elif word == BACK:
            self.back()
        elif self.page == LOAD:
            return self.saves.load(self.at)
        elif self.saves.load(self.at) and not self.sure:
            self.message, self.sure = "PRESS AGAIN TO REPLACE THIS ONE", True
        else:
            self.message = "SAVED" if self.saves.save(self.at, self.state) else "COULD NOT SAVE"
            self.sure = False
        return None

    def draw(self, screen, text) -> None:
        lines = self.lines
        height = (len(lines) + 3) * LINE + 8
        left, top = (screen.get_width() - WIDTH) // 2, (screen.get_height() - height) // 2
        screen.fill(FRAME, (left - 1, top - 1, WIDTH + 2, height + 2))
        screen.fill(INSIDE, (left, top, WIDTH, height))
        middle = screen.get_width() // 2
        title = self.page or "MENU"
        text.write(screen, title, middle - len(title) * 4, top + 10, GOLD)
        for number, (word, possible) in enumerate(lines):
            x = left + 28 if self.page else middle - len(word) * 4
            y = top + 32 + number * LINE
            text.write(screen, word, x, y, GRAY if not possible else GOLD if number == self.at else WHITE)
            if number == self.at:
                screen.fill(GOLD[2], (x - 14, y + 1, 5, 5))
        text.write(screen, self.message, middle - len(self.message) * 4, top + height - 15)
