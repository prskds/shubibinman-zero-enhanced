"""What happens before level 1: Galko and her robots set the street on fire, and the heroes turn up.

The talk is the ROM's (0xB9785), as are the map and the characters; who does what when was seen in the longplay listed in
docs/findings.md, 78.5-110 s. How the heroes arrive and the arrangement for the wide view are ours.
"""
from __future__ import annotations

from dataclasses import replace

import pygame

from .effects import SPARK, Effect, puff
from .hero import AZUKI, RAITA
from .sprites import BOSS_PALETTE, GALKO, HERO_PALETTE, ROBOT, ROBOT_PALETTE
from .stages import LayerRenderer
from .talks import Talk

SCRIPT = 0x9785
STREET, CITY = 122, 127  # maps
GROUND, TOP, CITY_TOP = 384, 208, 112  # height of the street, and of the top of the view on both maps
FIRELIGHT = (1.3, 0.68, 0.62)  # what the fires do to red, green and blue, by eye
LEFTS = 112, 56  # left edge of the view before and after the heroes arrive
ENTRY, ARRIVAL, LEAVING, FADE = 240, 70, 50, 24  # frames
WINDOW_TOP = 178
FIRES = ((286, 62), (222, 80), (388, 44), (196, 58), (330, 74), (420, 66))  # x on the map, height on the screen
FIRE_EVERY = 8

# texts, by where they are in the ROM
LAUGHS, CHEER, STOPS = (0xDE56, 0xDE76), 0xDE92, (0xDE9A, 0xDEA4)
WHO, POSES, SHOCK = 0xDF9C, (0xDEB2,), (0xDED2, 0xDF18)
ORDER = 0xDF56
CROUCH_AT, CHANGE_AT = 30, 66  # frames after "who" begins


class Actor:
    def __init__(self, frame: int, x: float, y: float, facing: int) -> None:
        self.frame, self.x, self.y, self.facing = frame, x, y, facing


def firelit(layer):
    palettes = [[tuple(min(255, int(c * f)) for c, f in zip(color, FIRELIGHT)) for color in palette] for palette in layer.palettes]
    return LayerRenderer(replace(layer, palettes=palettes))


class Prologue(Talk):
    """A talk that is acted out. `heroes` says who is there, as in the scripts: 1 Raita, 2 Azuki, 3 both."""

    def __init__(self, data: bytes, heroes: int, renderer, painter, effect_painter) -> None:
        super().__init__(data, SCRIPT, STREET, heroes)
        self.street, self.city = firelit(renderer(STREET).layer), renderer(CITY)
        self.painter, self.effect_painter = painter, effect_painter
        self.heroes = heroes
        self.frames = 0
        self.hold = ENTRY  # frames without a text
        self.arrival = 0  # frames since the heroes were called for
        self.changed = 0  # frames since they put on their suits
        self.skipped = False
        self.effects: list[Effect] = []
        self.sounds: list[str] = []

    @property
    def done(self) -> bool:
        return self.skipped or self.number >= len(self.said) and not self.hold

    @property
    def showing(self) -> bool:
        return not self.hold and self.number < len(self.said)

    @property
    def text(self) -> int:
        """Which one is being said."""
        return self.said[self.number].at if self.showing else 0

    def update(self, pressed) -> None:
        self.sounds = []
        self.frames += 1
        if "start" in pressed:
            self.skipped = True
            return
        for effect in self.effects:
            effect.update()
        self.effects = [effect for effect in self.effects if effect.picture]
        if self.frames % FIRE_EVERY == 0:
            number = self.frames // FIRE_EVERY
            self.effects += puff(FIRES[number % len(FIRES)][0], TOP + FIRES[number % len(FIRES)][1])
            if number % 6 == 0:
                self.sounds.append("blast")
        self.arrival += bool(self.arrival)
        self.changed += bool(self.changed)
        if self.hold:
            self.hold -= 1
            return
        if self.text == WHO and self.time == CHANGE_AT:
            self._change()
        before, said = self.number, self.text
        super().update(pressed)
        if self.number == before:
            return
        if said == WHO:
            self._change()  # somebody was in a hurry
        if self.number == len(self.said):
            self.hold = LEAVING
        elif said in STOPS and self.text not in STOPS:
            self.hold, self.arrival = ARRIVAL, 1

    def _change(self) -> None:
        if not self.changed:
            self.changed = 1
            self.sounds.append("shot")
            for hero, x in self._places():
                self.effects += [Effect(SPARK, x + dx, GROUND - up) for dx, up in ((-8, 10), (8, 14), (0, 26))]

    def _places(self) -> list:
        places = [(AZUKI, 128)] if self.heroes & 2 else []
        return places + ([(RAITA, 160)] if self.heroes & 1 else [])

    @property
    def left(self) -> float:
        part = min(1.0, self.arrival / (ARRIVAL // 2))
        return LEFTS[0] + (LEFTS[1] - LEFTS[0]) * part * (2 - part)

    def _actors(self):
        time, text = self.frames, self.text
        for start, goal in ((78, 248), (100, 272)):
            part = min(1.0, time / 75)
            if part < 1:
                frame = (18, 19, 20, 19)[time // 6 % 4]
            elif text == CHEER:
                frame = (19, 20)[self.time // 8 % 2]
            elif text in SHOCK and self.time > 40:
                frame = 13
            else:
                frame = 17
            facing = -1 if self.arrival else 1
            yield Actor(frame, start + (goal - start) * part, GROUND, facing), ROBOT, ROBOT_PALETTE
        part = max(0.0, min(1.0, (time - 80) / 120))
        if part < 1:
            frame, facing = (9, 10, 11, 12)[time // 7 % 4], 1
        else:
            facing = -1
            frame = (1, 2)[self.time // 8 % 2] if text in LAUGHS or not self.arrival and self.hold and time > 215 else 0
            if text == ORDER:
                frame = 4
        yield Actor(frame, 90 + (308 - 90) * part, GROUND, facing), GALKO, BOSS_PALETTE
        if not self.arrival:
            return
        for hero, x in self._places():
            up = max(0, 170 - self.arrival * 6)
            stand, arms, crouch = (53, 54, 55) if hero is RAITA else (48, 49, 50)  # in school uniform
            frame = arms if up else stand
            if self.changed:
                frame = hero.stand
                if text in POSES:
                    frame = 7 if hero is RAITA else 44
            elif text == WHO and self.time > CROUCH_AT:
                frame = crouch
            yield Actor(frame, x, GROUND - up, 1), hero.sprites, HERO_PALETTE

    def draw(self, screen, window) -> None:
        left = int(self.left)
        screen.fill((0, 0, 0))
        self.city.draw(screen, left // 2, CITY_TOP, wrap=True)
        self.street.draw(screen, left, TOP)
        for effect in self.effects:
            if effect.stages is not SPARK:
                self.effect_painter.draw(screen, effect, left, TOP)
        for actor, sprites, palette in self._actors():
            self.painter.draw(screen, actor, sprites, palette, left, TOP)
        for effect in self.effects:
            if effect.stages is SPARK:
                self.effect_painter.draw(screen, effect, left, TOP)
        light = min(self.frames, FADE if self.number < len(self.said) else self.hold) / FADE
        if light < 1:
            screen.fill((int(255 * light),) * 3, special_flags=pygame.BLEND_MULT)
        if self.showing:
            window.draw(screen, self.say, self.shown, WINDOW_TOP)
