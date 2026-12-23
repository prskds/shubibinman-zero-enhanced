"""HD mode: twice the pixels. New art comes as a patch, everything else is the original art enlarged.

The patch holds only how the new drawings differ from the ones in the ROM, so it cannot be drawn without the ROM.
Every colour is one of the original palette or the middle between two of them.

File: b"SZHD", then zlib data: a line of JSON {"sets": {name: {"pairs": [[a, b], ...], "frames": [[index, width, height], ...]}}},
then for every frame, in that order, one byte per HD pixel: new minus original colour number, modulo 256.
Colour number 0 is transparent, 1-15 the palette, 16 and up the pairs.
"""
from __future__ import annotations

import hashlib
import json
import sys
import zlib
from pathlib import Path
from weakref import WeakKeyDictionary

import pygame

from .rom import PROJECT_ROOT
from .sprites import SpriteSet, frame_pixels, read_frame, set_graphics

FACTOR = 2
MAGIC, BOOK_MAGIC = b"SZHD", b"SZHB"
HERO_PATCH = PROJECT_ROOT / "hd" / "heroes.patch"  # only differences: of no use without the ROM
BOOK = PROJECT_ROOT / "hd" / "everything.patch"


def frame_numbers(data: bytes, sprites: SpriteSet, index: int, graphics: bytes | None = None) -> tuple[int, int, bytes]:
    """Width, height and colour numbers of an original frame, cropped like viewer.frame_surface."""
    pixels = frame_pixels(graphics or set_graphics(data, sprites), read_frame(data, sprites, index))
    if not pixels:
        return 0, 0, b""
    left, top = min(x for x, _ in pixels), min(y for _, y in pixels)
    width, height = max(x for x, _ in pixels) - left + 1, max(y for _, y in pixels) - top + 1
    numbers = bytearray(width * height)
    for (x, y), color in pixels.items():
        numbers[(y - top) * width + x - left] = color
    return width, height, bytes(numbers)


def enlarged(width: int, height: int, numbers: bytes) -> bytes:
    rows = []
    for y in range(height):
        row = bytearray(width * FACTOR)
        for i in range(FACTOR):
            row[i::FACTOR] = numbers[y * width:(y + 1) * width]
        rows += [row] * FACTOR
    return b"".join(rows)


def make_patch(data: bytes, art: dict[SpriteSet, tuple[list, dict[int, bytes]]]) -> bytes:
    """art: {sprite set: (pairs, {frame index: colour number of every HD pixel})}"""
    head, body = {}, []
    for sprites, (pairs, frames) in art.items():
        entries = []
        for index, new in sorted(frames.items()):
            width, height, numbers = frame_numbers(data, sprites, index)
            old = enlarged(width, height, numbers)
            if len(old) != len(new):
                raise ValueError(f"{sprites.name} {index}: wrong size")
            entries.append([index, width, height])
            body.append(bytes((n - o) % 256 for n, o in zip(new, old)))
        head[sprites.name] = {"pairs": pairs, "frames": entries}
    return MAGIC + zlib.compress(json.dumps({"sets": head}).encode() + b"\n" + b"".join(body), 9)


class HdArt:
    """The drawings of a patch, put together with the ROM when first needed."""

    def __init__(self, data: bytes, patch: bytes) -> None:
        if not patch.startswith(MAGIC):
            raise ValueError("not an HD patch")
        head, _, body = zlib.decompress(patch[len(MAGIC):]).partition(b"\n")
        self.data = data
        self.pairs: dict[str, list] = {}
        self.frames: dict[tuple[str, int], tuple[int, int, bytes]] = {}
        at = 0
        for name, info in json.loads(head)["sets"].items():
            self.pairs[name] = info["pairs"]
            for index, width, height in info["frames"]:
                size = width * height * FACTOR * FACTOR
                self.frames[name, index] = width, height, body[at:at + size]
                at += size
        if at != len(body):
            raise ValueError("the HD patch is damaged")

    def picture(self, sprites: SpriteSet, index: int, palette) -> pygame.Surface | None:
        """None if the patch has no such drawing."""
        if (sprites.name, index) not in self.frames:
            return None
        width, height, change = self.frames[sprites.name, index]
        old_width, old_height, numbers = frame_numbers(self.data, sprites, index)
        if (width, height) != (old_width, old_height):
            raise ValueError("the HD patch is for another version of the game")
        colors = [tuple(c[:3]) for c in palette[:16]]
        colors += [tuple((a + b) // 2 for a, b in zip(colors[i], colors[j])) for i, j in self.pairs[sprites.name]]
        rgba = [bytes(4)] + [bytes((*c, 255)) for c in colors[1:]]
        old = enlarged(width, height, numbers)
        pixels = b"".join(rgba[(c + o) % 256] for c, o in zip(change, old))
        return pygame.image.frombytes(pixels, (width * FACTOR, height * FACTOR), "RGBA")


def pattern(picture: pygame.Surface) -> tuple[int, int, bytes, list[tuple]]:
    """Width, height, a number for every pixel and the colours: 0 is transparent, the rest count from 1 as they turn up.

    So a picture in other colours has the same numbers.
    """
    width, height = picture.get_size()
    if not picture.get_flags() & pygame.SRCALPHA:  # it may have a transparent colour
        clear = pygame.Surface((width, height), pygame.SRCALPHA)
        clear.blit(picture, (0, 0))
        picture = clear
    pixels = memoryview(pygame.image.tobytes(picture, "RGBA")).cast("I").tolist()
    seen: dict[bytes, int] = {}
    table = {}
    for value in dict.fromkeys(pixels):
        pixel = value.to_bytes(4, sys.byteorder)
        table[value] = 0 if pixel[3] < 128 else min(255, seen.setdefault(pixel[:3], len(seen) + 1))
    return width, height, bytes(map(table.__getitem__, pixels)), [tuple(color) for color in seen]


def turned(width: int, numbers: bytes, turn: int) -> bytes:
    """Mirrored left to right (1), upside down (2) or both (3)."""
    if turn == 3:
        return numbers[::-1]
    rows = [numbers[i:i + width] for i in range(0, len(numbers), width)]
    if turn == 1:
        rows = [row[::-1] for row in rows]
    elif turn == 2:
        rows.reverse()
    return b"".join(rows)


def upright(width: int, height: int, numbers: bytes) -> tuple[bytes, int, bytes, list[int]]:
    """The same result for a picture and its mirror images: a key, the turn that leads there, and the numbers and
    their order after that turn."""
    found = []
    for turn in range(4):
        order: dict[int, int] = {}
        view = turned(width, numbers, turn)
        table = bytearray(256)
        for number in dict.fromkeys(view):
            if number:
                order[number] = table[number] = len(order) + 1
        view = view.translate(bytes(table))
        size = width.to_bytes(2, "little") + height.to_bytes(2, "little")
        found.append((hashlib.blake2b(size + view, digest_size=8).digest(), turn, view, list(order)))
    return min(found, key=lambda entry: entry[:2])


def mixed(a: bytes, b: bytes) -> bytes:
    """a and b, bit by bit exclusive or: doing it twice gives the first one back."""
    return (int.from_bytes(a, "little") ^ int.from_bytes(b, "little")).to_bytes(len(a), "little")


def make_book(art: dict[bytes, tuple[int, int, bytes, list, bytes]]) -> bytes:
    """art: {key: (width, height, original numbers, pairs, HD numbers)}, all as `upright` gives them.

    File: b"SZHB", then zlib data: a line of JSON [[key, width, height, pairs], ...], then new xor original numbers.
    """
    head, body = [], []
    for key, (width, height, numbers, pairs, new) in art.items():
        old = enlarged(width, height, numbers)
        if len(old) != len(new):
            raise ValueError("wrong size")
        head.append([key.hex(), width, height, pairs])
        body.append(mixed(new, old))
    return BOOK_MAGIC + zlib.compress(json.dumps(head, separators=(",", ":")).encode() + b"\n" + b"".join(body), 9)


class ArtBook:
    """HD drawings for whatever the game draws, found by the pattern of the original picture."""

    def __init__(self, book: bytes) -> None:
        if not book.startswith(BOOK_MAGIC):
            raise ValueError("not a book of HD drawings")
        head, _, self.body = zlib.decompress(book[len(BOOK_MAGIC):]).partition(b"\n")
        self.pages: dict[bytes, tuple[int, int, list, int]] = {}
        at = 0
        for key, width, height, pairs in json.loads(head):
            self.pages[bytes.fromhex(key)] = width, height, pairs, at
            at += width * height * FACTOR * FACTOR
        if at != len(self.body):
            raise ValueError("the book of HD drawings is damaged")

    def picture(self, original: pygame.Surface) -> pygame.Surface | None:
        """None if the book has no such drawing."""
        width, height, numbers, colors = pattern(original)
        if not colors or len(colors) > 200:
            return None
        key, turn, view, order = upright(width, height, numbers)
        if key not in self.pages:
            return None
        _, _, pairs, at = self.pages[key]
        colors = [colors[number - 1] for number in order]
        colors += [tuple((a + b) // 2 for a, b in zip(colors[i - 1], colors[j - 1])) for i, j in pairs]
        change = self.body[at:at + len(numbers) * FACTOR * FACTOR]
        pixels = mixed(change, enlarged(width, height, view))
        large = pygame.image.frombytes(pixels, (width * FACTOR, height * FACTOR), "P")
        clear = next(c for c in ((255, 0, 255), (254, 0, 255), (253, 0, 255)) if c not in colors)
        large.set_palette([clear, *colors])
        if 0 in numbers:
            large.set_colorkey(0)
        return pygame.transform.flip(large, bool(turn & 1), bool(turn & 2)) if turn else large


def load_book(path: Path | None = None) -> ArtBook | None:
    path = path or BOOK
    return ArtBook(path.read_bytes()) if path.exists() else None


def load_art(data: bytes, path: Path = HERO_PATCH) -> HdArt | None:
    return HdArt(data, path.read_bytes()) if path.exists() else None


def quick(large: pygame.Surface) -> pygame.Surface:
    """The same picture in the form that is drawn fastest."""
    if not pygame.display.get_surface():
        return large
    if large.get_flags() & pygame.SRCALPHA:
        return large.convert_alpha()
    clear = large.get_colorkey()
    large = large.convert()
    if clear is not None:
        large.set_colorkey(clear, pygame.RLEACCEL)
    return large


class HdScreen:
    """Takes the drawing commands of the 400x224 screen and carries them out at twice the size."""

    def __init__(self, size: tuple[int, int], book: ArtBook | None = None) -> None:
        self.size = size
        self.book = book
        self.surface = pygame.Surface((size[0] * FACTOR, size[1] * FACTOR))
        self._large: WeakKeyDictionary = WeakKeyDictionary()  # original picture: HD one

    def get_width(self) -> int:
        return self.size[0]

    def get_height(self) -> int:
        return self.size[1]

    def get_size(self) -> tuple[int, int]:
        return self.size

    def get_clip(self) -> pygame.Rect:
        clip = self.surface.get_clip()
        return pygame.Rect(*(v // FACTOR for v in clip))

    def set_clip(self, rect) -> None:
        self.surface.set_clip(rect and [v * FACTOR for v in rect])

    def replace(self, picture: pygame.Surface, large: pygame.Surface) -> None:
        """Show `large` wherever `picture` is drawn."""
        if picture not in self._large:
            self._large[picture] = quick(large)

    def blit(self, picture: pygame.Surface, place, area=None) -> None:
        large = self._large.get(picture)
        if large is None:
            large = self.book and self.book.picture(picture)
            if large is None:
                large = pygame.transform.scale_by(picture, FACTOR)
            elif picture.get_alpha() not in (None, 255):
                large.set_alpha(picture.get_alpha())
            self._large[picture] = large = quick(large)
        if area is not None:
            area = [v * FACTOR for v in area]
        self.surface.blit(large, (place[0] * FACTOR, place[1] * FACTOR), area)

    def fill(self, color, rect=None, special_flags: int = 0) -> None:
        if rect is not None:
            rect = [v * FACTOR for v in rect]
        self.surface.fill(color, rect, special_flags)
