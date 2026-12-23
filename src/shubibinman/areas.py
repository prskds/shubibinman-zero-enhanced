"""The areas of all six levels, in order. Who stands in them is read from the ROM: placements.py."""
from __future__ import annotations

from dataclasses import dataclass

from .boss import ENTRY_X, Boss
from .cave import Kage, Master
from .forest import Twins
from .fortress import BeamKage, Cannon, Capsule, Collapse, Galko, IronFace, Worm
from .museum import Ninja, Octopus
from .palace import Meke


@dataclass(frozen=True)
class Area:
    name: str
    map: int
    background: int
    start: tuple[int, int]
    enemies: tuple[tuple[type, int, int], ...] = ()  # only those that are not in the ROM's list, placed by eye
    right: int | None = None  # the view stops here; None is the edge of the map
    boss: type | None = None
    boss_at: tuple[int, int] = (ENTRY_X, 60)
    clears: bool = False  # beating the boss ends the level
    level: int = 1
    ceiling: int = 0  # the view never goes above this
    water: bool = False  # deep blue behind the glass
    floor_line: int = 176  # lowest screen height of the feet of a standing hero
    movers: tuple = ()  # logs and lifts of each crossing: (kind, left edge, height, phase); a number is where it leads
    sink: int = 0  # how far above the deadly cells the water swallows a hero
    left: int = 0  # the view stops here
    sky: int | None = None  # the background stays at this height
    leave_at: int | None = None  # the area ends here; None is at the exit marked in the map
    leftward: bool = False  # the exit is on the left
    ground: tuple[tuple[int, int, int], ...] = ()  # floors of maps without a collision table: left, right, height
    song: int = 0  # found by comparing notes with the sound of video B; see docs/findings.md

    @property
    def moving(self) -> list[tuple]:
        """The logs and lifts of all crossings."""
        return [mover for group in self.movers for mover in group if isinstance(mover, tuple)]


CAVE_SONG, TRAIN_SONG, FACTORY_SONG, PALACE_SONG, FORTRESS_SONG, ESCAPE_SONG, LAST_SONG = 1, 3, 1, 2, 11, 8, 14
MUSEUM_SONG, AQUARIUM_SONG, CASTLE_SONG = 17, 9, 18  # all clear in the comparison; see docs/findings.md

LEVEL_1 = (
    Area("street", 39, 44, (120, 352)),
    Area("road", 40, 44, (56, 384)),
    Area("building", 41, 45, (72, 448), floor_line=198, song=3),
    Area("framework", 42, 46, (56, 448), floor_line=198, song=3),
    Area("boss", 123, 46, (48, 384), right=448, boss=Boss, clears=True, floor_line=198, song=12),
)

LEVEL_2 = (
    Area("museum", 53, 57, (72, 448), level=2, song=MUSEUM_SONG),
    Area("storage", 54, 58, (72, 448), level=2, song=MUSEUM_SONG),
    Area("great hall", 128, 130, (150, 384), right=464, boss=Ninja, boss_at=(300, 220), floor_line=192,
         level=2, song=13),  # his speech before the fight has song 4
    Area("aquarium", 55, 59, (40, 192), level=2, water=True, song=AQUARIUM_SONG),
    Area("tunnels", 56, 59, (40, 160), level=2, song=AQUARIUM_SONG),
    Area("octopus", 129, 131, (120, 368), right=400, boss=Octopus, boss_at=(300, 368), floor_line=184,
         clears=True, level=2, water=True, song=12),
)

LEVEL_3 = (
    Area("forest", 66, 71, (40, 448), level=3, song=0, sink=38, movers=(
        (("log", 1136, 320), ("log", 1408, 320, .4)),
        (("log", 1952, 256), ("log", 2080, 256, .5), ("log", 2176, 256, .2), ("log", 2304, 256, .7)),
    )),
    Area("logs", 67, 72, (40, 320), level=3, song=0),
    Area("bridge", 68, 73, (40, 384), level=3, song=0),
    Area("gate", 134, 73, (40, 384), right=512, level=3, song=0),
    Area("clockwork", 69, 74, (60, 448), level=3, song=CASTLE_SONG, floor_line=184),
    Area("lifts", 70, 74, (60, 352), level=3, ceiling=256, song=CASTLE_SONG, floor_line=184, movers=(
        (("lift", 448, 416, .5), ("lift", 560, 416, .7), ("lift", 688, 416, .65)),
        (("lift", 960, 416, .0), ("lift", 1008, 400, .7), ("lift", 1072, 416, .35)),
        (("lift", 1312, 400, .5), ("lift", 1568, 384, .5), "shortcut"),  # over the pillars
    )),
    Area("roof", 132, 73, (60, 384), right=448, boss=Twins, boss_at=(250, 250), floor_line=192,
         clears=True, level=3, song=12),
)

LEVEL_4 = (
    Area("lava cave", 81, 84, (40, 96), level=4, song=CAVE_SONG),
    Area("pit head", 135, 84, (150, 384), right=464, left=32, boss=Kage, boss_at=(300, 230), floor_line=192, level=4, song=13),
    Area("train", 82, 84, (270, 384), level=4, leave_at=3550, song=TRAIN_SONG),
    Area("factory", 83, 85, (120, 208), level=4, song=FACTORY_SONG),
    Area("big top", 136, 85, (170, 384), right=496, left=48, boss=Master, boss_at=(290, 210), floor_line=198,
         clears=True, level=4, song=12),
)
LEVEL_5 = (
    Area("palace", 92, 97, (40, 448), level=5, song=PALACE_SONG, movers=(
        (("hover", 1024, 320),),
        (("hover lift", 1376, 288),),
        (("hover", 1792, 224),),
        (("hover", 2304, 208),),
        (("hover", 2560, 224), ("hover lift", 2672, 240), ("hover lift", 2832, 240, .5), 160),
    )),
    Area("night bridge", 93, 147, (56, 128), sky=0, level=5, song=PALACE_SONG),
    Area("gallery", 137, 139, (150, 384), right=464, left=32, boss=Kage, boss_at=(300, 230), floor_line=192, level=5, song=13),
    Area("chain hall", 94, 97, (40, 384), level=5, song=PALACE_SONG, movers=(
        (("hover lift", 352, 384), 256),
        (("hover", 736, 352),),
        (("hover lift", 1056, 384),),
        (("hover", 1216, 400), ("hover", 1376, 384)),
        (("hover", 1568, 368),),
        (("hover", 1792, 368), 352),
        (("hover", 2080, 384), 352),
        (("hover lift", 2352, 400), 256),
    )),
    Area("stairs", 95, 97, (50, 448), level=5, song=PALACE_SONG),
    Area("machine room", 174, 141, (230, 384), right=464, left=64, boss=Meke, boss_at=(384, 262), floor_line=190,
         ground=((0, 192, 256), (192, 400, 384), (400, 512, 0)), clears=True, level=5, song=12),
)
LEVEL_6 = (
    Area("hull", 102, 108, (40, 352), level=6, song=FORTRESS_SONG),
    Area("deck", 103, 108, (50, 416), level=6, song=FORTRESS_SONG),
    Area("inside", 104, 109, (60, 192), level=6, song=FORTRESS_SONG),
    Area("stage", 143, 147, (60, 384), right=432, left=0, boss=Galko, boss_at=(216, 256), floor_line=192, sky=50, level=6, song=12),
    Area("light halls", 105, 109, (30, 288), (
        (Cannon, 2304, 128),
    ), level=6, song=FORTRESS_SONG),
    Area("fire halls", 106, 109, (30, 160), level=6, song=FORTRESS_SONG),
    Area("last duel", 144, 109, (100, 384), right=432, left=0, boss=BeamKage, boss_at=(300, 280), floor_line=192, level=6, song=13),
    Area("reactor", 178, 147, (400, 384), right=708, left=308, boss=Capsule, boss_at=(615, 352), floor_line=190,
         ground=((358, 497, 384), (497, 529, 368), (529, 700, 352)), sky=62, level=6, song=12),
    Area("escape", 107, 110, (2780, 448), ((Collapse, 0, 0),), level=6, leftward=True, song=ESCAPE_SONG),
    Area("iron face", 182, 186, (330, 384), right=720, left=280, boss=IronFace, boss_at=(620, 384), floor_line=158,
         ground=((280, 1536, 384),), level=6, song=LAST_SONG),
    Area("bone ground", 182, 186, (1060, 384), right=1420, left=1020, boss=Worm, boss_at=(1344, 384), floor_line=158,
         ground=((1020, 1420, 384),), clears=True, level=6, song=LAST_SONG),
)
AREAS = LEVEL_1 + LEVEL_2 + LEVEL_3 + LEVEL_4 + LEVEL_5 + LEVEL_6
