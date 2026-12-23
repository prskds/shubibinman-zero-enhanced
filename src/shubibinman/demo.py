"""The game: all six levels with their bosses. It plays itself until a key is pressed."""
from __future__ import annotations

import math
import random

import pygame

from .app import SCREEN
from .areas import AREAS, Area
from .autopilot import Follower, Leader
from .boss import BossPainter
from .cave import CavePainter
from .contact import box_of_hero, boxes_of, inside, overlap, push, struck
from .enemies import BOMBS, Burst, Enemy
from .effects import DUST, SPARK, Effect, EffectPainter, Shot, blast, puff
from .forest import ForestPainter, Plate
from .fortress import BeamKage, Cannon, Collapse, FortressPainter
from .hd import HdScreen, load_art
from .hero import AZUKI, CELL, HEALTH, LOADED_FRAMES, RAITA, SHOT_DAMAGE, SHOT_HEIGHT, SHOT_START, SAFE_FRAMES, SOLID, Hero, World
from .items import NAME_FRAMES, POPUP_FRAMES, GONE_AFTER, Item, ItemPainter, Popup, left_behind
from .movers import KINDS
from .museum import Door, MuseumPainter, Post
from .palace import PalacePainter
from .placements import placements
from .prologue import Prologue
from .planner import at_exit
from .rom import Rom
from .sprites import HERO_PALETTE, SpriteSet
from .stages import LayerRenderer, layer_infos, load_layer
from .talks import AFTER, BEFORE, BOTH_HEROES, BETWEEN, VIEWS, Talk, TalkPainter
from .text import GOLD, WHITE, TextPainter
from .tiles import decode_palette
from .viewer import frame_surface

WIDTH, VIEW_HEIGHT = SCREEN
HIGHEST_LINE = 96  # PLACEHOLDER: how high they get before the view follows them up
CAMERA_PART, CAMERA_SPEED = 8, 8  # sideways: an eighth of the way each frame, at most 8 pixels: ROM 0x4F7D
CAMERA_CLIMB = 4  # ours: the original has a list of heights for every map, which would lose a hero in the wide view
SHAKE = 2
WAKE_DISTANCE = WIDTH  # PLACEHOLDER: enemies further away than this do nothing
LEDGE = 56
VIEW_MARGIN = 8  # an enemy this far outside the picture counts as seen: our rule for the wide view
BEAM_START, BEAM_SPEED, BEAM_DAMAGE = 15, 10, 80  # ROM 0x2B18
SHOT_WIDE = 4  # the ball is larger than the point the ROM tests: our own, for the wide view
LIFE_POINTS = (50000, 150000, 250000, 350000, 450000)  # each adds a cell and fills the bar: ROM 0x1825D and 0x3721
WAKE_MARGIN = 32  # enemies of the list come to life this far outside the picture: ROM 0x5186
FADE_FRAMES = 24
WATER_BLUE, WATER_DEPTH = 200, 150  # by eye from video B, 635 s
START_WORD = (24, 130)  # the frames START is shown in, counted from arriving
TALK_AT = 40  # frames after a boss has gone
CLEAR_FRAMES = 240 + TALK_AT
MIDDLE_FRAMES = 60  # PLACEHOLDER: before moving on from a boss in the middle of a level
ABSENT = -1  # in place of the frames since a hero blew up: not in this game
CREDITS, CREDITS_FOR_TWO = 3, 2  # ROM 0x52B2-0x52E9
COUNT_FROM, COUNT_FRAMES = 10, 60  # CONTINUE counts down once a second
PARTNER_COUNT = 5  # our rule: the computer's hero comes back by itself, free, at this count
DEMO_COUNT = 8  # the demo presses Start here
OVER_FRAMES = 360  # PLACEHOLDER
REFILL_SPEED = 1  # life per frame after continuing: the bar took about 0.6 s
LOW_LIFE = CELL  # the bar turns red
BLOW_POINTS = 10  # for every blow that lands: ROM 0x23E8 and others
BONUS = {  # for both heroes, when the bosses of an area are beaten; counted up by 100 a frame: ROM 0x214B6
    "boss": 7000, "octopus": 10000, "roof": 12000, "big top": 15000, "machine room": 20000, "reactor": 23000,
    "iron face": 13100, "bone ground": 39900,
}
BONUS_STEP = 100
CLEAR_SONG, OVER_SONG = 6, 10
LEFT_BEHIND_FRAMES = 90  # PLACEHOLDER, like the rest of how the second hero catches up


class SpritePainter:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.art = load_art(data)
        self._cache: dict = {}

    def draw(
        self, screen: pygame.Surface, who, sprites: SpriteSet, palette: int,
        left: int, top: int, white: bool = False,
    ) -> None:
        key = (sprites.name, palette, who.frame, who.facing, white)
        if key not in self._cache:
            colors = [(255, 255, 255)] * 16 if white else decode_palette(self.data, palette)
            picture, (ax, ay) = frame_surface(self.data, sprites, who.frame, colors)
            large = self.art.picture(sprites, who.frame, colors) if self.art else None
            if who.facing < 0:
                picture, ax = pygame.transform.flip(picture, True, False), picture.get_width() - ax
                large = large and pygame.transform.flip(large, True, False)
            self._cache[key] = picture, ax, ay, large
        picture, ax, ay, large = self._cache[key]
        if large and isinstance(screen, HdScreen):
            screen.replace(picture, large)
        screen.blit(picture, (int(who.x) - left - ax, int(who.y) - top - ay))


class DemoScene:
    def __init__(self, rom: Rom, level: int = 1) -> None:
        self.first_level = level
        self.data = rom.data
        self.maps = {info.map: info for _, info in layer_infos(rom.data)}
        self.painter = SpritePainter(rom.data)
        self.talk_painter = TalkPainter(self.data)
        self.effect_painter = EffectPainter(rom.data)
        self.boss_painter = BossPainter(rom.data)
        self.text = TextPainter(rom.data)
        self.painters = {
            "museum": MuseumPainter(rom.data), "forest": ForestPainter(rom.data), "cave": CavePainter(rom.data, self.effect_painter),
            "palace": PalacePainter(rom.data), "fortress": FortressPainter(rom.data, self.effect_painter),
        }
        self.item_painter = ItemPainter(rom.data, self.text)
        self.renderers: dict[int, LayerRenderer] = {}
        self.leader = 0
        self.playing_itself = True
        self.previous: frozenset[str] = frozenset()
        self.time = 0
        self.sounds: list[str] = []  # what was heard on this frame
        self.two_players = False
        self.solo = False  # one hero alone; the game playing itself has two
        self.second: frozenset[str] = frozenset()  # what the second player holds
        self.finished = False  # game over, or past the last level
        self.won: tuple[int, int] | None = None  # the scores of a game played to the end
        self.new_game(level)

    def start(self, two_players: bool, held: frozenset[str] = frozenset()) -> None:
        """Play from the title screen. Buttons still held from there do not count as pressed."""
        self.playing_itself = False
        self.two_players = two_players
        self.solo = not two_players
        self.credits = CREDITS_FOR_TWO if two_players else CREDITS
        self.previous = held
        self.new_game(self.area.level)

    def new_game(self, level: int = 1) -> None:
        self.scores = [0, 0]
        self.credits = CREDITS_FOR_TWO if self.two_players else CREDITS
        self.most = [HEALTH, HEALTH]  # how long each life bar is
        self.over = 0  # frames of GAME OVER so far
        self.paused = False
        self.heroes: list[Hero] = []
        self.enter(next(i for i, area in enumerate(AREAS) if area.level == level))

    @property
    def song(self) -> int | None:
        """The music for this moment."""
        if self.over:
            return OVER_SONG
        if self.talks and self.talks[0].song is not None:
            return self.talks[0].song
        return CLEAR_SONG if self.cleared > TALK_AT and self.area.clears else self.area.song

    @property
    def playing(self) -> list[Hero]:
        """The heroes who are not waiting to continue."""
        return [hero for hero, out in zip(self.heroes, self.out) if not out]

    @property
    def area(self) -> Area:
        return AREAS[self.number]

    def _renderer(self, number: int) -> LayerRenderer:
        if number not in self.renderers:
            self.renderers[number] = LayerRenderer(load_layer(self.data, self.maps[number]))
        return self.renderers[number]

    def enter(self, number: int) -> None:
        """Start an area from its beginning."""
        self.number = number % len(AREAS)
        area = self.area
        self.front, self.back = self._renderer(area.map), self._renderer(area.background)
        self.world = World(self.front.layer, area.ground)
        self.world.sink = area.sink
        self.world.movers = [KINDS[kind](*place) for kind, *place in area.moving]
        for mover in self.world.movers:
            mover.settle(self.world)
        self.right = area.right or self.world.width
        x, y = area.start
        health = [hero.health or hero.most for hero in self.heroes] or [HEALTH, HEALTH]
        self.heroes = [Hero(RAITA, x, y), Hero(AZUKI, self._beside(x, y), y)]
        for hero, left, most in zip(self.heroes, health, self.most):  # life carries over, as in the video
            hero.health, hero.most = left, most
        self.footing = [(hero.x, hero.y) for hero in self.heroes]  # where each last stood safely
        self.out = [0, 0]  # frames since each hero blew up; 0 is alive
        if self.solo:
            self.out[1 - self.leader] = ABSENT
        self.refill = [0, 0]  # life still to be filled in after continuing
        self.items: list[Item] = []
        self.popups: list[Popup] = []
        self.names = [("", 0), ("", 0)]  # what each hero picked up last, frames left to show it
        self.camera = [self._camera_x(x), max(area.ceiling, min(self.world.height - VIEW_HEIGHT, y - area.floor_line))]
        if area.boss:
            boss = area.boss(*area.boss_at)
            self.enemies = [boss, *getattr(boss, "helpers", ())]
        else:
            self.enemies = [kind(x, y) for kind, x, y in area.enemies]
            for place in placements(self.data, area.map, self.world):
                self.enemies.append(place.kind(place.x, place.y, *place.extra))
                self.enemies[-1].leaves = place.leaves
        self.effects: list[Effect] = []
        self.shots: list[Shot] = []
        self.missiles: list = []
        self.landed_hits: set[tuple[int, int, int]] = set()  # hero, swing, enemy
        clear = World(self.front.layer, area.ground)  # the way is planned as if every door were open
        clear.sink = area.sink
        for enemy in self.enemies:
            if isinstance(enemy, Post):  # there is a way round most of those
                clear.posts |= enemy.cells(self.world)
            elif isinstance(enemy, (Door, Cannon)):
                clear.opened |= enemy.cells(self.world)
            if isinstance(enemy, Plate):
                clear.plates.append((enemy.x, enemy.y))
                self.world.plates.append((enemy.x, enemy.y))
        self.autopilot = Leader(clear, self.world, area.movers, bool(area.boss), area.leftward, area.leave_at)
        self.follower = Follower()
        self.behind = 0
        self.arrived = 0  # frames since entering
        self.leaving = 0  # frames of fading out so far
        self.cleared = 0  # frames since the boss fell apart
        self.bonus = 0  # points still to be counted up
        self.talks: list[Talk] = []  # still to come before the area begins
        self.told = False  # what is said when the boss is beaten
        if not self.playing_itself:
            who = self.who
            self.talks = [Talk(self.data, *talk, heroes=who) for talk in BETWEEN.get(area.name, ())]
            if self.number == 0:
                self.talks.append(Prologue(self.data, who, self._renderer, self.painter, self.effect_painter))
            if area.name in BEFORE:
                self.talks.append(Talk(self.data, BEFORE[area.name], heroes=who))

    def update(self, held: frozenset[str]) -> None:
        self.world.view_top = self.camera[1]
        pressed = held - self.previous
        self.previous = held
        self.sounds = []
        self.time += 1
        if held and self.playing_itself:
            self.playing_itself = False
            self.solo = True
            if not held & {"L", "R"}:  # a player starts from the beginning
                self.new_game(self.first_level)
                return
        if "start" in pressed and not (self.talks or self.over or self.leaving or self.out[self.leader]):
            self.paused = not self.paused  # our own; not seen in the videos
        if self.paused:
            return
        if self.talks and not self.over and (self.talks[0].place is not None or self.arrived > FADE_FRAMES):
            self.talks[0].update(pressed)
            self.sounds += getattr(self.talks[0], "sounds", ())
            if self.talks[0].done:
                self.talks.pop(0)
            return
        self.arrived += 1
        if self.talks and not self.over:  # nobody moves before it is over
            return
        self.world.clock += 1
        if self.leaving:
            self.leaving += 1
            if self.leaving > FADE_FRAMES:
                self.finished = bool(self.over) or self.number + 1 == len(AREAS)
                if self.over:
                    self.new_game(self.area.level)
                elif self.number + 1 == len(AREAS):
                    self.won = tuple(None if out == ABSENT else score for score, out in zip(self.scores, self.out))
                    self.new_game()
                else:
                    self.enter(self.number + 1)
            return
        if self.over:
            self.over += 1
            if self.over > OVER_FRAMES or "start" in pressed:
                self.leaving = 1
            return
        if pressed & {"L", "R"}:
            self.enter(self.number + (1 if "R" in pressed else -1))
            return
        if "select" in pressed and self.solo and not self.out[self.leader] and not self.heroes[self.leader]._hurt:
            self._change_hero()
        elif "select" in pressed and not any(self.out) and not self.two_players:
            self.leader = 1 - self.leader
        self._move_heroes(held)
        self._fight()
        self._collect()
        self._grow()
        self._count_down("start" in pressed)
        self._move_camera(self.heroes[self.leader])
        if self.area.boss:
            if all(e.state == "gone" for e in self.enemies if e.is_boss) and not self.out[self.leader]:
                self.cleared += 1
                self.bonus = BONUS.get(self.area.name, 0) if self.cleared == 1 else self.bonus
                paid = min(self.bonus, BONUS_STEP)
                self.bonus -= paid
                self.scores = [score if out else score + paid for score, out in zip(self.scores, self.out)]
                if self.cleared == TALK_AT and not self.told and not self.playing_itself and self.area.name in AFTER:
                    self.told = True
                    self.talks.append(Talk(self.data, AFTER[self.area.name], heroes=self.who))
                    return
            if not self.bonus and self.cleared > (CLEAR_FRAMES if self.area.clears else MIDDLE_FRAMES):
                self.leaving = 1
        elif not self.out[self.leader] and self._at_end(self.heroes[self.leader]):
            self.leaving = 1

    def _beside(self, x: int, y: int) -> int:
        """Where the second hero starts: behind the first, or as close as the wall allows."""
        spots = [x + side for side in (-32, -24, 32, 24, -16)]
        return next((spot for spot in spots if spot > 12 and not self.world.blocked(spot, y)), x)

    def _at_end(self, hero: Hero) -> bool:
        if self.area.leave_at is None:
            return at_exit(hero, self.world)
        return hero.grounded and hero.x >= self.area.leave_at

    def _collect(self) -> None:
        for item in self.items:
            item.update(self.world)
            for number, hero in enumerate(self.heroes):
                if self.out[number] or hero._hurt or not item.touches(hero):
                    continue
                points, word = item.give(hero)
                self.scores[number] += points
                self.popups.append(Popup(word, item.x, item.y - 16))
                self.names[number] = (item.kind.name, NAME_FRAMES)
                self.sounds.append("pickup")
                item.time = GONE_AFTER
                break
        self.items = [i for i in self.items if i.time < GONE_AFTER and i.y < self.world.height]
        for popup in self.popups:
            popup.update()
        self.popups = [popup for popup in self.popups if popup.time < POPUP_FRAMES]
        self.names = [(name, max(0, left - 1)) for name, left in self.names]

    def _grow(self) -> None:
        """Enough points make the life bar longer, and fill it."""
        for number, hero in enumerate(self.heroes):
            earned = sum(self.scores[number] >= points for points in LIFE_POINTS)
            if self.most[number] < HEALTH + earned * CELL and not self.out[number]:
                self.most[number] += CELL
                hero.health = hero.most = self.most[number]
                self.sounds.append("pickup")

    def _count_down(self, start: bool) -> None:
        """Heroes with no life left blow up and wait to continue."""
        for number, hero in enumerate(self.heroes):
            if self.out[number] == ABSENT:
                continue
            leading = number == self.leader
            if self.refill[number]:
                step = min(REFILL_SPEED, self.refill[number])
                self.refill[number] -= step
                hero.health = min(hero.most, hero.health + step)
            if not self.out[number]:
                if not hero.health and not hero._hurt:
                    self.out[number] = 1
                    self.effects += blast(hero.x, hero.y - 12)
                    self.sounds.append("blast")
                continue
            self.out[number] += 1
            count = self.count(number)
            if not leading:
                if count <= PARTNER_COUNT and not self.out[self.leader]:
                    self._return(number)
            elif not self.credits or count < 0:
                if self.out[number] > COUNT_FRAMES:
                    self.over = 1
            elif start or (self.playing_itself and count <= DEMO_COUNT):
                self.credits -= 1
                self.scores[number] += 1  # the original marks a continue in the last digit
                self._return(number)

    @property
    def who(self) -> int:
        """Who is there, as the scripts ask for it: 1 Raita, 2 Azuki, 3 both."""
        return 1 + self.leader if self.solo else BOTH_HEROES

    def _change_hero(self) -> None:
        """Playing alone, the other hero goes on in the same place, with the same life and score: our own."""
        old, new = self.leader, 1 - self.leader
        before, after = self.heroes[old], self.heroes[new]
        self._place(after, before.x, before.y)
        after.grounded, after.speed_y, after.facing = before.grounded, before.speed_y, before.facing
        after.health, after.most, after.safe = before.health, before.most, before.safe
        for values in (self.most, self.refill, self.footing):
            values[new] = values[old]
        self.refill[old] = 0
        self.scores[new], self.scores[old] = self.scores[old], 0
        self.names[new], self.names[old] = self.names[old], ("", 0)
        self.out[new], self.out[old] = 0, ABSENT
        self.leader = new

    def count(self, number: int) -> int:
        """What CONTINUE shows for a hero who is out."""
        return COUNT_FROM - (self.out[number] - 1) // COUNT_FRAMES

    def _return(self, number: int) -> None:
        old = self.heroes[number]
        other = self.heroes[1 - number]
        beside = number != self.leader and not self.out[1 - number]
        x, y = (other.x, other.y - 1) if beside else (old.x, old.y)
        hero = Hero(old.moves, x, y)
        hero.facing = old.facing
        hero.health, hero.safe, hero.swing = 1, SAFE_FRAMES * 2, old.swing  # PLACEHOLDER: time safe
        hero.most = self.most[number]
        self.refill[number] = hero.most - 1
        self.heroes[number], self.out[number] = hero, 0

    def _move_heroes(self, held: frozenset[str]) -> None:
        leader, other = self.heroes[self.leader], self.heroes[1 - self.leader]
        leader.full_jumps, other.full_jumps = self.playing_itself, not self.two_players
        near = [e for e in self.enemies if abs(e.x - self.camera[0] - WIDTH / 2) < WIDTH / 2 + 8]
        if self.cleared:
            held = frozenset()
        elif self.playing_itself:
            held = self.autopilot.buttons(leader, near, self.missiles)
        self.world.step([leader])
        self.world.movers = [mover for mover in self.world.movers if not mover.over]
        for mover in self.world.movers:  # enemies ride along; the lifts do not mind their weight
            for enemy in self.enemies:
                if enemy.y == mover.before and mover.under(enemy.x) and enemy.state != "flying":
                    enemy.y = float(mover.top)
        if other.grounded and not self.out[1 - self.leader]:  # the computer's hero weighs nothing: our rule
            for mover in self.world.movers:
                if other.y == mover.before and mover.under(other.x):
                    other.y = float(mover.top)
                    self.world.carry(mover, other)
        if not self.out[self.leader]:
            self._move(leader, held)
            if self.playing_itself:
                self.autopilot.moved(leader)
        if self.out[1 - self.leader]:
            self.behind = 0
            return
        if self.two_players:
            self._move(other, frozenset() if self.cleared else self.second)
        else:
            self._move(other, self.follower.buttons(other, leader, near, self.world))
        far = abs(other.x - leader.x) > WIDTH // 2 or abs(other.y - leader.y) > 40
        self.behind = self.behind + 1 if far else 0
        if self.behind > LEFT_BEHIND_FRAMES and leader.grounded and not other._hurt:
            self._place(other, leader.x, leader.y - 1)
            self.behind = 0

    @staticmethod
    def _place(hero: Hero, x: float, y: float) -> None:
        hero.x, hero.y, hero.grounded, hero.speed_y, hero._rise = x, y, False, 0.0, 0
        hero._hurt, hero._attack, hero._charging = "", None, False

    def _move(self, hero: Hero, held: frozenset[str]) -> None:
        swing = hero.swing
        hero.update(held, self.world)
        if hero.swing != swing:
            self.sounds.append("swing")
        number = self.heroes.index(hero)
        if self.world.deep(hero.x, hero.y):
            self._fall(number)
        elif self.world.burns(hero.x, hero.y):
            self._hurt(hero, -hero.facing)
        elif hero.grounded and not self.world.riding(hero.x, hero.y) and not self._near_plate(hero):
            self.footing[number] = hero.x, hero.y

    def _near_plate(self, hero: Hero) -> bool:
        return any(isinstance(e, Plate) and abs(e.x - hero.x) < 40 and e.y == hero.y for e in self.enemies)

    def _fall(self, number: int) -> None:
        """Into water, thorns or a pit: it costs a cell of life, and the hero comes back on safe ground."""
        hero, other = self.heroes[number], self.heroes[1 - number]
        self.sounds.append("raita hurt" if hero.moves is RAITA else "azuki hurt")
        if number == self.leader:  # our rule: falling costs the computer's hero nothing
            hero.lost = min(CELL, hero.health)
            hero.health -= hero.lost
        beside = number != self.leader and other.grounded and not self.out[1 - number]
        x, y = (other.x, other.y) if beside else self.footing[number]
        self._place(hero, x, y - 1)
        hero.safe = SAFE_FRAMES

    def _fight(self) -> None:
        for number, hero in enumerate(self.heroes):
            if self.out[number]:
                continue
            if hero.shot_ready:
                self.shots.append(Shot(hero.x + hero.facing * SHOT_START, hero.y - SHOT_HEIGHT, hero.facing))
                self.shots[-1].owner = number
                self.sounds.append("shot")
            if hero.beam_ready:
                height = 24 - random.randrange(16)
                self.shots.append(Shot(hero.x + hero.facing * BEAM_START, hero.y - height, hero.facing, BEAM_SPEED, BEAM_DAMAGE))
                self.shots[-1].owner = number
                if hero.frame == AZUKI.joint[0][0]:
                    self.sounds.append("shot")
            attack = hero.attack
            for index, enemy in enumerate(self.enemies):
                blow = (number, hero.swing, index)
                if not attack or not enemy.solid or blow in self.landed_hits:
                    continue
                boxes = boxes_of(enemy)
                for x, y in hero.points(attack):
                    if inside(boxes, x, y):
                        self.landed_hits.add(blow)
                        self._hit(enemy, attack.damage, hero.facing, number, x, y, attack.heavy)
                        hero.hit_something()
                        self.scores[number] += BLOW_POINTS
                        break
        for shot in self.shots:
            shot.update()
            partner = self.heroes[1 - shot.owner]
            if (  # our rule: only one who is charging catches it, so that nobody stands in the way of the other
                shot.damage is None and partner.charging and not self.out[1 - shot.owner]
                and struck(partner, shot.x, shot.y, SHOT_WIDE)
            ):
                partner.loaded = LOADED_FRAMES
                shot.time = -1
                self.effects.append(Effect(SPARK, shot.x, shot.y))
                continue
            for enemy in self.enemies:
                if enemy.solid and inside(boxes_of(enemy), shot.x, shot.y, SHOT_WIDE):
                    self._hit(enemy, shot.damage or SHOT_DAMAGE, shot.direction, shot.owner, shot.x, shot.y)
                    shot.time = -1  # PLACEHOLDER: used up by the first thing it hits
                    break
        self.shots = [s for s in self.shots if s.time >= 0 and -32 < s.x - self.camera[0] < WIDTH + 32]
        for enemy in self.enemies:
            self._update_enemy(enemy)
        self._update_harm()
        if self.time % Collapse.EVERY == 0 and any(isinstance(enemy, Collapse) for enemy in self.enemies):
            self._explode()
        for missile in list(self.missiles):
            before = missile.y
            missile.update()
            missile.act(self.world, min(self.playing, key=lambda hero: abs(hero.x - missile.x), default=None))
            if missile.burst or missile.kind in BOMBS and self.world.floor(missile.x, before, missile.y + 8) is not None:
                self.missiles.append(Burst(missile.x, missile.y))
                self.sounds.append("blast")
                missile.time = -1000
                continue
            if missile.kind.startswith("spear") and not missile.harmless and self.world.kind(missile.x, missile.y) & SOLID:
                missile.stick()  # it stays in the wall for a moment
            for hero in self.playing:
                if not missile.harmless and struck(hero, missile.x, missile.y, missile.wide):
                    if self._hurt(hero, 1 if missile.speed_x > 0 else -1):
                        missile.time = missile.time if missile.wide else -1000
        self.missiles = [
            m for m in self.missiles
            if not m.over and -32 < m.x - self.camera[0] < WIDTH + 32 and m.y < self.world.height
        ]
        for effect in self.effects:
            effect.update()
        self.effects = [effect for effect in self.effects if effect.picture]

    def _update_enemy(self, enemy) -> None:
        if not self.playing:
            return
        target = min(self.playing, key=lambda hero: abs(hero.x - enemy.x) + abs(hero.y - enemy.y))
        if enemy.state == "gone" or abs(target.x - enemy.x) > WAKE_DISTANCE and not getattr(enemy, "everywhere", False):
            return
        if isinstance(enemy, Enemy) and not enemy.awake:
            enemy.awake = -WAKE_MARGIN < enemy.x - self.camera[0] < WIDTH + WAKE_MARGIN
            return
        if hasattr(enemy, "NOTICE_DISTANCE"):  # made for a narrow screen; in the wide view nobody in sight stands idle
            in_view = -VIEW_MARGIN < enemy.x - self.camera[0] < WIDTH + VIEW_MARGIN
            ahead = enemy.x + math.copysign(LEDGE, target.x - enemy.x)
            if self.world.floor(ahead, enemy.y - 20, enemy.y + 20) is None:  # but nobody lies in wait at the edge of a pit
                in_view = False
            enemy.NOTICE_DISTANCE = max(type(enemy).NOTICE_DISTANCE, WIDTH if in_view else 0)
        before = enemy.state
        enemy.update(target.x, target.y, self.world)
        if enemy.missiles and abs(target.x - enemy.x) > getattr(type(enemy), "NOTICE_DISTANCE", WIDTH):
            enemy.far_shot = True
        elif enemy.state == "guard" and getattr(enemy, "far_shot", False):  # from so far away only half as often
            enemy.rest, enemy.far_shot = enemy.rest * 2 + 20, False
        self.missiles += enemy.missiles
        if before == "flying" and enemy.state == "lying":
            self.effects.append(Effect(DUST, enemy.x, enemy.y - 6))
        if before == "lying" and enemy.state == "gone" and not enemy.is_boss:
            self.effects += blast(enemy.x, enemy.y - 12)
            self.sounds.append("blast")
            self.scores[enemy.beaten_by] += enemy.worth
            kind = left_behind(enemy.leaves, any(hero.health < 2 * CELL for hero in self.playing))
            if kind:
                self.items.append(Item(kind, enemy.x, enemy.y - 16))
        if before == "breaking":
            for height in (10, 34):
                self.effects += blast(enemy.x, enemy.y - height)
            self.sounds.append("blast")
        for x, y in getattr(enemy, "blasts", ()):
            self.effects += blast(x, y)
            self.sounds.append("blast")
        for x, y in getattr(enemy, "puffs", ()):
            self.effects += puff(x, y)
            if self.time % 16 < 8:
                self.sounds.append("blast")
        self.world.movers += getattr(enemy, "new_movers", ())
        if not isinstance(enemy, Enemy) and before != "gone" and enemy.state == "gone":
            self.scores[getattr(enemy, "beaten_by", 0)] += getattr(enemy, "worth", 0)
        for x, y, radius in getattr(enemy, "harm", ()):
            for hero in self.playing:
                if struck(hero, x, y, radius):
                    self._hurt(hero, 1 if hero.x > x else -1)
        if enemy.solid and getattr(enemy, "pushes", False):
            for hero in self.playing:
                if not hero._hurt:
                    push(hero, enemy, self.world)
        for young in getattr(enemy, "new_enemies", ()):
            self.enemies.append(young)
        if enemy.is_boss:
            if before != "gone" and enemy.state == "gone" and isinstance(enemy, Enemy):
                self.scores[enemy.beaten_by] += enemy.worth
            if before != "dead" and enemy.state == "dead":
                self.sounds.append("blast")
                self.effects += blast(enemy.x, enemy.y - 24)
        if getattr(enemy, "touching", False):
            for hero in self.playing:
                if overlap(box_of_hero(hero), boxes_of(enemy)[0]):
                    self._hurt(hero, 1 if hero.x > enemy.x else -1)
        if enemy.striking:
            for hero in self.playing:
                if any(struck(hero, enemy.x + x * enemy.facing, enemy.y + y) for x, y in enemy.strikes):
                    self._hurt(hero, enemy.facing)

    def _explode(self) -> None:
        """Somewhere in the picture."""
        x, y = self.camera[0] + random.randrange(WIDTH), self.camera[1] + random.randrange(VIEW_HEIGHT)
        self.effects += puff(x, y)
        if self.time % 16 == 0:
            self.sounds.append("blast")

    def _update_harm(self) -> None:
        """Traps that strike everybody in a box, friend or foe (ROM 0x206C5-0x208C2)."""
        for trap in self.enemies:
            box = getattr(trap, "harm_box", None)
            if box is None or not self.camera[0] - WAKE_DISTANCE < trap.x < self.camera[0] + WIDTH + WAKE_DISTANCE \
                    and not getattr(trap, "everywhere", False):
                continue
            middle = box[0] + box[2] / 2
            for hero in self.playing:
                if overlap(box_of_hero(hero), box):
                    self._hurt(hero, 1 if hero.x > middle else -1)
            for enemy in self.enemies:
                if enemy is not trap and enemy.solid and isinstance(enemy, Enemy) and enemy.awake \
                        and any(overlap(part, box) for part in boxes_of(enemy)):
                    self._hit(enemy, trap.DAMAGE, 1 if enemy.x > middle else -1, enemy.beaten_by, enemy.x, enemy.y - 16, True)

    def _hurt(self, hero: Hero, direction: int) -> bool:
        if not hero.hit(direction):
            return False
        self.effects.append(Effect(SPARK, hero.x, hero.y - 16))
        self.sounds.append("raita hurt" if hero.moves is RAITA else "azuki hurt")
        return True

    def _hit(self, enemy, damage: int, direction: int, number: int, x: float, y: float, heavy: bool | None = None) -> None:
        enemy.heavy = heavy
        enemy.hit(damage, direction)
        enemy.beaten_by = number
        self.sounds.append("hit")
        if isinstance(enemy, Enemy):
            x, y = enemy.x - direction * 4, enemy.y - 16
        self.effects.append(Effect(SPARK, x, y))

    def _camera_x(self, x: float) -> int:
        return max(self.area.left, min(self.right - WIDTH, int(x) - WIDTH // 2))

    def _move_camera(self, hero: Hero) -> None:
        both = self.two_players and not any(self.out)  # the middle between two players: ROM 0x4EC0
        gap = self._camera_x(sum(who.x for who in self.heroes) / 2 if both else hero.x) - self.camera[0]
        step = int(gap / CAMERA_PART) or (gap > 0) - (gap < 0)
        self.camera[0] += max(-CAMERA_SPEED, min(CAMERA_SPEED, step))
        y, feet = self.camera[1], int(hero.y)
        target = max(feet - self.area.floor_line, min(y, feet - HIGHEST_LINE))
        target = max(self.area.ceiling, min(self.world.height - VIEW_HEIGHT, target))
        speed = max(CAMERA_CLIMB, int(abs(hero.speed_y)))  # never slower than a falling hero
        self.camera[1] += max(-speed, min(speed, target - y))

    def draw(self, screen: pygame.Surface) -> None:
        talk = self.talks[0] if self.talks else None
        if isinstance(talk, Prologue):
            talk.draw(screen, self.talk_painter)
            return
        if talk and talk.place is not None:
            screen.fill((0, 0, 0))
            place = self._renderer(talk.place)
            place.draw(screen, *VIEWS.get(talk.place, (0, 0)))
        else:
            self._draw_scene(screen)
        if talk and not talk.done and (talk.place is not None or self.arrived > FADE_FRAMES):
            self.talk_painter.draw(screen, talk.say, talk.shown)

    def _draw_scene(self, screen: pygame.Surface) -> None:
        left, top = self.camera
        if self.time % 2 and any(getattr(enemy, "shakes", False) for enemy in self.enemies):
            left += SHAKE
        screen.fill((0, 0, 0))
        if self.area.water:
            for row in range(0, WATER_DEPTH, 4):
                screen.fill((0, 0, WATER_BLUE * (WATER_DEPTH - row) // WATER_DEPTH), (0, row, WIDTH, 4))
        sky = top // 2 if self.area.sky is None else self.area.sky
        self.back.draw(screen, left // 2, sky, wrap=True)  # half speed, as measured
        self.front.draw(screen, left, top, skip=self.world.opened)
        for mover in self.world.movers:
            self.painters[mover.painter].draw_mover(screen, mover, left, top)
        for column, row in self.world.opened:  # the wall beside a broken door goes on behind it
            beside = column
            while (beside - 1, row) in self.world.opened:
                beside -= 1
            wall = self.front.metatile(self.front.layer.cell(beside - 1, row))
            screen.blit(wall, (column * 16 - left, row * 16 - top))
        for enemy in self.enemies:
            if enemy.painter == "boss":
                self.boss_painter.draw(screen, enemy, left, top)
            elif enemy.painter in self.painters:
                if enemy.state != "gone":
                    self.painters[enemy.painter].draw(screen, enemy, left, top)
            elif enemy.painter == "sprites" and enemy.state != "gone" and -40 < enemy.x - left < WIDTH + 40:
                self.painter.draw(screen, enemy, enemy.sprites, enemy.palette, left, top, enemy.white)
                if isinstance(enemy, BeamKage):
                    self.painters["fortress"].beam(screen, enemy, left, top)
        for item in self.items:
            self.item_painter.draw(screen, item, left, top)
        for number in (1 - self.leader, self.leader):
            hero = self.heroes[number]
            if not self.out[number] and hero.safe % 4 < 2:  # PLACEHOLDER flicker
                self.painter.draw(screen, hero, hero.moves.sprites, HERO_PALETTE, left, top)
        for missile in self.missiles:
            if not any(p.draw_missile(screen, missile, left, top) for p in self.painters.values()):
                self.effect_painter.draw_missile(screen, missile, left, top)
        for shot in self.shots:
            self.effect_painter.draw_shot(screen, shot, left, top)
        for effect in self.effects:
            self.effect_painter.draw(screen, effect, left, top)
        if self.area.level >= 3:
            self.front.draw(screen, left, top, over=True, skip=self.world.opened)  # the water in front of who falls in
        for popup in self.popups:
            self.item_painter.draw_popup(screen, popup, left, top)
        self._draw_status(screen)
        fade = max(self.leaving, FADE_FRAMES - self.arrived)
        if fade > 0:
            screen.fill((max(0, 255 - 255 * fade // FADE_FRAMES),) * 3, special_flags=pygame.BLEND_MULT)

    def _draw_status(self, screen: pygame.Surface) -> None:
        for number, (hero, x) in enumerate(zip(self.heroes, (16, WIDTH - 116))):
            if self.out[number] == ABSENT:
                continue
            self.text.face(screen, number, x, 8)
            self.text.write(screen, f"{self.scores[number]:6}", x + 14, 1)
            screen.fill((255, 255, 255), (x + 19, 10, hero.most + 5, 13))
            screen.fill((24, 24, 56), (x + 20, 11, hero.most + 3, 11))
            color = (90, 220, 255) if number == 0 else (255, 150, 190)
            if hero.health <= LOW_LIFE:
                color = (230, 20, 20)
            showing = hero.health + (hero.lost if hero._hurt or hero.safe > SAFE_FRAMES - 12 else 0)
            for cell in range(hero.most // CELL):
                for life, shade in ((showing, (230, 20, 20)), (hero.health, color)):
                    width = max(0, min(8, life - cell * 8))
                    if width:
                        screen.fill(shade, (x + 21 + cell * 8 + cell // 3, 12, max(1, width - 1), 9))
            name, left = self.names[number]
            if self.out[number] and not self.over:
                name = f"CONTINUE{max(0, self.count(number)):2}"
            if self.out[number] or left:
                self.text.write(screen, name, min(x, WIDTH - len(name) * 8 - 8), 26, GOLD if name.startswith("CONTINUE") else WHITE)
        self.text.write(screen, f"CREDITS {self.credits}", WIDTH - 80, 212)
        bosses = [e for e in self.enemies if e.is_boss]
        if self.area.boss and not self.cleared:
            for place, boss in enumerate(bosses):
                y = 205 - 10 * (len(bosses) - 1 - place)
                if not boss.health or not boss.name:
                    continue
                self.text.write(screen, boss.name, 7, y)
                screen.fill((255, 240, 190), (61, y - 1, boss.bar_width + 2, 9))
                screen.fill((0, 0, 0), (62, y, boss.bar_width, 7))
                screen.fill((255, 190, 40), (62, y + 1, int(boss.bar_width * boss.bar), 5))
        if not self.talks and START_WORD[0] <= self.arrived < START_WORD[1]:
            self.text.word(screen, "START", 76)
        if self.cleared > TALK_AT and self.area.clears:
            self.text.word(screen, "STAGE CLEAR", 76)
        if self.over:
            self.text.word(screen, "GAME OVER", 76)
        if self.paused:
            self.text.write(screen, "PAUSE", WIDTH // 2 - 20, 104)
        if self.over:
            return
        if self.out[self.leader] and self.credits:
            message = "PRESS ENTER TO CONTINUE"
        elif self.playing_itself:
            message = "DEMO - PRESS A KEY TO PLAY"
        elif self.arrived < 480:
            message = "Z JUMP  A ATTACK  H HD  T LANGUAGE"
        else:
            return
        self.text.write(screen, message, 8, 214)
