"""Browse assembled sprites, or draw them all on one sheet."""
from __future__ import annotations

from array import array

import pygame

from .rom import Rom
from .sound import EFFECTS, SAMPLE_RATE, RATE, load_samples, play_sample, song_places
from .sprites import HERO_PALETTE, HEROES, SpriteSet, frame_pixels, read_frame, set_graphics
from .tiles import decode_palette

BACKGROUND = (72, 72, 100)


def frame_surface(
    data: bytes, sprites: SpriteSet, index: int, palette=None, graphics: bytes | None = None
) -> tuple[pygame.Surface, tuple[int, int]]:
    """Return the picture and the character's position within it."""
    palette = palette or decode_palette(data, HERO_PALETTE)
    graphics = graphics or set_graphics(data, sprites)
    pixels = frame_pixels(graphics, read_frame(data, sprites, index))
    if not pixels:
        return pygame.Surface((0, 0)), (0, 0)
    xs, ys = [x for x, _ in pixels], [y for _, y in pixels]
    left, top = min(xs), min(ys)
    surface = pygame.Surface((max(xs) - left + 1, max(ys) - top + 1))
    surface.fill((255, 0, 255))
    surface.set_colorkey((255, 0, 255))
    for (x, y), color in pixels.items():
        surface.set_at((x - left, y - top), palette[color])
    return surface, (-left, -top)


def sprite_sheet(data: bytes, sprites: SpriteSet, palette=None, columns: int = 10) -> pygame.Surface:
    graphics = set_graphics(data, sprites)
    pictures = [frame_surface(data, sprites, i, palette, graphics) for i in range(sprites.count)]
    left = max(ax for _, (ax, _) in pictures)
    top = max(ay for _, (_, ay) in pictures)
    cell_w = left + max(p.get_width() - ax for p, (ax, _) in pictures) + 8
    cell_h = top + max(p.get_height() - ay for p, (_, ay) in pictures) + 8
    sheet = pygame.Surface((columns * cell_w, -(-sprites.count // columns) * cell_h))
    sheet.fill(BACKGROUND)
    for i, (picture, (ax, ay)) in enumerate(pictures):
        sheet.blit(picture, (i % columns * cell_w + 4 + left - ax, i // columns * cell_h + 4 + top - ay))
    return sheet


class SpriteScene:
    """Left/right: frame. Up/down: character."""

    def __init__(self, rom: Rom) -> None:
        self.data = rom.data
        self.character = self.index = 0
        self.previous: frozenset[str] = frozenset()
        self.font = pygame.font.Font(None, 16)

    def update(self, held: frozenset[str]) -> None:
        pressed = held - self.previous
        self.previous = held
        turn = ("down" in pressed) - ("up" in pressed)
        if turn:
            self.character = (self.character + turn) % len(HEROES)
            self.index = 0
        step = ("right" in pressed) - ("left" in pressed)
        self.index = (self.index + step) % HEROES[self.character].count

    def draw(self, screen: pygame.Surface) -> None:
        sprites = HEROES[self.character]
        screen.fill(BACKGROUND)
        pygame.draw.line(screen, (110, 110, 140), (0, 160), (screen.get_width(), 160))
        picture, (ax, ay) = frame_surface(self.data, sprites, self.index)
        picture = pygame.transform.scale_by(picture, 2)
        screen.blit(picture, (screen.get_width() // 2 - ax * 2, 160 - ay * 2))
        for y, text in (
            (8, f"{sprites.name}  frame {self.index + 1}/{sprites.count}"),
            (204, "arrows: frame / character   Esc: quit"),
        ):
            screen.blit(self.font.render(text, False, (240, 240, 240)), (8, y))


class SoundScene:
    """Listen to songs and samples, to find out which one the game uses where."""

    song = None
    SPEEDS = (0.25, 0.35, 0.5, 0.7, 1.0)

    def __init__(self, rom: Rom) -> None:
        self.samples = load_samples(rom.data)
        self.slots = sorted(self.samples)
        self.count = len(song_places(rom.data))
        self.number, self.place, self.speed = 0, 0, 2
        self.song: int | None = None
        self.sounds: list[str] = []
        self.previous: frozenset[str] = frozenset()
        self.font = pygame.font.Font(None, 16)

    def update(self, held: frozenset[str]) -> None:
        pressed = held - self.previous
        self.previous = held
        self.number = (self.number + ("right" in pressed) - ("left" in pressed)) % self.count
        self.place = (self.place + ("down" in pressed) - ("up" in pressed)) % len(self.slots)
        self.speed = max(0, min(len(self.SPEEDS) - 1, self.speed + ("R" in pressed) - ("L" in pressed)))
        if "start" in pressed:
            self.song = None if self.song == self.number else self.number
        if "B" in pressed or pressed & {"up", "down"}:
            self._hear()

    def _hear(self) -> None:
        if not pygame.mixer.get_init():
            return
        data, _ = self.samples[self.slots[self.place]]
        speed = self.SPEEDS[self.speed]
        voice = play_sample((data, None), speed, int(len(data) / SAMPLE_RATE / speed * RATE))
        peak = max(map(abs, voice), default=1) or 1
        sound = array("h", bytes(len(voice) * 4))
        sound[0::2] = sound[1::2] = array("h", [int(value * 20000 / peak) for value in voice])
        pygame.mixer.Sound(buffer=sound.tobytes()).play()

    def draw(self, screen: pygame.Surface) -> None:
        slot = self.slots[self.place]
        used = ", ".join(name for name, (number, *_) in EFFECTS.items() if number == slot) or "nothing yet"
        screen.fill(BACKGROUND)
        for y, text in (
            (16, f"song {self.number} of {self.count - 1}   " + ("playing" if self.song == self.number else "")),
            (32, "left/right: choose   Enter: play or stop (the first time takes a few seconds)"),
            (72, f"sample {slot}   speed {self.SPEEDS[self.speed]}   used for: {used}"),
            (88, "up/down: choose   Z: play again   Q/W: slower / faster"),
            (204, "M: music off / on   Esc: quit"),
        ):
            screen.blit(self.font.render(text, False, (240, 240, 240)), (8, y))
