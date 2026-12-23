import os
import struct
import sys
import textwrap
import json
import math
import random
import tempfile
import unittest
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shubibinman import (
    app, areas, blocks, boss, cave, contact, controls, demo, effects, enemies, english, forest, fortress, game, hd, hero, items,
    movers, museum, opening, palace, placements, planner, rom, sound, sprites, stage, stages, talks, text, title, viewer,
    remix,
)
import pygame

from shubibinman.tiles import decode_color, decode_palette, decode_tile


def _has_rom() -> bool:
    try:
        return bool(rom.find())
    except rom.RomError:
        return False


HAS_ROM = _has_rom()


def who_is_there(scene, place) -> bool:
    leader = scene.heroes[scene.leader]
    return leader.grounded and leader.y == place[1] and abs(leader.x - place[0]) < 24


def fake_rom() -> bytearray:
    data = bytearray(rom.ROM_SIZE)
    data[0:2] = b"\x12\x34"
    data[rom.HEADER + 0x2E : rom.HEADER + 0x30] = (0x46).to_bytes(2, "little")
    return data


class RomTests(unittest.TestCase):
    def test_valid_with_and_without_copier_header(self):
        data = bytes(fake_rom())
        self.assertEqual(rom.parse(data).data, data)
        self.assertEqual(rom.parse(bytes(512) + data).data, data)

    def test_rejects_corruption_and_wrong_size(self):
        data = fake_rom()
        data[100] = 1
        with self.assertRaises(rom.RomError):
            rom.parse(bytes(data))
        with self.assertRaises(rom.RomError):
            rom.parse(b"short")


class TileTests(unittest.TestCase):
    def test_each_plane(self):
        for bpp in (2, 4, 8):
            for plane in range(bpp):
                data = bytearray(bpp * 8)
                data[(plane // 2) * 16 + 3 * 2 + plane % 2] = 0x40  # row 3, column 1
                expected = bytearray(64)
                expected[3 * 8 + 1] = 1 << plane
                self.assertEqual(decode_tile(data, 0, bpp), bytes(expected))

    def test_color(self):
        self.assertEqual(decode_color(0x7FFF), (255, 255, 255))
        self.assertEqual(decode_color(0x001F), (255, 0, 0))


class SpriteTests(unittest.TestCase):
    def setUp(self):
        # One frame: tile 0 is colour 1 at its top left; tile 1 is solid colour 2.
        self.data = bytearray(0x400)
        self.data[0:6] = bytes((0, 0, 64, 0, 0, 0))
        self.data[0x100] = 0x80
        for y in range(8):
            self.data[0x100 + 32 + y * 2 + 1] = 0xFF
        self.set = sprites.SpriteSet("test", 0x40, 0, 1, 0x100)

    def pixels(self, layout):
        self.data[0x40 : 0x40 + len(layout)] = bytes(layout)
        return sprites.frame_pixels(self.data, sprites.read_frame(self.data, self.set, 0))

    def test_position_is_signed_and_flips_apply(self):
        self.assertEqual(self.pixels((0xFE, 0xF0, 0, 0x10)), {(-2, -16): 1})
        self.assertEqual(self.pixels((0, 0, 0, 0xD0)), {(7, 7): 1})
        self.assertEqual(self.pixels((0, 0, 0, 0x70))[15, 0], 1)  # flips the 16x16 as a whole

    def test_first_piece_is_in_front(self):
        self.assertEqual(self.pixels((0, 0, 0, 0, 0, 0, 1, 0x10))[0, 0], 1)
        self.assertEqual(self.pixels((0, 0, 1, 0, 0, 0, 0, 0x10))[0, 0], 2)

    def test_tile_missing_from_row_is_blank_and_bad_tile_is_rejected(self):
        self.assertEqual(self.pixels((0, 0, 5, 0x10)), {})
        with self.assertRaises(ValueError):
            self.pixels((0, 0, 0x20, 0x10))


class HeroTests(unittest.TestCase):
    """Needs the real ROM; skipped without it."""

    def setUp(self):
        try:
            self.rom = rom.load()
        except rom.RomError as exc:
            self.skipTest(str(exc))

    def test_every_frame_assembles_at_a_sane_size(self):
        for hero in sprites.HEROES:
            for i in range(hero.count):
                with self.subTest(hero=hero.name, frame=i):
                    pixels = sprites.frame_pixels(self.rom.data, sprites.read_frame(self.rom.data, hero, i))
                    self.assertGreater(len(pixels), 200)
                    self.assertTrue(all(-64 <= x < 64 and -64 <= y < 32 for x, y in pixels))

    def test_palette_matches_colours_measured_from_video(self):
        palette = decode_palette(self.rom.data, sprites.HERO_PALETTE)
        # Averages from YouTube footage of Azuki, so only roughly equal.
        for index, seen in {3: (232, 143, 172), 4: (224, 93, 139), 7: (251, 247, 251), 12: (16, 27, 35)}.items():
            for actual, measured in zip(palette[index], seen):
                self.assertAlmostEqual(actual, measured, delta=32)

    def test_only_one_known_missing_tile(self):
        missing = [
            (hero.name, i)
            for hero in sprites.HEROES
            for i in range(hero.count)
            for frame in [sprites.read_frame(self.rom.data, hero, i)]
            for p in frame.pieces
            for cell in ((0, 1, 16, 17) if p.cells == 2 else (0,))
            if frame.tile_offset(p.tile + cell) is None
        ]
        self.assertEqual(missing, [("Raita", 41)])

    def test_viewer_navigation(self):
        import pygame

        pygame.init()
        try:
            scene = viewer.SpriteScene(self.rom)
            screen = pygame.Surface(app.SCREEN)
            scene.update(frozenset({"left"}))
            self.assertEqual(scene.index, sprites.HEROES[0].count - 1)
            scene.update(frozenset({"left"}))  # still held: no repeat
            self.assertEqual(scene.index, sprites.HEROES[0].count - 1)
            scene.update(frozenset({"down"}))
            self.assertEqual((scene.character, scene.index), (1, 0))
            scene.draw(screen)
        finally:
            pygame.quit()


class BlockTests(unittest.TestCase):
    def test_raw(self):
        self.assertEqual(blocks.unpack(b"\xa0\x02\x00ab!", 0), (b"ab", 5))

    def test_lz(self):
        # Literals a, b, then 5 bytes from distance 2.
        self.assertEqual(blocks.unpack(b"\xa3\x07\x00\x03ab\x02\x02", 0), (b"abababa", 8))

    def test_lz_short_and_long_matches(self):
        # Bits: 1 a, 1 b, 00 01 (length 4, distance 2), 01 (long: distance 6, length 3).
        packed = b"\xa4\x09\x00" + bytes((0b10100011 & 0xFF,)) + b"ab\x02" + b"\x06\x01"
        self.assertEqual(blocks.unpack(packed, 0)[0], b"ab" + b"abab" + b"aba")

    def test_bad_reference_is_rejected(self):
        with self.assertRaises(ValueError):
            blocks.unpack(b"\xa3\x07\x00\x00\x05\x00", 0)

    def test_tiles_put_the_stored_planes_in_order(self):
        identity = bytes.fromhex("0123456789abcdef")
        for stored, weight in enumerate((1, 4, 2, 8)):
            flags = bytes(1 if plane == stored else 0 for plane in range(4))
            packed = b"\xa2\x20\x00\x81" + identity
            for plane in range(4):
                packed += bytes((flags[plane],)) + (b"\x80" if flags[plane] else b"")
            tile = decode_tile(blocks.unpack(packed, 0)[0])
            self.assertEqual((tile[0], sum(tile)), (weight, weight))


def flat_world(rows, legend):
    """Build a World from text: one character per 16x16 cell."""
    cells = bytes(list(legend).index(c) for row in rows for c in row)
    info = stages.LayerInfo(0, 0, 0, 0)
    layer = stages.Layer(info, len(rows[0]), len(rows), cells, (), b"", [], bytes(legend.values()))
    return hero.World(layer)


class HeroMovementTests(unittest.TestCase):
    LEGEND = {".": 0, "#": hero.SOLID, "-": hero.PLATFORM}

    def run_hero(self, rows, buttons, moves=hero.RAITA, x=24, y=112):
        world = flat_world(rows, self.LEGEND)
        who = hero.Hero(moves, x, y)
        who.update(frozenset(), world)
        for _ in range(hero.LAND_FRAMES):
            who.update(frozenset(), world)
        states = []
        for held in buttons:
            who.update(frozenset(held), world)
            states.append((who.x, who.y, who.frame))
        return states

    OPEN = ["." * 16] * 7 + ["#" * 16]

    def test_jump_matches_the_measured_arc(self):
        # Video B, each frame from 44.63 s; the camera stands still.
        measured = [3, 7, 10, 14, 18, 21, 25, 29, 32, 36, 40]
        states = self.run_hero(self.OPEN, [{"B"}] * 60)
        for (_, y, _), height in zip(states, measured):
            self.assertAlmostEqual(112 - y, height, delta=1.5)
        self.assertEqual(states[-1][1], 112)  # landed, and holding the button does not re-jump
        self.assertAlmostEqual(112 - min(y for _, y, _ in states), 64, delta=0.5)  # four blocks
        self.assertIn(states[55][2], (1, 2, 3))  # stands at once

    def test_only_a_long_fall_makes_a_hero_stagger(self):
        rows = ["." * 16] * 14 + ["#" * 16]
        states = self.run_hero(rows, [{"right"}] * 60, y=48)
        self.assertIn(hero.RAITA.crouch, [frame for *_, frame in states])
        self.assertGreater(states[-1][0], 60)

    def test_a_jump_keeps_its_way(self):
        states = self.run_hero(self.OPEN, [{"right"}] * 20 + [{"right", "B"}] + [set()] * 20)
        self.assertEqual(states[-1][0] - states[20][0], 40)
        states = self.run_hero(self.OPEN, [{"right"}] * 20 + [{"right", "B"}] + [{"left"}] * 12)
        self.assertGreater(states[-1][0], states[20][0] - 2)  # turning takes time

    def test_feet_a_little_too_low_still_get_onto_a_ledge(self):
        world = flat_world(["." * 8] * 4 + ["...." + "#" * 4] * 3 + ["#" * 8], self.LEGEND)
        for y, on in ((70, True), (84, False)):
            who = hero.Hero(hero.RAITA, 54, y)
            who.speed_x = 2.0
            for _ in range(4):
                who.update(frozenset({"right"}), world)
            self.assertEqual((who.grounded, who.y == 64), (on, on))

    def test_run_speed_and_poses(self):
        states = self.run_hero(self.OPEN, [{"right"}] * 36)
        self.assertEqual(states[5][0] - 24, 6.5625)  # it takes a moment to get going
        self.assertEqual(states[35][0] - states[5][0], 60)
        poses = [frame for *_, frame in states]
        self.assertEqual(poses, [2] * 2 + [14] * 6 + [11] * 8 + [12] * 6 + [13] * 8 + [12] * 6)

    def test_walls_stop_and_platforms_are_one_way(self):
        rows = ["....#", "....#", "....#", "....#", ".---#", "....#", "....#", "#####"]
        states = self.run_hero(rows, [{"right"}] * 60)
        self.assertEqual(int(states[-1][0]), 64 - hero.HALF_WIDTH)
        states = self.run_hero(rows, [{"B"}] * 60)
        self.assertEqual(states[-1][1], 64)  # rose through the platform and landed on it

    def test_combo_and_charge(self):
        quiet: set = set()
        tap = [{"Y"}, quiet, {"Y"}] + [quiet] * 30
        poses = [f for *_, f in self.run_hero(self.OPEN, tap, hero.AZUKI)]
        self.assertEqual(poses[:17], [24] * 2 + [25] * 2 + [26] + [24] * 2 + [25] * 2 + [26] * 7 + [2])  # the second cuts the first short
        poses = [f for *_, f in self.run_hero(self.OPEN, [{"Y"}] * 40 + [quiet] * 3)]
        self.assertIn(44, poses)
        self.assertEqual(poses[-1], 38)

    def test_azuki_charge_and_release(self):
        held = [{"Y"}] * 40
        poses = [f for *_, f in self.run_hero(self.OPEN, held + [set()] * 45, hero.AZUKI)]
        self.assertEqual(poses[11:27], [29] * 6 + [42] * 3 + [43] * 2 + [42] * 3 + [43] * 2)
        self.assertEqual(set(poses[27:40]), {36, 44})
        self.assertEqual(poses[40:81], [28] * 6 + [37] * 4 + [29] * 30 + [2])

    def test_punching_while_running_slides(self):
        states = self.run_hero(self.OPEN, [{"right"}] * 20 + [{"right", "Y"}] * 10)
        self.assertTrue(12 < states[29][0] - states[19][0] < 15)  # slower and slower
        states = self.run_hero(self.OPEN, [{"Y"}] * 10)
        self.assertEqual(states[-1][0], 24)

    def test_crouch_and_drop_through_a_platform(self):
        rows = ["....."] * 4 + ["-----", ".....", ".....", "#####"]
        states = self.run_hero(rows, [{"down"}] * 5 + [{"down", "B"}] * 60, y=64)
        self.assertEqual(states[4], (24, 64, hero.RAITA.crouch))
        self.assertEqual([y for _, y, _ in states[5:12]], [64] * 7)  # hangs first
        self.assertEqual(states[-1][1], 112)
        states = self.run_hero(self.OPEN, [{"down"}] * 5 + [{"down", "B"}] * 20)
        self.assertLess(states[-1][1], 80)  # nothing to drop through: an ordinary jump

    def test_being_hurt_matches_the_measured_knockback(self):
        world = flat_world(["." * 16] * 7 + ["#" * 16], self.LEGEND)
        who = hero.Hero(hero.RAITA, 60, 112)
        for _ in range(5):
            who.update(frozenset(), world)
        self.assertTrue(who.hit(1))
        self.assertFalse(who.hit(1))
        states = []
        for _ in range(80):
            who.update(frozenset(), world)
            states.append((who.x, who.y, who.frame))
        self.assertEqual(who.health, hero.HEALTH - hero.CELL)
        self.assertAlmostEqual(112 - min(y for _, y, _ in states), 23, delta=1)
        self.assertAlmostEqual(states[-1][0] - 60, 65, delta=2)
        self.assertIn(hero.RAITA.lying, [f for *_, f in states])
        self.assertEqual(states[-1][1], 112)
        self.assertIn(states[-1][2], [frame for frame, _ in hero.RAITA.stand])


class RobotTests(unittest.TestCase):
    def setUp(self):
        self.world = flat_world(["." * 20] * 12 + ["#" * 20], HeroMovementTests.LEGEND)
        self.robot = enemies.Robot(200, 192)

    def run_robot(self, frames, target):
        states = []
        for _ in range(frames):
            self.robot.update(target, 192, self.world)
            states.append((self.robot.x, self.robot.y, self.robot.state))
        return states

    def test_guards_then_walks_then_punches(self):
        self.assertEqual(self.run_robot(enemies.Robot.STAND_FRAMES - 1, 100)[-1], (200, 192, "guard"))
        states = self.run_robot(60, 140)
        self.assertAlmostEqual(states[1][0] - states[11][0], 16.5, delta=0.1)
        self.assertIn("punch", [state for *_, state in states])
        self.assertGreater(states[-1][0], 140)

    def test_walks_to_and_fro_when_nobody_is_near(self):
        states = self.run_robot(1200, 5000)
        self.assertIn("turn", [state for *_, state in states])
        self.assertTrue(all(8 <= x < 313 for x, *_ in states))
        self.assertGreater(max(x for x, *_ in states) - min(x for x, *_ in states), 150)

    def test_an_ambush_waits_until_a_hero_is_near(self):
        self.robot = enemies.Ambush(184, 160)
        self.assertEqual({s for *_, s in self.run_robot(100, 40)}, {"hidden"})
        self.assertFalse(self.robot.solid)
        states = [s for *_, s in self.run_robot(120, 150)]
        self.assertEqual(states[0], "burst")
        self.assertIn("walk", states)

    def test_two_slashes_launch_it_as_measured(self):
        self.robot.hit(hero.AZUKI.hits[26].damage, 1)
        self.assertEqual(self.run_robot(enemies.HURT_FRAMES, 100)[-1][2], "guard")
        self.robot.hit(hero.AZUKI.hits[27].damage, 1)
        states = self.run_robot(100, 100)
        self.assertAlmostEqual(192 - min(y for _, y, _ in states), 59, delta=5)
        self.assertGreater(states[-1][0], 260)
        self.assertEqual(states[-1][2], "gone")

    def test_blast_spreads_and_ends(self):
        pieces = effects.blast(0, 0)
        for _ in range(16):
            for piece in pieces:
                piece.update()
        self.assertAlmostEqual(pieces[0].x, 42, delta=1)
        for _ in range(16):
            for piece in pieces:
                piece.update()
        self.assertTrue(all(piece.picture is None for piece in pieces))


class OtherEnemyTests(unittest.TestCase):
    def setUp(self):
        self.world = flat_world(["." * 40] * 12 + ["#" * 40], HeroMovementTests.LEGEND)

    def watch(self, enemy, frames, target):
        states, missiles = [], []
        for _ in range(frames):
            enemy.update(target, 192, self.world)
            states.append((enemy.x, enemy.y, enemy.state))
            missiles += enemy.missiles
        return states, missiles

    def test_spring_hops_as_measured_and_punches(self):
        spring = enemies.Spring(400, 192)
        states, _ = self.watch(spring, 60, 260)
        self.assertAlmostEqual(192 - min(y for _, y, _ in states), 75, delta=1)  # about 68 by eye in the video
        air = [x for x, _, state in states if state == "hop"]
        self.assertAlmostEqual(air[1] - air[5], 10, delta=0.1)  # 2.5 pixels a frame
        self.assertEqual(states[-1][2], "punch")

    def test_pickaxe_comes_down_where_the_hero_was_and_follows_the_measured_path(self):
        _, picks = self.watch(enemies.Soldier(400, 192), 30, 300)
        self.assertEqual(len(picks), 1)
        pick, heights = picks[0], []
        for _ in range(64):
            pick.update()
            heights.append(192 - pick.y)
        self.assertAlmostEqual(pick.x, 292, delta=1)
        # Video B, 141.6 s: above the soldier's feet, every 4 frames from the first clear view.
        # Each was read by eye while the view moved, so compare the average.
        errors = [abs(h - seen) for h, seen in zip(heights[7::4], (59, 72, 78, 88, 88, 92, 90))]
        self.assertLess(sum(errors) / len(errors), 3)

    def test_gunner_aims_then_fires(self):
        states, balls = self.watch(enemies.Gunner(400, 192), 60, 300)
        self.assertEqual(len(balls), 1)
        self.assertLess(balls[0].speed_x, 0)

    def test_boss_arrives_attacks_and_falls_apart(self):
        if not HAS_ROM:
            self.skipTest("its poses are in the ROM")
        robot = boss.Boss()
        states, hurt = [], 0
        for _ in range(400):
            robot.update(40, 192, self.world)
            states.append(robot.state)
            hurt += bool(robot.harm)
        self.assertEqual([s for s in ("fall", "land", "stand", "walk", "strike") if s in states],
                         ["fall", "land", "stand", "walk", "strike"])
        self.assertTrue(hurt)
        self.assertEqual(len(robot.balls()), 30)
        self.assertLess(robot.x - 40, boss.NEAR + 9)
        robot.hit(boss.HEALTH, 1)
        self.assertFalse(robot.solid)
        for _ in range(700):
            robot.update(40, 192, self.world)
        self.assertEqual(robot.state, "gone")
        self.assertEqual(robot.balls(), [])



class RomGraphicsTests(unittest.TestCase):
    """Needs the real ROM; skipped without it."""

    def setUp(self):
        try:
            self.data = rom.load().data
        except rom.RomError as exc:
            self.skipTest(str(exc))

    def test_every_block_unpacks_up_to_the_next(self):
        starts = sorted({blocks.block_offset(self.data, n) for n in range(blocks.BLOCK_COUNT)})
        following = dict(zip(starts, starts[1:]))
        exact = 0
        for start in starts:
            end = blocks.unpack(self.data, start)[1]
            if start in following and self.data[start] != blocks.RAW:  # raw padding overlaps
                self.assertLessEqual(end, following[start])
                exact += end == following[start]
        self.assertGreater(exact, len(starts) - 12)

    def test_every_layer_loads_and_uses_only_its_palettes(self):
        infos = stages.layer_infos(self.data)
        self.assertEqual(len(infos), 74)
        for _, info in infos:
            with self.subTest(map=info.map):
                layer = stages.load_layer(self.data, info)
                slots = {w >> 10 & 7 for n in set(layer.cells) for w in layer.metatiles[n] if w & 0x3FF}
                if info.map != 182:  # also uses slot 0, not understood
                    self.assertTrue(slots <= {2, 3, 4} or slots <= {5, 6, 7}, slots)

    def test_enemy_frames_assemble(self):
        for enemy in sprites.ENEMIES:
            graphics = sprites.set_graphics(self.data, enemy)
            for i in range(enemy.count):
                sprites.read_frame(self.data, enemy, i)
            self.assertGreater(len(sprites.frame_pixels(graphics, sprites.read_frame(self.data, enemy, 0))), 100)

    def test_robot_palette_matches_colours_measured_from_video(self):
        palette = decode_palette(self.data, sprites.ROBOT_PALETTE)
        # Averages of the orange suit and grey helmet, corrected for the video's muted range.
        for index, seen in {5: (234, 151, 0), 6: (159, 110, 0), 12: (90, 107, 95), 14: (178, 194, 217)}.items():
            for actual, measured in zip(palette[index], seen):
                self.assertAlmostEqual(actual, measured, delta=40)

    FLOATING = {  # or hang from the ceiling, wait in the water, or are hidden in a wall
        "Idol", "Orb", "Lamp", "Jet", "FireShape", "Cannon", "Collapse", "Fish", "Ambush",
        "Door", "Post", "Guillotine", "Saw",
    }

    def everybody(self, area, world):
        listed = [(p.kind, p.x, p.y) for p in placements.placements(self.data, area.map, world)]
        return [*area.enemies, *listed]

    def test_enemies_start_on_the_ground_and_every_area_has_a_way_out(self):
        maps = {info.map: info for _, info in stages.layer_infos(self.data)}
        for area in areas.AREAS:
            with self.subTest(area=area.name):
                world = hero.World(stages.load_layer(self.data, maps[area.map]), area.ground)
                there = self.everybody(area, world)
                for kind, x, y in there:
                    if issubclass(kind, museum.Door):
                        cells = kind(x, y).cells(world)
                        self.assertEqual(len(cells), 6 if kind is museum.Post else 4)
                        self.assertTrue(all(world.kind(c * 16, r * 16) == hero.SOLID for c, r in cells))
                for kind, x, y in there:
                    if issubclass(kind, museum.Door):
                        world.opened |= kind(x, y).cells(world)
                for kind, x, y in (*there, (None, *area.start)):
                    if any(movers.KINDS[mover[0]](*mover[1:]).under(x) for group in area.movers for mover in group if isinstance(mover, tuple)):  # rides a lift
                        continue
                    if kind and kind.__name__ in self.FLOATING:
                        continue
                    self.assertFalse(world.blocked(x, y), (kind, x, y))
                    self.assertEqual(world.floor(x, y, y), y, (kind, x, y))
                if area.level < 4 and not (area.boss or area.movers):  # crossings are tried in ForestTests
                    who = hero.Hero(hero.RAITA, *area.start)
                    for _ in range(5):
                        who.update(planner.NOTHING, world)
                    route = next(found for found in planner.Planner(world)._search(who) if found is not None)
                    self.assertTrue(route)

    def check_level_plays_itself(self, level, part=slice(None), start=None, until=None):
        """The computer gets through every area of the level, beating its bosses; its health is topped up."""
        scene = demo.DemoScene(rom.load(), level=level)
        screen = __import__("pygame").Surface(app.SCREEN)
        numbers = [i for i, area in enumerate(areas.AREAS) if area.level == level][part]
        scene.enter(numbers[0])
        if start:
            for who in scene.heroes:
                who.x, who.y = start
        visited, beaten = [scene.number], {}
        for i in range(20000):
            number = scene.number
            scene.update(frozenset())
            for who in scene.heroes:
                who.health = who.most
            if scene.number != number:
                visited.append(scene.number)
                if scene.number not in numbers:
                    break
            if until and who_is_there(scene, until):
                return
            beaten[scene.number] = max(beaten.get(scene.number, 0), sum(e.state == "gone" for e in scene.enemies))
            if i % 20 == 0:
                scene.draw(screen)
        self.assertIsNone(until, "never got there")
        self.assertEqual(visited, numbers + [(numbers[-1] + 1) % len(areas.AREAS)])
        for number in (n for n in numbers if areas.AREAS[n].enemies or areas.AREAS[n].boss):
            self.assertGreater(beaten[number], 0, areas.AREAS[number].name)

    def test_level_1_plays_itself(self):
        self.check_level_plays_itself(1)

    def test_level_2_plays_itself(self):
        self.check_level_plays_itself(2)

    def test_level_3_plays_itself_1(self):
        self.check_level_plays_itself(3, slice(0, 1))

    def test_level_3_plays_itself_2(self):
        self.check_level_plays_itself(3, slice(1, 2))

    def test_level_3_plays_itself_3(self):
        self.check_level_plays_itself(3, slice(2, 3))

    def test_level_3_plays_itself_4(self):
        self.check_level_plays_itself(3, slice(3, 4))

    CLOCKWORK_LANDING = (720, 384)  # half way: the search for its route takes long, so the halves are tested side by side

    def test_level_3_plays_itself_5(self):
        self.check_level_plays_itself(3, slice(4, 5), until=self.CLOCKWORK_LANDING)

    def test_level_3_plays_itself_7(self):
        self.check_level_plays_itself(3, slice(4, 5), start=self.CLOCKWORK_LANDING)

    def test_level_3_plays_itself_6(self):
        self.check_level_plays_itself(3, slice(5, 7))

    def check_area_plays_itself(self, number, start=None):
        """The computer gets through one area; its health is topped up, for this is about the way, not the fight."""
        scene = demo.DemoScene(rom.load())
        scene.enter(number)
        for enemy in scene.enemies:
            if isinstance(enemy, palace.Meke):  # only a charge shot from a rocket reaches him: it would take minutes
                enemy.health = 300
        if start:
            for who in scene.heroes:
                who.x, who.y = start
        screen = hd.HdScreen(app.SCREEN)
        for i in range(60 * 150):
            scene.update(frozenset())
            for who in scene.heroes:
                who.health = who.most
            if i % 30 == 0:
                scene.draw(screen)
            if scene.leaving:
                break
        self.assertTrue(scene.leaving and not scene.over, areas.AREAS[number].name)
        if areas.AREAS[number].boss:
            self.assertTrue(all(e.state in ("dead", "gone") for e in scene.enemies if e.is_boss))

    def test_enemies_at_the_edge_of_the_wide_view_come_alive(self):
        scene = demo.DemoScene(rom.load())
        for enemy in [e for e in scene.enemies if type(e) is enemies.Robot]:
            x, y = enemy.x, enemy.y
            for hero_x in (x - 190, x + 190):
                if scene.world.floor(hero_x, y, y) != y or scene.world.blocked(hero_x, y):
                    continue
                for who in scene.heroes:
                    who.x, who.y = hero_x, y
                scene.camera = [int(x) + 500, scene.camera[1]]
                for _ in range(60):
                    scene._update_enemy(enemy)
                self.assertEqual((enemy.x, enemy.state), (x, "guard"))
                scene.camera = [int(hero_x) - app.SCREEN[0] // 2, scene.camera[1]]
                for _ in range(60):
                    scene._update_enemy(enemy)
                self.assertNotEqual(enemy.x, x)
                return
        self.fail("no robot found to try it on")

    def test_camera_stops_at_the_ends_and_areas_can_be_skipped(self):
        scene = demo.DemoScene(rom.load())
        for number in range(len(areas.AREAS)):
            scene.enter(number)
            for who in scene.heroes:
                self.assertFalse(scene.world.blocked(who.x, who.y), scene.area.name)
            if scene.area.moving:  # there the ground runs by itself
                continue
            for x in (0, 300, scene.world.width):
                scene.heroes[0].x = x
                for _ in range(1000):
                    scene._move_camera(scene.heroes[0])
                expected = max(scene.area.left or 0, min(scene.right - app.SCREEN[0], x - app.SCREEN[0] // 2))
                self.assertEqual(scene.camera[0], expected)
        scene.enter(0)
        scene.update(frozenset({"right"}))
        self.assertFalse(scene.playing_itself)
        scene.talks = []
        scene.update(frozenset())
        scene.update(frozenset({"R"}))
        self.assertEqual(scene.number, 1)


@unittest.skipUnless(HAS_ROM, "needs the ROM")
class LosingTests(unittest.TestCase):
    def setUp(self):
        self.scene = demo.DemoScene(rom.load())
        self.scene.playing_itself = False
        self.scene.enemies = []
        self.run_frames(30)

    def run_frames(self, count, held=frozenset()):
        for _ in range(count):
            self.scene.update(held)

    def test_continuing_costs_a_credit(self):
        scene = self.scene
        scene.heroes[0].health = 0
        self.run_frames(2)
        self.assertTrue(scene.out[0])
        self.assertEqual(scene.count(0), 10)
        self.run_frames(60)
        self.assertEqual(scene.count(0), 9)
        self.run_frames(1, frozenset({"start"}))
        self.assertEqual((scene.out[0], scene.credits, scene.scores[0]), (0, demo.CREDITS - 1, 1))
        self.run_frames(60)
        self.assertEqual(scene.heroes[0].health, hero.HEALTH)

    def test_counting_down_to_game_over_and_a_new_game(self):
        scene = self.scene
        scene.enter(1)
        scene.scores = [500, 0]
        scene.heroes[0].health = 0
        self.run_frames(11 * demo.COUNT_FRAMES + 5)
        self.assertTrue(scene.over)
        self.assertEqual(scene.song, demo.OVER_SONG)
        self.run_frames(demo.OVER_FRAMES + demo.FADE_FRAMES + 5)
        self.assertEqual((scene.over, scene.number, scene.scores, scene.credits), (0, 0, [0, 0], demo.CREDITS))
        self.assertEqual([who.health for who in scene.heroes], [hero.HEALTH] * 2)

    def test_game_over_starts_the_same_level_again(self):
        self.scene.enter(len(areas.LEVEL_1) + 2)
        self.scene.over = demo.OVER_FRAMES
        self.run_frames(demo.FADE_FRAMES + 5)
        self.assertEqual((self.scene.over, self.scene.number), (0, len(areas.LEVEL_1)))

    def test_kage_comes_down_from_his_ledge(self):
        scene = self.scene
        scene.enter(next(i for i, area in enumerate(areas.AREAS) if area.name == "pit head"))
        scene.talks = []
        kage = next(enemy for enemy in scene.enemies if enemy.is_boss)
        for _ in range(300):
            kage.update(236, 384, scene.world)
        self.assertGreater(kage.y, 330)

    def test_beating_a_boss_pays_both_heroes(self):
        scene = self.scene
        scene.enter(next(i for i, area in enumerate(areas.AREAS) if area.name == "octopus"))
        scene.talks, scene.told = [], True
        for enemy in scene.enemies:
            enemy.state = "gone"
        self.run_frames(demo.BONUS["octopus"] // demo.BONUS_STEP + 5)
        self.assertEqual(scene.scores, [demo.BONUS["octopus"]] * 2)
        self.assertLessEqual(set(demo.BONUS), {area.name for area in areas.AREAS if area.boss})

    def test_no_credits_left_is_game_over(self):
        self.scene.credits = 0
        self.scene.heroes[0].health = 0
        self.run_frames(demo.COUNT_FRAMES + 5, frozenset())
        self.assertTrue(self.scene.over)

    def test_partner_comes_back_free(self):
        self.scene.heroes[1].health = 0
        self.run_frames(2)
        self.assertTrue(self.scene.out[1])
        self.run_frames(6 * demo.COUNT_FRAMES)
        self.assertEqual((self.scene.out[1], self.scene.credits), (0, demo.CREDITS))

    def test_a_player_starts_afresh_and_can_pause(self):
        scene = demo.DemoScene(rom.load())
        for _ in range(900):
            scene.update(frozenset())
        scene.update(frozenset({"right"}))
        self.assertEqual((scene.playing_itself, scene.heroes[0].x), (False, areas.LEVEL_1[0].start[0]))
        scene.talks = []
        scene.update(frozenset())
        scene.update(frozenset({"start"}))
        x = scene.heroes[0].x
        for _ in range(30):
            scene.update(frozenset({"right"}))
        self.assertEqual(scene.heroes[0].x, x)
        scene.update(frozenset({"start"}))
        for _ in range(30):
            scene.update(frozenset({"right"}))
        self.assertGreater(scene.heroes[0].x, x + 40)

    def test_items(self):
        scene, kinds = self.scene, {kind.name: kind for kind in items.KINDS}
        who = scene.heroes[0]
        for name, before, after, points in (("COIN", 10, 10, 200), ("AKADEN", 8, 16, 0), ("KURODEN", 1, 32, 0),
                                            ("AKADEN", 32, 32, 500), ("DIAMOND", 10, 10, 10000)):
            who.health, scene.scores = before, [0, 0]
            scene.items = [items.Item(kinds[name], who.x, who.y)]
            self.run_frames(60)
            self.assertEqual((who.health, scene.scores[0], scene.items), (after, points, []), name)
            self.assertEqual(scene.names[0][0], name)

    def test_points_make_the_life_bar_longer_and_fill_it(self):
        scene, who = self.scene, self.scene.heroes[0]
        who.health, scene.scores = 8, [49999, 0]
        self.run_frames(1)
        self.assertEqual((who.most, who.health), (hero.HEALTH, 8))
        scene.scores = [150000, 0]
        self.run_frames(2)
        self.assertEqual((who.most, who.health), (hero.HEALTH + 2 * hero.CELL,) * 2)
        scene.enter(1)
        self.assertEqual(scene.heroes[0].most, hero.HEALTH + 2 * hero.CELL)

    def test_every_enemy_leaves_what_the_list_says(self):
        for number, area in enumerate(areas.AREAS):
            self.scene.enter(number)
            for enemy in self.scene.enemies:
                if enemy.painter == "sprites" and not enemy.is_boss:
                    self.assertIsNotNone(items.left_behind(enemy.leaves, False), (area.name, enemy))
        self.assertEqual([items.left_behind(n, weak).name for n in (5, 0) for weak in (False, True)],
                         ["COIN", "COIN", "COIN", "AKADEN"])

    def test_items_fall_to_the_floor_and_vanish(self):
        item = items.Item(items.KINDS[0], 300, 300)
        self.scene.items = [item]
        self.run_frames(120)
        self.assertEqual(self.scene.world.floor(item.x, item.y, item.y), item.y)
        self.run_frames(items.GONE_AFTER)
        self.assertEqual(self.scene.items, [])


class MuseumTests(unittest.TestCase):
    def setUp(self):
        self.world = flat_world(["." * 40] * 12 + ["#" * 40], HeroMovementTests.LEGEND)

    def watch(self, enemy, frames, target):
        states, missiles = [], []
        for _ in range(frames):
            enemy.update(target, 192, self.world)
            states.append(enemy.state)
            missiles += enemy.missiles
        return states, missiles

    def test_dinosaur_walks_up_and_breathes_fire_that_goes_out(self):
        states, flames = self.watch(museum.Dinosaur(400, 192), 200, 280)
        self.assertLess(states.index("walk"), states.index("fire"))
        self.assertTrue(len(flames) > 5 and all(f.kind == "flame" and f.speed_x < 0 for f in flames))
        for _ in range(40):
            flames[0].update()
        self.assertTrue(flames[0].over)

    def test_pot_comes_up_spits_and_goes_back(self):
        states, bubbles = self.watch(museum.Pot(400, 192), 300, 350)
        self.assertEqual((len(bubbles), {b.speed_x for b in bubbles}), (6, {-1.0, 1.0}))  # two in each round
        pot = museum.Pot(400, 192)
        heights = [pot.update(350, 192, self.world) or pot.up for _ in range(pot.PERIOD * 2)]
        self.assertEqual((min(heights), max(heights), heights[pot.PERIOD - 1]), (0, pot.RISE, 0))

    def test_idol_floats_and_whirls(self):
        idol = museum.Idol(400, 130)
        states, _ = self.watch(idol, 600, 330)
        self.assertEqual({"guard", "faster", "whirl", "slower"}, set(states))
        self.assertEqual(idol.y, 130)  # it only goes sideways
        idol.hit(100, 1)
        self.assertEqual(self.watch(idol, 3, 330)[0][-1], "gone")

    def test_ninja_attacks_stays_inside_and_can_be_beaten(self):
        ninja = museum.Ninja(400, 100)
        states, _ = self.watch(ninja, 900, 250)
        self.assertTrue({"run", "leap", "wind", "lunge", "recover"} <= set(states))
        self.assertTrue(8 <= ninja.x <= 632)
        while not ninja.solid:
            self.watch(ninja, 1, 250)
        ninja.heavy = False
        ninja.hit(60, 1)
        self.assertTrue(ninja.state == "flinch" and ninja.solid)
        ninja.heavy = True
        ninja.hit(90, 1)
        self.assertTrue(ninja.state == "knocked" and not ninja.solid)
        states, _ = self.watch(ninja, 100, 250)
        self.assertLess(states.index("lying"), states.index("land"))  # gets up again
        ninja.hit(ninja.health, 1)
        self.assertEqual(self.watch(ninja, 300, 250)[0][-1], "gone")

    def test_octopus_and_its_necks(self):
        octopus = museum.Octopus(300, 192)
        spat, heights, states = 0, [], set()
        for _ in range(900):
            for part in (octopus, *octopus.helpers):
                part.update(200, 192, self.world)
                spat += len(part.missiles)
            heights.append(octopus.y)
            states.add(octopus.state)
        self.assertEqual((min(heights), max(heights)), (octopus.TOP, octopus.BOTTOM))
        self.assertEqual(states, {"rise", "up", "sink", "hidden"})
        self.assertTrue(spat and spat % 4 == 0)
        neck, kinds = octopus.helpers[0], []
        for _ in range(3):  # a beaten one is replaced by the next kind
            kinds.append(neck.kind)
            neck.hit(neck.full, 1)
            while neck.state == "dead":
                neck.update(200, 192, self.world)
        self.assertEqual((kinds, neck.state), (["dragon", "drill", "sign"], "gone"))
        self.assertEqual(octopus.health, octopus.full)
        octopus.hit(octopus.full, 1)
        for _ in range(200):
            for part in (octopus, *octopus.helpers):
                part.update(200, 192, self.world)
        self.assertEqual({part.state for part in (octopus, *octopus.helpers)}, {"gone"})



@unittest.skipUnless(HAS_ROM, "needs the ROM")
class TalkTests(unittest.TestCase):
    def setUp(self):
        self.data = rom.load().data

    def test_every_talk_runs_to_its_end_and_can_be_drawn(self):
        starts = [*talks.BEFORE.values(), *talks.AFTER.values(), talks.AT_THE_END]
        starts += [start for several in talks.BETWEEN.values() for start, _ in several]
        painter = talks.TalkPainter(self.data)
        for start in starts:
            for heroes in (1, 2, 3):
                script = talks.Script(self.data, start, heroes)
                self.assertTrue(script.finished, (hex(start), heroes))
            self.assertTrue(script.said or start == 0xBDA6, hex(start))  # nobody speaks in that one
            for say in script.said:
                self.assertIsNotNone(say.face)
                self.assertLessEqual(len(say.lines), talks.LINES)
                self.assertIn(say.at, english.TALKS)
                for line in say.lines:
                    self.assertLessEqual(len(line), talks.COLUMNS)
                    self.assertTrue(all(painter.letter(code) for code in line))

    def test_areas_named_in_the_talks_exist(self):
        names = {area.name for area in areas.AREAS}
        self.assertLessEqual({*talks.BEFORE, *talks.AFTER, *talks.BETWEEN}, names)
        self.assertLessEqual(set(talks.AFTER), {area.name for area in areas.AREAS if area.boss})

    def test_the_english_fits_the_window_and_its_letters(self):
        writer = text.TextPainter(self.data)
        for line in english.TALKS.values():
            self.assertLessEqual(len(textwrap.wrap(line, talks.ENGLISH_COLUMNS)), talks.ENGLISH_LINES, line)
            for letter in set(line.upper()) - {" "}:
                picture = pygame.Surface((8, 8))
                writer.write(picture, letter, 0, 0)
                self.assertTrue(any(picture.get_at((x, y))[0] for x in range(8) for y in range(8)), (letter, line))

    def scene(self, name="boss", heroes=3):
        play = demo.DemoScene(rom.load())
        play.start(two_players=heroes == 3)
        if heroes == 2:
            play._change_hero()
        play.enter(next(i for i, area in enumerate(areas.AREAS) if area.name == name))
        return play

    def test_the_language_can_be_changed(self):
        play = self.scene()
        while not play.talks[0].showing:
            play.update(frozenset())
        say = play.talks[0].say
        try:
            self.assertIsInstance(say.shown_lines()[0], str)
            talks.language.english = False
            self.assertEqual(say.shown_lines(), say.lines)
        finally:
            talks.language.english = True

    def test_a_scene_hurries_and_can_be_left_out(self):
        talk = self.scene().talks[0]
        while not talk.showing:
            talk.update(frozenset())
        first = talk.say
        talk.update(frozenset({"Y"}))
        self.assertGreaterEqual(talk.shown, sum(map(len, first.shown_lines())))
        talk.update(frozenset({"Y"}))
        frames = 0
        while talk.say is first:
            talk.update(frozenset())
            frames += 1
        self.assertLess(frames, 40)
        talk.update(frozenset({"start"}))
        self.assertTrue(talk.done)
        self.assertTrue(all(who.grounded for who in talk.actors.values() if who.slot in (stage.RAITA, stage.AZUKI)))

    def check_scenes(self, heroes):
        """Every scene says all it has to say, knows all its orders and ends, whoever is there."""
        screen = hd.HdScreen(app.SCREEN)
        for name in dict.fromkeys(area.name for area in areas.AREAS):
            play = self.scene(name, heroes)
            scenes = play.talks + ([play._scene_here(talks.AFTER[name])] if name in talks.AFTER else [])
            for scene in scenes:
                heard, frames = [], 0
                while not scene.done:
                    scene.update(())
                    if scene.showing and scene.say not in heard[-1:]:
                        heard.append(scene.say)
                    if frames % 90 == 0:
                        play.talks = [scene]
                        play.arrived = 100
                        play.draw(screen)
                    frames += 1
                    self.assertLess(frames, 60 * 60, hex(scene.start))
                self.assertFalse(scene.unknown, hex(scene.start))
                expected = [say.at for say in talks.Script(self.data, scene.start, heroes).said if any(say.lines)]
                self.assertEqual([say.at for say in heard], expected, hex(scene.start))

    def test_scenes_with_raita(self):
        self.check_scenes(1)

    def test_scenes_with_azuki(self):
        self.check_scenes(2)

    def test_scenes_with_both(self):
        self.check_scenes(3)

    def test_after_a_level_comes_the_sign_then_the_talk_then_the_next_level(self):
        play = self.scene()
        play.talks = []
        order = []
        for enemy in play.enemies:
            enemy.state = "gone"
        for _ in range(60 * 60):
            play.update(frozenset())
            now = "talk" if play.talks else "sign" if demo.SIGN[0] < play.cleared < demo.SIGN[1] else ""
            if now and now not in order[-1:]:
                order.append(now)
            if play.area.name != "boss":
                break
        self.assertEqual((order[:2], play.area.level), (["sign", "talk"], 2))

    def test_nobody_moves_during_a_talk_and_the_demo_has_none(self):
        scene = demo.DemoScene(rom.load())
        number = next(i for i, area in enumerate(areas.AREAS) if area.name == "roof")
        scene.enter(number)
        self.assertEqual(scene.talks, [])
        scene.playing_itself = False
        scene.enter(number)
        before = scene.heroes[0].x, scene.enemies[0].x, scene.enemies[0].y
        for _ in range(100):
            scene.update(frozenset({"right"}))
        self.assertEqual((scene.heroes[0].x, scene.enemies[0].x, scene.enemies[0].y), before)
        scene.update(frozenset({"start"}))
        for _ in range(30):
            scene.update(frozenset({"right"}))
        self.assertGreater(scene.heroes[0].x, before[0])


class SpecialMoveTests(unittest.TestCase):
    """On a long floor, without the ROM."""

    def setUp(self):
        layer = type("Layer", (), {"collision": b"", "width": 100, "height": 20, "info": None})()
        self.world = hero.World(layer, ((0, 1600, 192),))

    def fighter(self, moves):
        who = hero.Hero(moves, 400, 192)
        who.grounded = True
        who.update(frozenset(), self.world)
        return who

    def press(self, who, *steps):
        for buttons, frames in steps:
            for _ in range(frames):
                who.update(frozenset(buttons.split()), self.world)

    def test_raitas_rising_blow_needs_forward_down_forward(self):
        who = self.fighter(hero.RAITA)
        self.press(who, ("right", 5), ("down", 4), ("right down", 3), ("right down Y", 1))
        self.assertEqual((who.frame, who.grounded), (42, False))
        self.assertEqual((who.attack.damage, who.attack.heavy), (100, True))
        x = who.x
        self.press(who, ("", 16))
        self.assertGreater(192 - who.y, 35)
        self.assertGreater(who.x, x + 12)
        self.press(who, ("", 60))
        self.assertEqual((who.frame in (1, 2, 3), who.grounded), (True, True))
        who = self.fighter(hero.RAITA)
        self.press(who, ("right", 5), ("right down", 2), ("down", 3), ("right down", 3), ("right", 2), ("right Y", 1))
        self.assertEqual((who.frame, who.grounded), (42, False))
        for moves, steps in ((hero.RAITA, (("right", 5), ("down", 20), ("right", 3))), (hero.RAITA, (("right", 9),)),
                             (hero.AZUKI, (("right", 5), ("down", 4), ("right", 3)))):
            who = self.fighter(moves)
            self.press(who, *steps, ("right Y", 1))
            self.assertTrue(who.grounded, steps)

    def test_azukis_dash_is_a_second_press_in_the_air(self):
        who = self.fighter(hero.AZUKI)
        self.press(who, ("B", 8), ("Y", 1))
        self.assertEqual((who.frame, who.attack.damage), (35, 110))
        self.press(who, ("", 2))
        x, y = who.x, who.y
        self.press(who, ("left Y", 1), ("", 8))
        self.assertEqual((who.x, who.facing, who.frame), (x - 27, -1, 38))
        self.assertLess(who.y - y, 16)
        self.press(who, ("", 60))
        self.assertEqual((who.frame in (1, 2, 3), who.grounded), (True, True))

    def test_the_row_of_blows_goes_on_only_when_they_land(self):
        for lands, expected in ((True, [60, 60, 88, 365, 60]), (False, [60] * 5)):
            who, seen, swing = self.fighter(hero.RAITA), [], None
            for i in range(120):
                self.press(who, ("Y" if i % 2 else "", 1))
                if who.attack and who.swing != swing:
                    swing = who.swing
                    seen.append(who.attack.damage)
                    if lands:
                        who.hit_something()
            self.assertEqual(seen[:5], expected)

    def test_a_jump_is_as_high_as_the_button_is_held_long(self):
        heights = []
        for frames in (1, 5, 11, 30):
            who, top = self.fighter(hero.RAITA), 192
            who.full_jumps = False
            for i in range(80):
                self.press(who, ("B" if i < frames else "", 1))
                top = min(top, who.y)
            heights.append(192 - top)
        self.assertEqual(heights, sorted(heights))
        self.assertLess(heights[0], 30)
        self.assertGreater(heights[3], 64)
        self.assertGreater(heights[3], heights[2])

    def test_blows_while_crouching(self):
        for moves, frame, damage in ((hero.RAITA, 31, 90), (hero.AZUKI, 31, 70)):
            who = self.fighter(moves)
            self.press(who, ("down", 10), ("down Y", 1))
            seen = []
            while who._attack:
                self.press(who, ("down", 1))
                self.assertTrue(who.low or not who._attack)
                seen += [who.attack.damage] if who.attack else []
            self.assertEqual((moves.hits[frame].damage, set(seen)), (damage, {damage}))
            self.press(who, ("down", 1))
            self.assertEqual((who.frame, who.x), (moves.crouch, 400))

    def test_a_blow_in_the_air_ends_when_it_lands_on_somebody(self):
        who = self.fighter(hero.RAITA)
        self.press(who, ("B", 8), ("Y", 1))
        self.assertTrue(who.attack)
        who.hit_something()
        self.press(who, ("", 1))
        self.assertIsNone(who.attack)

    def test_joint_attacks(self):
        for moves in (hero.RAITA, hero.AZUKI):
            who = self.fighter(moves)
            self.press(who, ("Y", 60))
            self.assertTrue(who.charging)
            who.loaded = hero.LOADED_FRAMES
            self.press(who, ("Y", 5), ("", 1))
            x, beams = who.x, 0
            while who._attack:
                self.press(who, ("", 1))
                beams += who.beam_ready
            if moves is hero.RAITA:
                self.assertAlmostEqual(who.x - x, hero.RUSH_X * hero.RUSH_FRAMES, delta=8)
                self.assertEqual(moves.hits[39].damage, 780)
            else:
                self.assertIn(beams, (9, 10))
            self.assertEqual(who.loaded, 0)
            who = self.fighter(moves)
            self.press(who, ("Y", 60))
            who.loaded = 3
            self.press(who, ("Y", 5), ("", 3))
            self.assertIs(who._attack, moves.release)

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_a_shot_is_caught_only_by_a_charging_partner(self):
        scene = demo.DemoScene(rom.load())
        scene.enter(0)
        for charging in (False, True):
            scene.enemies, scene.shots = [], []
            first, second = scene.heroes
            second.x, second.y, second._charging = first.x + 60, first.y, charging
            scene.shots = [effects.Shot(first.x + 24, first.y - 17, 1)]
            scene.shots[0].owner = 0
            for _ in range(9):
                scene._fight()
            self.assertEqual((bool(second.loaded), bool(scene.shots)), (charging, not charging))


class ContactTests(unittest.TestCase):
    """A blow is a point, and it lands inside a box."""

    def setUp(self):
        self.world = flat_world(["." * 40] * 12 + ["#" * 40], HeroMovementTests.LEGEND)

    def test_a_blow_lands_only_inside_the_box(self):
        robot = enemies.Robot(100, 192)
        self.assertEqual(contact.boxes_of(robot), [(90, 162, 20, 30)])
        for x, y, lands in ((91, 180, True), (110, 192, True), (90, 180, False), (111, 180, False), (100, 162, False)):
            self.assertEqual(contact.inside(contact.boxes_of(robot), x, y), lands, (x, y))

    def test_a_hero_who_crouches_is_smaller(self):
        who = hero.Hero(hero.RAITA, 100, 192)
        self.assertTrue(contact.struck(who, 100, 170))
        who._crouching = True
        self.assertFalse(contact.struck(who, 100, 170))
        self.assertTrue(contact.struck(who, 100, 180))

    def test_bodies_push_each_other_apart(self):
        who, robot = hero.Hero(hero.RAITA, 95, 192), enemies.Robot(105, 192)
        for _ in range(20):
            contact.push(who, robot, self.world)
        self.assertAlmostEqual(robot.x - who.x, 18, delta=0.2)

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_the_heroes_blows_are_those_in_the_rom(self):
        data = rom.load().data
        places = ((hero.RAITA, {26: (0x1816F, 0x18179), 28: (0x18183,), 30: (0x1818D,), 31: (0x18197,), 35: (0x181A1, 0x181AB),
                                42: (0x181B5, 0x181BF, 0x181C9), 39: (0x1824B,)}),
                  (hero.AZUKI, {26: (0x181D3, 0x181DD), 27: (0x181E7, 0x181F1), 31: (0x181FB,), 35: (0x18205, 0x1820F),
                                38: (0x18219, 0x18223, 0x1822D)}))
        for moves, frames in places:
            for frame, offsets in frames.items():
                attack = moves.hits[frame]
                self.assertEqual(set(attack.points), {struct.unpack_from("<hh", data, at) for at in offsets})
                self.assertEqual(attack.damage, sum({struct.unpack_from("<h", data, at + 4)[0] for at in offsets}))

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_mekes_rows_are_those_in_the_rom(self):
        data = rom.load().data
        word = lambda at: int.from_bytes(data[at : at + 2], "little")
        rows, at = [], 0x1E62E
        while word(at) != 0xFFFF and len(rows) < 3:
            row, place = [], 0x10000 + word(at)
            while word(place) != 0xFFFF:
                row.append((word(place), word(place + 2)))
                place += 4
            rows.append(tuple(row))
            at += 2
        self.assertEqual(tuple(rows), palace.Meke.ROWS)


class ForestTests(unittest.TestCase):
    def setUp(self):
        self.world = flat_world(["." * 40] * 12 + ["#" * 40], HeroMovementTests.LEGEND)

    watch = MuseumTests.watch

    def test_a_log_sinks_under_a_hero_and_comes_back(self):
        log = movers.Log(100, 160)
        self.world.movers = [log]
        who = hero.Hero(hero.RAITA, 130, log.top)
        who.grounded = True
        start = who.y
        for _ in range(20):
            self.world.step([who])
            who.update(planner.NOTHING, self.world)
            self.assertTrue(who.grounded)
            self.assertEqual(who.y, log.top)
        self.assertGreater(who.y, start + 15)
        for _ in range(60):
            self.world.step([])
        self.assertLess(log.top, 160 - 10)

    def test_a_lift_can_be_landed_on_and_carries_up_and_down(self):
        self.world.movers = [movers.Lift(124, 176)]
        who = hero.Hero(hero.AZUKI, 124, 60)
        heights = []
        for _ in range(movers.Lift.SWING_FRAMES * 2):
            self.world.step([who])
            who.update(planner.NOTHING, self.world)
            heights.append(who.y)
        self.assertEqual((min(heights[90:]), max(heights[90:])), (80, 161))

    def test_deep_water_and_pits(self):
        world = flat_world(["." * 10] * 5 + ["#" * 10], HeroMovementTests.LEGEND)
        self.assertFalse(world.deep(40, 60))
        self.assertTrue(world.deep(40, world.height + 1))

    def test_hedgehog_curls_up_and_bounces_at_the_hero(self):
        states, _ = self.watch(forest.Hedgehog(400, 192), 200, 300)
        self.assertLess(states.index("curl"), states.index("roll"))
        self.assertIn("guard", states[states.index("roll"):])

    def test_fish_leaps_and_puffs_up_at_the_top(self):
        fish = forest.Fish(300, 100)
        tops, states = [], []
        for _ in range(300):
            fish.update(280, 100, self.world)
            tops.append(fish.y)
            states.append(fish.state)
        first = states.index("puff")
        self.assertAlmostEqual(tops[first], fish.BELOW - 6 * 6 / 2 / fish.FALL, delta=4)
        self.assertEqual(states[first:].index("leap"), fish.SPIKES + 2 * fish.SWELL)
        self.assertGreater(max(tops[first:]), fish.BELOW)

    def test_a_plate_sets_off_its_spears_once_for_each_step(self):
        plate = forest.Plate(400, 192, ((480, 160, -1, 0), (320, 64, 0, 1)))
        self.assertFalse(self.watch(plate, 50, 300)[1])
        spears = self.watch(plate, 200, 400)[1]
        self.assertEqual([(s.speed_x, s.speed_y) for s in spears], [(-10.0, 0.0), (0.0, 10.0)])
        self.watch(plate, 5, 300)
        self.assertFalse(self.watch(plate, 50, 405)[1])  # it was not up again yet
        self.watch(plate, 7, 300)
        self.assertEqual(len(self.watch(plate, 50, 405)[1]), 2)

    def test_blades_drop_to_the_floor_one_after_the_other(self):
        first, second = palace.Guillotine(160, 100), palace.Guillotine(192, 100)
        fell = {}
        for _ in range(200):
            self.world.clock += 1
            for blade in (first, second):
                before = blade.falling
                blade.update(0, 0, self.world)
                if blade.falling and not before:
                    fell.setdefault(blade, []).append(self.world.clock)
                self.assertLess(blade.y, 192 + blade.FALL)
        self.assertEqual({b - a for a, b in zip(fell[first], fell[first][1:])}, {64})
        self.assertEqual(fell[second][0] - fell[first][0], 4)

    def test_a_hover_platform_glides_from_wall_to_wall(self):
        world = flat_world(["#" + "." * 18 + "#"] * 3, HeroMovementTests.LEGEND)
        hover = palace.Hover(160, 40)
        hover.settle(world)
        seen = [hover.step(False) or hover.x for _ in range(900)]
        self.assertAlmostEqual(min(seen), 16, delta=3)
        self.assertAlmostEqual(max(seen), 304 - hover.width, delta=3)

    def test_the_cannons_beam_strikes_robots_too(self):
        cannon = fortress.Cannon(600, 160)
        shone = 0
        for _ in range(200):
            cannon.update(100, 192, self.world)
            shone += cannon.harm_box is not None
        self.assertEqual(shone, cannon.HOLD)
        self.assertGreater(cannon.DAMAGE, enemies.HEALTH)

    def test_a_saw_turns_round_at_a_wall(self):
        saw = forest.Saw(100, 192)
        seen = [saw.update(0, 0, self.world) or saw.x for _ in range(900)]
        self.assertTrue(min(seen) < 20 and max(seen) > 620)

    def test_twins_change_shape_and_are_beaten_one_by_one(self):
        first = forest.Twins(250, 60)
        second = first.helpers[0]
        for twin in (first, second):
            states, missiles = self.watch(twin, 1500, 200)
            self.assertTrue({"land", "leap", "dart", "bird"} <= set(states))
            self.assertTrue(missiles and all(m.kind == "bomb" for m in missiles))
            self.assertTrue(8 <= twin.x <= 632)
        first.hit(first.full, 1)
        self.assertEqual(self.watch(first, 300, 250)[0][-1], "gone")
        self.assertNotEqual(second.state, "gone")

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_the_computer_crosses_the_ponds_and_the_lifts(self):
        for area in areas.LEVEL_3:
            if not area.movers:
                continue
            with self.subTest(area=area.name):
                scene = demo.DemoScene(rom.load(), level=3)
                number = areas.AREAS.index(area)
                scene.enter(number)
                scene.enemies = []
                for _ in range(3000):
                    scene.update(frozenset())
                    if scene.number != number:
                        break
                self.assertEqual(scene.number, number + 1)

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_falling_in_costs_a_cell_and_puts_the_hero_back(self):
        scene = demo.DemoScene(rom.load(), level=3)
        scene.playing_itself = False
        scene.enemies = []
        for _ in range(5):
            scene.update(frozenset())
        who = scene.heroes[0]
        safe = scene.footing[0]
        who.x, who.y = 320.0, 440.0  # the first pond
        for _ in range(60):
            scene.update(frozenset())
        self.assertEqual((who.health, who.x, who.y), (hero.HEALTH - hero.CELL, *safe))


class FireTests(unittest.TestCase):
    def test_a_ball_turns_back_at_a_wall(self):
        world = flat_world(["#" + "." * 10 + "#"] * 3, HeroMovementTests.LEGEND)
        orb = cave.Orb(100, 24, (-2, 0))
        seen = [orb.update(0, 0, world) or orb.x for _ in range(400)]
        self.assertTrue(min(seen) == 22 and max(seen) == 168)

    def test_shapes_turn_wait_and_grow(self):
        fire = fortress.FireShape(100, 100, ((0, 128), (128, 128)), 100, 0, 0, (("turn to", 64), ("wait", 10), ("size", 110)), 1)
        self.assertAlmostEqual(fire.points[0][1], 75)  # straight up; distances are halved
        for _ in range(64):
            fire.update(0, 0, None)
        self.assertAlmostEqual(fire.points[0][0], 125)
        for _ in range(20):
            fire.update(0, 0, None)
        self.assertEqual(fire.size, 110)
        self.assertIn(fire.step, (1, 3))

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_every_shape_in_the_rom_can_be_read_and_goes_on(self):
        data = rom.load().data
        for number in (2, 3, 4, 5, 8, 9):
            fire = fortress.FireShape(0, 0, *placements._shape(data, number))
            for _ in range(2000):
                fire.update(0, 0, None)
            self.assertTrue(4 < len(fire.points) < 40 and 40 < fire.size < 256, number)


class ControlsTests(unittest.TestCase):
    def setUp(self):
        import pygame

        pygame.init()  # keys have no names before
        self.pygame, self.controls = pygame, controls.Controls()

    def send(self, kind, **what):
        self.controls.event(self.pygame.event.Event(kind, **what))

    def test_holding_tapping_and_losing_the_window(self):
        pg = self.pygame
        self.send(pg.KEYDOWN, key=pg.K_RIGHT)
        self.send(pg.KEYDOWN, key=pg.K_z)
        self.send(pg.KEYUP, key=pg.K_z)  # shorter than a frame
        self.assertEqual(self.controls.frame(), {"right", "B"})
        self.assertEqual(self.controls.frame(), {"right"})
        self.send(pg.WINDOWFOCUSLOST)
        self.assertEqual(self.controls.frame(), set())

    def test_gamepad(self):
        class Pad:
            get_numbuttons, get_numaxes, get_numhats = lambda s: 8, lambda s: 2, lambda s: 1
            get_button, get_axis, get_hat = lambda s, i: i == 2, lambda s, i: (0.9, 0.1)[i], lambda s, i: (0, -1)

        self.controls.pads[0] = Pad()
        self.assertEqual(self.controls.frame(), {"Y", "right", "down"})

    def choose(self, player, device, action, kind, **what):
        self.controls.wait_for(player, device, action)
        self.assertTrue(self.controls.catch(self.pygame.event.Event(kind, **what)))

    def test_a_new_key_swaps_with_whatever_had_it(self):
        pg, mine = self.pygame, self.controls
        self.choose(0, "keyboard", "B", pg.KEYDOWN, key=pg.K_a)  # jump on what was attack
        self.send(pg.KEYDOWN, key=pg.K_a)
        self.assertEqual(mine.frame(), {"B"})
        self.send(pg.KEYUP, key=pg.K_a)
        self.send(pg.KEYDOWN, key=pg.K_z)
        self.assertEqual(mine.frame(), {"Y"})
        self.send(pg.KEYDOWN, key=pg.K_SPACE)
        self.assertEqual(mine.frame(), {"Y"})
        self.choose(1, "keyboard", "left", pg.KEYDOWN, key=pg.K_LEFT)  # from the other player
        self.assertEqual((mine.names(0, "keyboard", "left"), mine.names(1, "keyboard", "left")), ("J", "ARROW LEFT"))
        self.assertTrue(mine._right(mine.chosen))

    def test_any_row_of_changes_leaves_every_button_with_a_key(self):
        chance, pg = random.Random(3), self.pygame
        keys = [*controls.KEYS, *controls.SECOND_KEYS, pg.K_c, pg.K_v]
        for _ in range(600):
            player = chance.randrange(2)
            button = chance.choice(controls.ACTIONS[player])[1]
            if chance.random() < 0.5:
                self.choose(player, "keyboard", button, pg.KEYDOWN, key=chance.choice(keys))
            else:
                self.choose(player, "gamepad", button, pg.JOYBUTTONDOWN, instance_id=0, button=chance.randrange(12))
            self.assertTrue(self.controls._right(self.controls.chosen))

    def test_keys_of_the_game_itself_and_esc_are_not_taken(self):
        pg, before = self.pygame, [dict(player["keyboard"]) for player in self.controls.chosen]
        self.choose(0, "keyboard", "B", pg.KEYDOWN, key=pg.K_m)
        self.assertEqual(self.controls.message, "M IS TAKEN BY THE GAME")
        self.assertTrue(self.controls.waiting)
        self.assertTrue(self.controls.catch(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE)))
        self.assertIsNone(self.controls.waiting)
        self.assertEqual([player["keyboard"] for player in self.controls.chosen], before)

    def test_choices_are_kept_and_a_damaged_file_does_no_harm(self):
        pg = self.pygame
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "saves" / "controls.json"
            self.controls = controls.Controls(file)
            self.choose(1, "keyboard", "Y", pg.KEYDOWN, key=pg.K_c)
            self.choose(0, "gamepad", "B", pg.JOYAXISMOTION, instance_id=0, axis=5, value=0.9)
            later = controls.Controls(file)
            self.assertEqual(later.chosen, self.controls.chosen)
            self.assertEqual((later.names(1, "keyboard", "Y"), later.names(0, "gamepad", "B")), ("C", "RT"))
            whole = json.loads(file.read_text())
            for damage in ({"version": 9}, {"players": []}, {"players": [{}, {}]}, {"players": 3}, {"swapped": 1},
                           {"players": [whole["players"][0]] * 2}, {"players": [{**whole["players"][0], "gamepad": {"b": "B"}}, whole["players"][1]]}):
                file.write_text(json.dumps({**whole, **damage}))
                self.assertEqual(controls.Controls(file).chosen, controls.Controls().chosen, damage)
            file.write_text("[")
            self.assertEqual(controls.Controls(file).chosen, controls.Controls().chosen)

    def test_two_gamepads_have_their_own_buttons_and_change_places(self):
        class Pad:
            get_numbuttons, get_numaxes, get_numhats = lambda s: 12, lambda s: 0, lambda s: 0
            down = 0

            def get_button(self, number):
                return number == self.down

        pg, mine = self.pygame, self.controls
        mine.pads, mine.two = {0: Pad(), 1: Pad()}, True
        self.choose(1, "gamepad", "Y", pg.JOYBUTTONDOWN, instance_id=1, button=0)
        self.assertEqual((mine.second(), mine.frame()), (set(), set()))  # the button that was chosen is still down
        mine.pads[0].down = mine.pads[1].down = 11
        mine.frame()
        mine.pads[0].down = mine.pads[1].down = 0
        self.assertEqual((mine.frame(), mine.second()), ({"B"}, {"Y"}))
        mine.pads[1].down = 11
        mine.swapped = True
        self.assertEqual((mine.frame(), mine.second()), (set(), {"Y"}))

    def test_the_menu_can_always_be_used(self):
        pg = self.pygame
        self.choose(0, "keyboard", "B", pg.KEYDOWN, key=pg.K_UP)
        self.controls.menu(True)
        self.send(pg.KEYDOWN, key=pg.K_UP)
        self.assertEqual(self.controls.frame(), {"up"})
        self.controls.menu(False)
        self.assertEqual(self.controls.frame(), set())  # nobody jumps when it closes
        self.send(pg.KEYDOWN, key=pg.K_UP)
        self.assertEqual(self.controls.frame(), {"B"})


class SoundTests(unittest.TestCase):
    def test_brr(self):
        # shift 1, no filter: each 4-bit step stands for itself
        self.assertEqual(sound.decode_brr(bytes((0x11, 0x12, 0x7F, 0x80)) + bytes(5), 0)[0][:6], [1, 2, 7, -1, -8, 0])
        # filter 1 keeps 15/16 of the sample before
        self.assertEqual(sound.decode_brr(bytes((0xC5, 0x10)) + bytes(7), 0)[0][:3], [2048, 1920, 1800])

    def test_playing_a_sample(self):
        flat = [100] * 64
        self.assertEqual(len(sound.play_sample((flat, None), 1.0, 9999)), int(63 * sound.RATE / sound.SAMPLE_RATE))
        self.assertEqual(len(sound.play_sample((flat, 0), 1.0, 9999)), 9999)  # loops

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_tracks_loops_and_repeats(self):
        row = bytes((
            0xFC, 21, 60, 0, 12, 127, 64, 48, 12, 127,  # two notes at once
            0xF9, 62, 24, 25, 127, 0xFD, 64, 62 | 0x80, 0xF8, 2, 0xF9, 0, 10, 0xF8, 0, 0xFE,
        ))
        track, heard, tick = sound.Track(row, 0), [], 0
        while track.repeats is None:
            heard += [(tick, note, gate, bend) for note, gate, _, bend, *_ in track.notes(tick)]
            tick += 1
        self.assertEqual(heard, [
            (0, 60, 12, 0), (0, 64, 12, 0), (48, 62, 25, 0), (72, 62, 25, 64), (96, 62, 25, 64), (120, 62, 25, 64)])
        self.assertEqual((track.repeats, track.period), (144, 10))

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_instruments_drums_and_effects_come_from_the_rom(self):
        bank = sound.Bank(rom.load().data)
        self.assertAlmostEqual(bank.speed(bank.instrument(18, 72), 72, 0), 1)
        self.assertAlmostEqual(bank.speed(bank.instrument(18, 72), 72, 0x80), 0.5)
        self.assertEqual([bank.instrument(sound.DRUMS, note).slot for note in (36, 38, 42, 50, 69)], [2, 3, 6, 5, 11])
        for number in sound.EFFECTS.values():
            self.assertGreater(len(sound.render_effect(bank, number)), 4000)

    def test_envelope_rises_falls_and_holds(self):
        level = sound.envelope(0x8F, 0xE0, 32000)
        self.assertGreater(level[1], 0.99)
        self.assertGreater(level[-1], 0.85)
        self.assertLess(sound.envelope(0xFF, 0x2C, 32000)[-1], 0.3)

    def test_echo(self):
        gap = sound.ECHO_DELAY
        out = sound._echo([1000.0] + [0.0] * (gap * 3), gap * 3 + 1)
        self.assertEqual([round(out[i * gap]) for i in range(3)], [1000, 390, 98])
        self.assertEqual(sum(1 for value in out if value), 4)

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_brr_wraps_and_repeats(self):
        # three steps of 7 with filter 2 pass 15 bits, and come back from the other side as on the console
        loud = sound.decode_brr(bytes((0xC9, 0x77, 0x77)) + bytes(6), 0)[0]
        self.assertLess(min(loud), 0)
        self.assertLessEqual(max(map(abs, loud)), 16384)
        # a block that repeats without a filter is the same every time
        self.assertEqual(sound.decode_brr(bytes((0x13, 0x12)) + bytes(7), 0, 0)[1] % 16, 0)

    def test_tempo_is_rounded_to_the_timer(self):
        self.assertAlmostEqual(sound.tick_seconds(140), 71 / 8000)
        self.assertAlmostEqual(sound.tick_seconds(176), 56 / 8000)

    def test_songs_and_samples_fit_together(self):
        data = rom.load().data
        samples = sound.load_samples(data)
        self.assertEqual(len(sound.song_places(data)), 22)
        for number in range(22):
            song = sound.Song(data, number)
            for voice in song.voices:
                self.assertIn(voice.instrument.slot, samples)
                self.assertTrue(0 <= voice.start < song.end)
                self.assertTrue(voice.ended is None or voice.start <= voice.ended)
            for tick in range(0, song.end, 97):  # the chip has eight voices
                self.assertLessEqual(sum(v.start <= tick < (v.ended or song.end) for v in song.voices), sound.VOICES)
        pcm, loop = sound.render(data, 7)
        self.assertTrue(any(pcm) and 0 < loop < len(pcm) and len(pcm) % 4 == loop % 4 == 0)

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_player_makes_and_plays_a_song(self):
        import tempfile
        import time

        import pygame

        with tempfile.TemporaryDirectory() as folder:
            player = sound.Player(rom.load(), Path(folder))
            try:
                self.assertTrue(player.on)
                for _ in range(300):
                    player.update(7, ["pickup", "blast", "raita hurt"])
                    if player.repeat:
                        break
                    time.sleep(0.05)
                self.assertTrue(player.repeat and player.music.get_busy())
                player.update(None, [])
                self.assertFalse(player.music.get_busy())
            finally:
                player.close()
                pygame.quit()

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_the_remix_takes_over_where_the_song_is(self):
        import pygame

        with tempfile.TemporaryDirectory() as folder:
            player = sound.Player(rom.load(), Path(folder))
            plain, better = sound.song_file(Path(folder), 7), remix.remix_file(Path(folder), 7)
            player._make = lambda song: None
            try:
                sound.save_wave(plain, bytes(4 * sound.RATE * 3))
                plain.with_suffix(".loop").write_text(str(4 * sound.RATE))
                for _ in range(120):
                    player.update(7, [])
                self.assertEqual(player.playing, plain)
                sound.save_wave(better, bytes(4 * sound.RATE * 3))
                player.update(7, [])
                self.assertEqual(player.playing, better)
                self.assertAlmostEqual(player.place, 2.0, delta=0.05)
                self.assertAlmostEqual(player.music.get_sound().get_length(), 1.0, delta=0.05)  # what is left of it
                self.assertAlmostEqual(player.repeat.get_length(), 2.0, delta=0.01)
                player.switch()
                player.update(7, ["blast"])
                self.assertEqual(player.playing, plain)
                player.place = 10.5  # it has repeated: 1.5 seconds are left of its 3
                player.switch()
                player.update(7, [])
                self.assertAlmostEqual(player.music.get_sound().get_length(), 0.5, delta=0.05)
                player.update(8, [])
                self.assertIsNone(player.playing)
            finally:
                player.close()
                pygame.quit()

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_a_remix_is_as_long_and_as_loud_as_the_song(self):
        class Here:  # does the work of a pool in this process
            map = staticmethod(lambda work, jobs, size: [work(job) for job in jobs])
            starmap = staticmethod(lambda work, jobs: [work(*job) for job in jobs])

        data = rom.load().data
        plain, loop = sound.render(data, 10)
        mixed = remix.remix(data, 10, plain, loop, Here)
        self.assertEqual(len(mixed), len(plain))
        old, new = memoryview(plain).cast("h"), memoryview(mixed).cast("h")
        self.assertLess(max(map(abs, new)), 32768 - 60)
        self.assertAlmostEqual(remix.heard((new[::2], new[1::2])) / remix.heard((old[::2], old[1::2])), 1, delta=0.05)
        self.assertNotEqual(new[::2].tolist(), new[1::2].tolist())
        silent, loop = sound.render(data, 21)
        self.assertEqual(remix.remix(data, 21, silent, loop, Here), silent)

    def test_the_clear_filter_keeps_a_tone(self):
        tone = [1000 * math.sin(i / 3) for i in range(400)]
        out = remix.play_clear((tone, None), 0.5, 700)
        for i in range(100, 600):
            self.assertAlmostEqual(out[i], 1000 * math.sin(i / 6), delta=12)

    def test_voices_change_their_loudness_without_jumps(self):
        class Flat:
            samples = {5: ([1000] * 32, 0)}

        fading = sound.Instrument(5, 60, 0, 0x8F, 0xF2, 0, (), 0)
        out = sound.sound_of(Flat, fading, 60, ((0, 1.0),), 20000)
        self.assertLess(max(abs(a - b) for a, b in zip(out[10:], out[11:])), 2)


@unittest.skipUnless(HAS_ROM, "needs the ROM")
class HdTests(unittest.TestCase):
    @staticmethod
    def corner(colors=((200, 30, 30), (20, 20, 90))):
        """A small lopsided picture, and an HD drawing of it that is told apart from the enlarged one."""
        import pygame

        small = pygame.Surface((6, 4), pygame.SRCALPHA)
        small.fill(colors[0], (0, 0, 4, 2))
        small.fill(colors[1], (0, 2, 2, 2))
        return small

    def book(self):
        width, height, numbers, _ = hd.pattern(self.corner())
        key, _, view, _ = hd.upright(width, height, numbers)
        new = bytearray(hd.enlarged(width, height, view))
        spot = next(i for i, n in enumerate(new) if n == 1)
        new[spot] = 3  # the first pair
        return hd.ArtBook(hd.make_book({key: (width, height, view, [[1, 2]], bytes(new))})), spot

    def test_a_drawing_is_found_in_other_colours_and_mirrored(self):
        import pygame

        book, _ = self.book()
        for colors in (((200, 30, 30), (20, 20, 90)), ((10, 200, 30), (90, 220, 200))):
            straight = book.picture(self.corner(colors))
            self.assertEqual(straight.get_size(), (12, 8))
            middle = tuple((a + b) // 2 for a, b in zip(*colors))
            seen = [tuple(straight.get_at((x, y))[:3]) for x in range(12) for y in range(8)]
            self.assertEqual(seen.count(middle), 1)
            for across, down in ((True, False), (False, True), (True, True)):
                mirrored = book.picture(pygame.transform.flip(self.corner(colors), across, down))
                back = pygame.transform.flip(mirrored, across, down)
                for x in range(12):
                    for y in range(8):
                        self.assertEqual(back.get_at((x, y))[:3], straight.get_at((x, y))[:3])

    def test_unknown_pictures_are_enlarged_and_a_damaged_book_is_refused(self):
        import pygame

        book, _ = self.book()
        other = pygame.Surface((5, 5), pygame.SRCALPHA)
        other.fill((9, 9, 9), (1, 1, 2, 2))
        self.assertIsNone(book.picture(other))
        screen = hd.HdScreen((20, 20), book)
        screen.blit(other, (3, 4))
        self.assertEqual(screen.surface.get_at((9, 11))[:3], (9, 9, 9))
        with self.assertRaises(ValueError):
            hd.ArtBook(b"something else")

    def test_the_screen_can_be_clipped(self):
        screen = hd.HdScreen((20, 20))
        old = screen.get_clip()
        screen.set_clip((0, 0, 10, 20))
        self.assertEqual(tuple(screen.get_clip()), (0, 0, 10, 20))
        screen.fill((255, 255, 255))
        screen.set_clip(old)
        self.assertEqual(screen.surface.get_at((25, 5))[:3], (0, 0, 0))
        self.assertEqual(screen.surface.get_at((15, 5))[:3], (255, 255, 255))

    @unittest.skipUnless(hd.BOOK.exists(), "no book of HD drawings here")
    def test_the_book_knows_the_scenery_and_the_enemies(self):
        book = hd.load_book()
        scene = demo.DemoScene(rom.load())
        for number in (0, 11, 23, 31):
            scene.enter(number)
            for layer in (scene.front, scene.back):
                for cell in range(layer.layer.width):
                    tile = layer.metatile(layer.layer.cell(cell, layer.layer.height // 2))
                    if hd.pattern(tile)[3]:
                        self.assertIsNotNone(book.picture(tile), (number, cell))

    @classmethod
    def setUpClass(cls):
        import pygame

        pygame.display.init()
        pygame.display.set_mode((10, 10))
        cls.rom = rom.load()

    def test_patch_gives_the_drawing_back(self):
        raita = sprites.HEROES[0]
        width, height, numbers = hd.frame_numbers(self.rom.data, raita, 0)
        new = bytearray(hd.enlarged(width, height, numbers))
        new[0], new[5] = 3, 16  # one palette colour and one in between
        art = hd.HdArt(self.rom.data, hd.make_patch(self.rom.data, {raita: ([[1, 2]], {0: bytes(new)})}))
        palette = [(i * 10, 0, 0) for i in range(16)]
        picture = art.picture(raita, 0, palette)
        self.assertEqual(picture.get_size(), (width * 2, height * 2))
        self.assertEqual(picture.get_at((0, 0))[:], (30, 0, 0, 255))
        self.assertEqual(picture.get_at((5, 0))[:], (15, 0, 0, 255))
        self.assertIsNone(art.picture(raita, 1, palette))
        with self.assertRaises(ValueError):
            hd.HdArt(self.rom.data, b"something else")

    def test_without_new_art_the_picture_is_the_same(self):
        import pygame

        scene = demo.DemoScene(self.rom, 3)
        scene.painter.art = None
        plain, large = pygame.Surface(app.SCREEN), hd.HdScreen(app.SCREEN)
        for _ in range(4):
            for _ in range(60):
                scene.update(frozenset())
            scene.draw(plain)
            scene.draw(large)
            small = pygame.transform.scale(large.surface, app.SCREEN)
            self.assertEqual(pygame.image.tobytes(small, "RGB"), pygame.image.tobytes(plain, "RGB"))


@unittest.skipUnless(HAS_ROM, "needs the ROM")
class TitleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rom = rom.load()

    def press(self, scene, *buttons):
        scene.update(frozenset(buttons))
        scene.update(frozenset())

    def wait(self, scene, frames):
        for _ in range(frames):
            scene.update(frozenset())

    def picture(self, scene):
        import pygame

        screen = pygame.Surface(app.SCREEN)
        scene.draw(screen)
        return pygame.image.tobytes(screen, "RGB")

    def at_title(self):
        scene = game.GameScene(self.rom)
        scene.opening, scene.title = None, title.TitleScene(self.rom)
        return scene

    def test_opening_plays_to_the_title_and_can_be_skipped(self):
        import pygame

        scene = game.GameScene(self.rom)
        self.assertEqual(scene.song, title.SONG)
        frames = 0
        screen = pygame.Surface(app.SCREEN)
        while scene.opening:
            scene.update(frozenset())
            frames += 1
            if frames % 90 == 0:
                scene.draw(screen)
        self.assertAlmostEqual(frames / 60, opening.END - opening.BEGIN, delta=0.1)
        self.assertIsNotNone(scene.title)
        scene = game.GameScene(self.rom)
        self.wait(scene, 5)
        scene.update(frozenset({"start"}))
        self.assertIsNone(scene.opening)
        self.wait(scene, 40)
        self.assertFalse(scene.title.menu)

    def test_press_start_blinks_until_the_menu_opens(self):
        scene = title.TitleScene(self.rom)
        self.wait(scene, 48)
        shown = self.picture(scene)
        self.wait(scene, title.BLINK)
        self.assertNotEqual(self.picture(scene), shown)
        self.wait(scene, title.BLINK)
        self.assertEqual(self.picture(scene), shown)
        self.press(scene, "start")
        self.assertTrue(scene.menu)

    def test_choice_stays_lit_after_moving(self):
        scene = title.TitleScene(self.rom)
        self.wait(scene, 30)
        self.press(scene, "start")
        self.wait(scene, 40)
        scene.update(frozenset({"down"}))
        lit = 0
        while scene._lit(1):
            scene.update(frozenset())
            lit += 1
        self.assertEqual((scene.choice, lit), (1, title.CHOICE_BLINK))

    def test_one_and_two_players(self):
        for moves, two, hero in (
            (("start",), False, 0), (("start", "down"), False, 1), (("down",), True, 0), (("down", "up", "start"), False, 0),
        ):
            play = self.at_title()
            self.wait(play, 30)
            for button in ("start", *moves, "start"):
                self.press(play, button)
            self.wait(play, title.FLASH_FRAMES + title.FADE_OUT + 5)
            self.assertIsNone(play.title)
            self.assertEqual((play.two_players, play.game.playing_itself, play.game.area.level), (two, False, 1))
            self.assertEqual((play.game.leader, play.game.first, play.game.out), (hero, hero, [0, 0] if two else [
                demo.ABSENT if number != hero else 0 for number in (0, 1)]))

    def test_esc_goes_back_from_the_heroes_to_the_players(self):
        play = self.at_title()
        self.wait(play, 30)
        for button in ("start", "start", "down"):
            self.press(play, button)
        self.assertEqual((play.title.asking, play.title.hero, play.title.choice), (True, 1, 0))
        play.escape()
        self.assertEqual((play.title.asking, play.menu), (False, None))
        play.escape()
        self.assertIsNotNone(play.menu)

    def test_azuki_alone_plays_is_saved_and_can_be_joined(self):
        play = game.GameScene(self.rom, 1)
        play.game.start(two_players=False, hero=1)
        self.assertEqual(play.game.who, 2)  # the story is hers
        play.game.talks = []
        self.wait(play, 40)
        x = play.game.heroes[1].x
        for _ in range(30):
            play.update(frozenset({"right"}))
        self.assertGreater(play.game.heroes[1].x, x + 20)
        later = demo.DemoScene(self.rom)
        later.go_on(play.game.state)
        self.assertEqual((later.leader, later.first, later.out), (1, 1, [demo.ABSENT, 0]))
        play.second = frozenset({"start"})
        play.update(frozenset())
        self.assertEqual((play.game.two_players, play.game.out, play.game.first), (True, [0, 0], 1))

    def test_starting_at_a_level_begins_with_its_story(self):
        play = game.GameScene(self.rom, 3)
        self.assertEqual((play.game.area.level, play.game.playing_itself), (3, False))
        self.assertTrue(play.game.talks)
        for _ in range(3000):
            play.update(frozenset({"start"}) if play.game.time % 30 == 0 else frozenset())
            if not play.game.talks:
                break
        before = play.game.heroes[0].x
        self.wait(play, 60)
        self.assertEqual(play.game.heroes[0].x, before)

    def test_second_player_moves_the_other_hero_only(self):
        play = game.GameScene(self.rom, 1)
        play.game.start(two_players=True)
        play.game.talks = []
        self.wait(play, 40)
        before = [hero.x for hero in play.game.heroes]
        play.second = frozenset({"right"})
        self.wait(play, 30)
        after = [hero.x for hero in play.game.heroes]
        self.assertEqual(after[0], before[0])
        self.assertGreater(after[1], before[1] + 20)

    def test_shows_itself_when_left_alone_and_returns(self):
        play = self.at_title()
        self.wait(play, title.IDLE_FRAMES + 5)
        self.assertTrue(play.game.playing_itself)
        self.press(play, "B")
        self.assertIsNotNone(play.title)
        self.assertFalse(play.title.menu)
        play = self.at_title()
        play.title, play.game = None, demo.DemoScene(self.rom)
        play.game.start(two_players=False)
        play.game.finished = True
        self.wait(play, 1)
        self.assertIsNotNone(play.title)


class SecondPlayerControlsTests(unittest.TestCase):
    def test_second_keys_only_count_with_two_players(self):
        import pygame

        control = controls.Controls()
        control.event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_l))
        control.event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT))
        self.assertEqual((control.second(), control.frame()), (frozenset(), {"left"}))
        control.two = True
        self.assertEqual((control.second(), control.frame()), ({"right"}, {"left"}))


class AppTests(unittest.TestCase):
    def test_loop_runs(self):
        self.assertGreaterEqual(app.run(rom.parse(bytes(fake_rom())), max_frames=10), 10)

    @unittest.skipUnless(HAS_ROM, "needs the ROM")
    def test_real_key_presses_reach_the_hero(self):
        import pygame

        seen = []

        class Watched(demo.DemoScene):
            song = None  # so that no music is made for the test

            def update(self, held):
                frame = len(seen)
                for at, kind, key in (
                    (5, pygame.KEYDOWN, pygame.K_RIGHT), (60, pygame.KEYDOWN, pygame.K_z), (62, pygame.KEYUP, pygame.K_z),
                    (110, pygame.KEYUP, pygame.K_RIGHT), (120, pygame.KEYDOWN, pygame.K_a), (121, pygame.KEYUP, pygame.K_a),
                ):
                    if frame == at:
                        pygame.event.post(pygame.event.Event(kind, key=key))
                super().update(held)
                self.talks = []  # the scene before the level
                who = self.heroes[0]
                seen.append((who.x, who.y, who.swing, self.playing_itself))

        app.run(rom.load(), max_frames=150, scene_type=Watched)
        self.assertEqual((seen[4][3], seen[-1][3]), (True, False))
        self.assertGreater(seen[110][0], seen[12][0] + 120)  # ran
        self.assertLess(min(y for _, y, *_ in seen[60:110]), seen[59][1] - 30)  # jumped
        self.assertGreater(seen[-1][2], seen[119][2])  # attacked


for _number, _area in enumerate(areas.AREAS):
    if _area.level > 3:
        setattr(RomGraphicsTests, f"test_area_{_number}_plays_itself",
                lambda self, number=_number: self.check_area_plays_itself(number))


@unittest.skipUnless(HAS_ROM, "needs the ROM")
class MenuTests(unittest.TestCase):
    def setUp(self):
        from shubibinman.saves import Saves

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.saves = Saves(Path(folder.name) / "saves")

    def press(self, play, *buttons):
        for button in buttons:
            play.update(frozenset({button}))
            play.update(frozenset())

    def test_a_game_is_saved_and_goes_on_later(self):
        play = game.GameScene(rom.load(), 3, self.saves)
        play.game.enter(15)
        play.game.talks = []
        play.game.scores, play.game.credits, play.game.most = [51230, 0], 2, [40, 32]
        play.game.heroes[0].health = 17
        play.escape()
        time = play.game.time
        self.press(play, "down", "B", "B")  # SAVE GAME, the first place
        self.assertEqual((play.game.time, play.menu.message), (time, "SAVED"))
        play.escape()
        play.escape()
        self.assertIsNone(play.menu)

        later = game.GameScene(rom.load(), None, self.saves)  # started again: the opening is on
        later.escape()
        self.press(later, "down")
        self.assertEqual(later.menu.lines[later.menu.at][0], "LOAD GAME")  # there is nothing to save
        self.press(later, "start", "start")
        now = later.scene
        self.assertIs(now, later.game)
        self.assertEqual((now.number, now.scores, now.credits, now.most, now.heroes[0].health), (15, [51230, 0], 2, [40, 32], 17))
        self.assertTrue(now.solo and not now.playing_itself and not now.paused)
        self.assertEqual(now.out[1], demo.ABSENT)

    def test_two_players_come_back_and_the_missing_one_stays_away(self):
        play = game.GameScene(rom.load(), 2, self.saves).game
        play.start(two_players=True)
        play.scores, play.out = [100, 900], [demo.ABSENT, 0]
        play.leader = 1
        self.assertTrue(self.saves.save(2, play.state))
        other = demo.DemoScene(rom.load())
        other.go_on(self.saves.load(2))
        self.assertEqual((other.two_players, other.out, other.leader, other.scores), (True, [demo.ABSENT, 0], 1, [100, 900]))

    def test_writing_over_a_saved_game_needs_a_second_press(self):
        play = game.GameScene(rom.load(), 1, self.saves)
        self.saves.save(0, {**play.game.state, "scores": [777, 0]})
        play.escape()
        self.press(play, "down", "B", "B")
        self.assertEqual(self.saves.load(0)["scores"], [777, 0])
        self.press(play, "B")
        self.assertEqual(self.saves.load(0)["scores"], [0, 0])

    def test_damaged_files_count_as_empty(self):
        good = demo.DemoScene(rom.load())
        good.start(False)
        self.saves.save(0, good.state)
        file = self.saves.folder / "game1.json"
        whole = json.loads(file.read_text())
        for change in ({"area": "nowhere"}, {"credits": -1}, {"scores": [1]}, {"most": [0, 32]}, {"absent": [True, True]}, {"version": 9}):
            file.write_text(json.dumps({**whole, **change}))
            self.assertIsNone(self.saves.load(0), change)
        file.write_text("{")
        self.assertIsNone(self.saves.load(0))
        self.assertIsNone(self.saves.load(1))

    def test_a_key_is_changed_in_the_menu(self):
        import pygame

        play = game.GameScene(rom.load(), 1, self.saves)
        play.escape()
        self.press(play, "down", "down", "down", "B")  # LOAD GAME is left out, as there is none
        self.assertIsNone(play.menu)  # that was TITLE SCREEN
        play.escape()
        self.press(play, "down", "B", "B")
        self.assertEqual(play.menu.page, "PLAYER 1 KEYBOARD")
        self.press(play, "down", "down", "down", "down", "B")
        self.assertEqual(play.menu.lines[4][0].split(), ["JUMP", "..."])
        play.controls.catch(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c))
        self.assertEqual(play.menu.lines[4][0].split(), ["JUMP", "C"])
        play.escape()
        self.assertEqual(play.menu.lines[play.menu.at][0], "PLAYER 1 KEYBOARD")
        self.press(play, "down", "B", "B")
        self.assertEqual(play.menu.note, "NO GAMEPAD IS CONNECTED")
        play.escape()
        self.press(play, *["down"] * 4, "B", "B")  # RESET, and again
        self.assertEqual(play.controls.chosen, controls.Controls().chosen)

    def test_quit_title_and_the_button_that_chose(self):
        play = game.GameScene(rom.load(), 1, self.saves)
        play.escape()
        play.update(frozenset({"B"}))  # CONTINUE
        play.game.talks = []
        for _ in range(5):
            play.update(frozenset({"B"}))
        self.assertNotIn("B", play.game.previous)  # still the same press: nobody jumps
        play.update(frozenset())
        play.update(frozenset({"B"}))
        self.assertIn("B", play.game.previous)
        play.escape()
        play.update(frozenset())
        self.press(play, "up", "up", "B")
        self.assertIs(play.scene, play.title)
        play.escape()
        self.assertFalse(play.quit)
        self.press(play, "up", "B")
        self.assertTrue(play.quit)


@unittest.skipUnless(HAS_ROM, "needs the ROM")
class OnePlayerTests(unittest.TestCase):
    def game(self, two=False, level=1):
        play = game.GameScene(rom.load(), level)
        if two:
            play.game.start(two_players=True)
        return play

    def test_the_street_burns_before_level_1(self):
        scene = self.game().game.talks[0]
        self.assertEqual((scene.start, scene.place), (stage.FIRST, stage.STREET))
        fires = 0
        while not scene.done:
            scene.update(())
            fires = max(fires, sum(who.slot not in stage.CAST and who.animation == 0xF2A7 for who in scene.actors.values()))
        self.assertEqual(fires, 3)

    def test_a_scene_begins_dark(self):
        scene = self.game().game
        screen = pygame.Surface((400, 224))
        scene.draw(screen)
        self.assertEqual(pygame.transform.average_color(screen)[:3], (0, 0, 0))

    def test_scenes_fill_the_wide_view_and_whoever_waits_stays_out_of_it(self):
        scene = self.game().game.talks[0]
        for _ in range(400):
            scene.update(())
        self.assertTrue(0 <= scene.view <= scene.world.width - 400)
        near = scene.left + 72
        who = next(iter(scene.actors.values()))
        for x, hidden in ((near - 20, True), (near + 276, True), (near + 128, False)):
            who.x = x
            self.assertEqual(not -8 < scene.seen_at(who) - scene.view < 408, hidden, x)
        self.assertEqual(scene.seen_at(who), near + 128)
        places = []
        for x in range(int(near) - 30, int(near) + 286):
            who.x = x
            places.append(scene.seen_at(who))
        self.assertEqual(places, sorted(places))  # nobody jumps or goes backwards

    def test_trucks_stand_in_front_of_enemies(self):
        scene = self.game().game
        scene.enter(1)
        scene.talks, scene.arrived, scene.popups = [], 100, []
        screens = []
        for there in (True, False):
            if not there:
                scene.enemies = []
            for hero in scene.heroes:
                hero.x, hero.y = 60, 384
            scene.camera = [300, 200]
            screen = pygame.Surface((400, 224))
            scene.enemies = [enemy for enemy in scene.enemies if abs(enemy.x - 420) < 1]
            if there:
                scene.enemies = [enemies.Robot(420, 360)]
            scene.draw(screen)
            screens.append(pygame.image.tobytes(screen.subsurface((100, 130, 40, 30)), "RGB"))
        self.assertEqual(*screens)

    def test_heroes_are_seen_and_flicker_only_while_safe(self):
        from shubibinman import demo
        scene = demo.DemoScene(rom.load())
        scene.start(True)
        scene.talks = []
        scene.enter(1)
        scene.talks = []
        drawn, draw = [], scene.painter.draw
        scene.painter.draw = lambda screen, who, *rest: (drawn.append(who), draw(screen, who, *rest))
        screen = pygame.Surface((400, 224))
        for safe, seen in ((0, True), (60, True), (59, False), (1, False)):
            drawn.clear()
            for hero in scene.heroes:
                hero.safe = safe
            scene.draw(screen)
            self.assertEqual([any(who is hero for who in drawn) for hero in scene.heroes], [seen] * 2, safe)

    def test_the_first_scene_can_be_skipped(self):
        play = self.game()
        play.update(frozenset())
        play.update(frozenset({"start"}))
        self.assertFalse(play.game.talks)

    def test_one_player_has_no_partner(self):
        play = self.game()
        play.game.talks = []
        scene, screen = play.game, pygame.Surface(app.SCREEN)
        for i in range(300):
            play.update(frozenset({"right"}))
            scene.heroes[0].health = scene.heroes[0].most
        play.draw(screen)
        self.assertEqual((scene.playing, scene.out[1], scene.scores[1]), ([scene.heroes[0]], demo.ABSENT, 0))
        scene.enter(1)
        self.assertEqual(scene.playing, [scene.heroes[0]])

    def test_changing_hero_keeps_place_life_and_score(self):
        play = self.game()
        scene = play.game
        scene.talks = []
        for _ in range(60):
            play.update(frozenset())
        old = scene.heroes[0]
        old.health, scene.scores = 9, [1230, 0]
        play.update(frozenset({"select"}))
        new = scene.heroes[1]
        self.assertEqual((scene.playing, new.health, new.x, scene.scores), ([new], 9, old.x, [0, 1230]))
        self.assertEqual(scene.who, 2)

    def test_batteries_restore_life_and_score_only_when_it_is_full(self):
        kinds = {kind.name: kind for kind in items.KINDS}
        for name, lost, left, points in (
            ("AKADEN", 3, 2, 0), ("AKADEN", 1, 0, 0), ("AKADEN", 0, 0, 500), ("KURODEN", 3, 0, 0), ("KURODEN", 0, 0, 2000),
        ):
            play = self.game()
            scene = play.game
            scene.talks, scene.enemies = [], []
            for _ in range(60):
                play.update(frozenset())
            hero = scene.heroes[0]
            hero.health = hero.most - lost * 8
            scene.items.append(items.Item(kinds[name], hero.x, hero.y - 10))
            for _ in range(40):
                play.update(frozenset())
            self.assertEqual((hero.health, scene.scores[0]), (hero.most - left * 8, points), (name, lost))

    def test_points_make_the_life_bar_longer_and_fill_it(self):
        play = self.game()
        scene = play.game
        scene.talks, scene.enemies = [], []
        for cells, points in enumerate((50000, 150000, 250000, 350000, 450000), 5):
            scene.heroes[0].health = 8
            scene.scores[0] = points
            play.update(frozenset())
            self.assertEqual((scene.heroes[0].most, scene.heroes[0].health), (cells * 8, cells * 8))

    def test_a_second_player_joins_for_a_credit(self):
        play = self.game()
        scene = play.game
        scene.talks = []
        for _ in range(60):
            play.update(frozenset())
        play.second = frozenset({"start"})
        play.update(frozenset())
        play.second = frozenset()
        self.assertEqual((scene.credits, scene.two_players, len(scene.playing), scene.paused), (2, True, 2, False))
        x = scene.heroes[1].x
        play.second = frozenset({"right"})
        for _ in range(40):
            play.update(frozenset())
        self.assertGreater(scene.heroes[1].x, x + 30)

    def test_with_two_players_one_goes_on_alone_and_the_other_can_return(self):
        play = self.game(two=True)
        scene = play.game
        scene.talks, scene.enemies = [], []
        for _ in range(60):
            play.update(frozenset())
        scene.heroes[0].health = 0
        for _ in range(60 * 12):
            play.update(frozenset())
        self.assertEqual((scene.out, scene.leader, scene.over), ([demo.ABSENT, 0], 1, 0))
        scene.enter(1)
        scene.talks = []
        self.assertEqual((scene.out[0], scene.who), (demo.ABSENT, 2))
        for _ in range(40):
            play.update(frozenset())
        play.update(frozenset({"start"}))
        self.assertEqual((scene.out, scene.credits, scene.paused), ([0, 0], 1, False))
        x = scene.heroes[0].x  # the first player still has the first hero
        for _ in range(40):
            play.update(frozenset({"right"}))
        self.assertGreater(scene.heroes[0].x, x + 30)

    def test_a_lone_hero_reaches_the_end_of_the_ending(self):
        from shubibinman import ending

        for scores in ((1000, None), (None, 1000)):
            scene, screen = ending.EndingScene(rom.load(), scores), hd.HdScreen(app.SCREEN)
            for i in range(60 * 200):
                scene.update(frozenset())
                if i % 100 == 0:
                    scene.draw(screen)
                if scene.done:
                    break
            self.assertTrue(scene.done and scene.harbour.done)


class EndingTests(unittest.TestCase):
    def test_everybody_is_on_a_card_that_fits_and_it_ends(self):
        import pygame
        from shubibinman import ending

        scene = ending.EndingScene(rom.load(), (1200, 34500))
        screen = hd.HdScreen(app.SCREEN)
        for begin, end, lines in ending.CARDS:
            self.assertLess(begin, end)
            for y, text, _ in lines:
                self.assertLessEqual(len(text) * 8, app.SCREEN[0], text)
                self.assertFalse([c for c in text if ord(c) - 32 in ending.MISSING], text)
        songs = []
        for i in range(60 * 200):
            scene.update(frozenset())
            if scene.song not in songs:
                songs.append(scene.song)
            if i % 60 == 0:
                scene.draw(screen)
            if scene.done:
                break
        self.assertTrue(scene.done)
        self.assertEqual(songs, [ending.HARBOUR_SONG, None, ending.ROLL_SONG])

    def test_the_ranking_places_both_players_as_in_the_video(self):
        from shubibinman import ending

        scene = ending.EndingScene(rom.load(), (249400, 347700))
        self.assertEqual(scene.ranking, sorted(scene.ranking, reverse=True))
        self.assertEqual((scene.ranking[0], scene.ranking[-1]), (508800, 200))
        self.assertEqual((scene.place(0), scene.place(1)), (48, 38))
        scene.scores = (0, 0)
        self.assertEqual((scene.place(0), scene.place(1)), (91, 92))
        screen = pygame.Surface((ending.WIDTH, ending.HEIGHT))
        for climbed in (0, 40, 200):
            scene._draw_table(screen, climbed)

    def test_the_last_talk_is_heard_before_the_staff_roll(self):
        from shubibinman import ending

        scene = ending.EndingScene(rom.load())
        while scene.time < ending.HARBOUR_END:
            scene.update(frozenset())
        self.assertTrue(scene.harbour.done)

    def test_winning_leads_to_the_ending_and_then_the_title(self):
        scene = game.GameScene(rom.load(), level=6)
        scene.game.won = (100, 200)
        scene.update(frozenset())
        self.assertEqual(scene.ending.scores, (100, 200))
        scene.update(frozenset())
        scene.update(frozenset({"start"}))  # to the staff roll
        for _ in range(60 * 5):
            scene.update(frozenset())
        scene.update(frozenset({"start"}))  # to the ranking
        self.assertIsNotNone(scene.ending)
        scene.update(frozenset())
        scene.update(frozenset({"start"}))
        scene.update(frozenset())
        self.assertIsNone(scene.ending)
        self.assertIsNotNone(scene.title)


if __name__ == "__main__":
    unittest.main()
