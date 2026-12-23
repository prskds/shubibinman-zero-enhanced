# Findings

Everything here comes from the ROM's data, from watching the game or, since 2026-12-22, from reading the ROM's own code to learn
its rules (see "Rules read from the ROM's code"; where that contradicts a video reading, it wins). The port's code is our own.
Offsets are file offsets. Mark guesses as guesses.

## ROM image
- 1 MiB, SHA-1 `4b6d6f51173984c2f1e2f379c53174e8e5083cae`, no copier header.
- Satellaview-style header at `0x00FFB0`; title シュビビンマン零; map mode byte `0x31` (HiROM, fast).
- Header checksum `7678` matches the data (sum of all bytes except the 0x30-byte header).
- The title graphics include the text "2017 EXTREME", "COLUMBUS CIRCLE" and "NCS", so this
  looks like the 2017 cartridge edition rather than a dump of the original broadcast.

## Data map (from raw 4bpp tile sheets)
| Offset | Content | Confidence |
|---|---|---|
| `0x030000`-`0x035ABF` | Raita sprite tiles, uncompressed 4bpp | Confirmed |
| `0x035AC0`-`0x03A99F` | Azuki sprite tiles, uncompressed 4bpp | Confirmed |
| `0x040000` | Table of 216 data blocks, then the blocks (see below) | Confirmed |
| `0x03A9A0`-`0x03C95F` | Stage 1 robot tiles, uncompressed 4bpp | Confirmed |
| `0x03C960`-~`0x03E000` | Gunner enemy tiles, uncompressed 4bpp | Confirmed |
| `0x0A0000`, `0x0A1000` | Title logo and copyright text: raw blocks 196 and 213 | Confirmed, no palette |
| `0x0C8000` | 23 dialogue portraits, 4x4 4bpp tiles each, in order | Confirmed |
| ~`0x0CB000`-`0x0CF000` | Font, exact format not confirmed | Seen |

## Sprite frame format (confirmed by assembling all 107 hero frames)
A sprite set is a block of layouts immediately followed by its frame table.

- **Frame record**, 6 bytes, three little-endian words: graphics offset, bytes per tile row,
  layout offset. Offsets are relative to the set's graphics and layout bases.
- **Graphics**: two rows of 4bpp tiles, the lower starting `bytes per row` after the upper.
  Tile numbers `00`-`0F` are the upper row and `10`-`1F` the lower. The next frame may start
  before the lower row's nominal end when its last tiles are unused.
- **Layout**: 4-byte pieces of signed x, signed y, tile, flags; front piece first. Flags: `10` last piece,
  `20` 16x16 instead of 8x8, `40` flip x, `80` flip y. y = 0 is about the feet.
  Layouts can share endings: Raita has a layout at offset 0 and another at offset 4.

| Set | Layouts | Table | Frames | Graphics |
|---|---|---|---|---|
| Raita | `0x18456` | `0x187AA` | 56 | `0x30000` |
| Azuki | `0x188FA` | `0x18C36` | 51 | `0x35AC0` |

14 more tables have the same format: enemies and bosses. Their graphics offsets are relative to an
unpacked block for 12 of them. The robot (`0x1C553`, 22 frames) and gunner (`0x1C76D`, 13) use the raw tiles
listed above. All 14 are in `sprites.py`; sets without a known palette export in greyscale.

## Enemy and effect palettes
Found by fitting a robot pose to video B at 46.8 s, averaging the colour behind each palette index and searching
the ROM. They follow a copy of the hero palette:

| Offset | Used by | Confidence |
|---|---|---|
| `0x0C584B` | heroes (copy of `0x1F0B5`) | Confirmed |
| `0x0C586B` | robot, gunner, and set `0x1A0FD` (pickaxe soldier and spring robot) | Robot measured; others by eye |
| `0x0C588B` | hit sparks, explosions, dust | By eye: red dot, white ball, green ring all agree |
| `0x0C58AB` | set `0x2A811` | By eye |

`0x29423` is nearly the same as the robot's but has a browner helmet; it fits the video less well.

## Effects (data block 0, rows of 16 tiles)
Hit spark: dot `91`, ball `82` (16x16), ring `A6` (16x16). Dust `88` `8A` `8C` `8E` (16x16). Explosion `A0` (16x16),
then `C0` `C4` `C8` `CC` (32x32). Charge shot `40` (32x16) and `44` (24x16), in the hero palette.

## Data blocks (confirmed: every block unpacks to its stated size)
`0x40000` holds 216 three-byte CPU pointers (subtract `0xC00000`). A block is a type byte, a 16-bit
unpacked size, then data. Flag bytes are read when their first bit is needed, lowest bit first.

- `A0`: raw.
- `A3`: flag 1 = literal byte. Flag 0 = bytes a, b: copy `(b & 15) + 3` bytes from distance `a | (b >> 4) << 8`.
- `A4`: `1` = literal. `01` = bytes a, b: distance `a | (b >> 3) << 8`, length `(b & 7) + 2`, or next byte + 1
  if `b & 7` is 0. `00` + two bits n (high bit first) = length n + 3, distance is the next byte.
- `A2` (tiles): a byte whose low nibble is the run length m, 8 bytes holding 16 nibbles (colour table), then flags:
  1 = m literal bytes, 0 = m zero bytes. Each tile is four 8-byte planes with weights 1, 4, 2, 8; the
  resulting number indexes the colour table.

An `A3` block at `0x98990` is not in the table; its purpose is unknown.

## Stage layers (confirmed against video B)
Lists of 10-byte records name what goes together: tile block, map block, metatile block, palette address
(add `0x20000`), and two bytes not understood. List addresses are in `stages.py`.

- **Map**: 16-bit width and height, then one metatile number per 16x16 cell, row by row.
- **Metatile**: four SNES tilemap words, TL TR BL BR.
- **Palettes**: three per record. Foreground layers use slots 2-4 and backgrounds 5-7.
- **Collision**: one byte per metatile, in a block a few places after the metatiles (`stages.COLLISION`).
  `C0` solid, `80` platform you can rise through, `20` the strip at the stage exit. `01`, `02` and `03` appear in
  other stages and are not understood. `C0` and `80` were checked by overlaying them on stage 1.
- Map 182 also uses palette slot 0. Map 186 (final boss sky) numbers its tiles from `0x100`.
- Stage 1 is map 39 with skyline map 44, which scrolls at half speed both ways (seven frames matched).

## Hero palette (confirmed)
`0x1F0B5`: 16 little-endian 15-bit colours, slot 0 unused, shared by Raita and Azuki. It was found by
measuring Azuki's colours in video A and searching the ROM for them. Raita's idle pose in video B
at 0:40 then matched it on all 15 colours, which also confirms the frame assembly pixel by pixel.
Copies are at `0x0511E` and `0x0C584B`. Similar palettes at `0x1F055`, `0x1F075` and `0x1F095` have
an unknown use. `0x1EFB5`-`0x1F035` hold five portrait palettes; portraits 18-20 use the hero palette. Which
portrait goes with which of the five is not settled, so the export shows every combination.

## Video references
- **A**: https://www.youtube.com/watch?v=cUXFsJGC9pQ (16:57). Boss fights, mostly as Azuki. The picture is
  cropped to 210 of 224 lines.
- **B**: https://www.youtube.com/watch?v=4re4HMWKEIA (51:36). Two-player run titled as 60 fps, uncropped 8:7, up to
  2160p, English fan translation. **Main reference for stage 1.** Netplay, so timing could include
  hitches: measure each movement more than once.

Video B timeline, sampled every 10 seconds: 0:15-0:35 opening scene; 0:45-0:55 street with crates;
1:05-1:15 arcade interior; 1:25-1:35 building and rooftops; 1:45-2:25 road with trucks as platforms;
2:35 "START" and the steel building; 3:23 the open framework; 3:55 the boss's dialogue; 4:07-4:19 the boss fight;
4:19 "STAGE CLEAR". So all of these belong to level 1.

## Hero movement
From the ROM's code (`0x1E6B`-`0x3500`), checked against video B:

| What | Value | Source |
|---|---|---|
| Run | speeds up by 80/256 px per frame to 2; the same in the air | `0x21AA`-`0x221B`, `0x316E` |
| Friction when striking, crouching or charging | 32/256 px per frame | `0x34BF` |
| Jump | up at 4 while held, 12 frames at most; gravity 80/256 is taken off before moving, so it rises 3.69 px per frame; peak 64 px | `0x210B6` |
| Top falling speed | 10 px per frame | `0x210B6` |
| Hard landing | only at 8 or faster: 5 frames | `0x20D4` |
| Walls and ceilings | walls are tested at the middle of the body only, ceilings only while rising; feet a little inside a floor snap up | `0x20E77`-`0x20FAC` |
| Drop through a platform | poses of 7 and 5 frames, then 17 px down | `0x3298` |
| Blows | what each strikes, where, damage and how long both stop | `0x2341`-`0x2602`, `0x1816F`-`0x18254` |
| Charging | attack held 10 frames, full after 23 more | `0x2776`-`0x27FF` |
| Charge shot | strikes up to 4 times, waiting between, and goes on through | `0x28E4`-`0x2A45`, `0x18237` |
| Dash, rising blow | | `0x343F`, `0x3369` |
| Hurt | thrown back at 2, up at 4; bounces at 2 with half the speed, slides, lies 4 frames, safe for 60 | `0x2DB4`-`0x306B` |
| Safe | seen every other frame | `0x1F0A` |
| Poses | | `0x18269`-`0x1841B` |
| Body | (-8, -27), 16x27; low (-9, -15), 18x15 | `0x1815F`, `0x18167` |

The table below is what the video showed. Its jump (4 px per frame, peak 67-69), top fall (8), landing and throw-back were misread;
measured again at 44.63 s with a camera that stands still, the jump rises 3.69 px per frame, as in the ROM.

Method: each video frame was matched against the ROM's own map (for the camera) and hero frames (for pose
and position). Positions are good to about 1 px. Source: 44.0-46.2 s, 46.6-48.1 s, 64.9-65.4 s.

| What | Value |
|---|---|
| Run | 2 px per frame, after a first step of 6 frames at about 1 px |
| Run poses | 6 frames each: Raita 14 then 11 12 13 12, Azuki 13 then 10 11 12 11 |
| Jump | rises 4 px per frame for 11 frames, then gravity 80/256 px per frame per frame; peak 67-69 px |
| Jump pose | one frame throughout: Raita 15, Azuki 14 |
| Landing | frame 2 for 3 frames, no movement |
| Raita punch | 25 for 5 frames, 26 for about 6 |
| Azuki slash | 25 for 3, 26 for 8; second press 27 for 9, 28 for 5 |
| Raita air kick | 35 |
| Azuki dash in the air | 38 for 9, 39 until landing, then 29 for 5 |
| Raita charge | 36 36 44 repeating for about 10 frames, 45, then 46 47 47 36 repeating; release 38 |
| Stand | frame 0, still (seen during dialogue, 236.3-237.2 s, both heroes) |
| Top falling speed | 8 px per frame, held for several frames (Raita, 87.0-87.15 s) |
| Azuki charge | after the slash: 29 for 6 frames, 42 for 6, 43 for 2, then 44 and 36 for 2 each, repeating (1514.7 s) |
| Azuki release | 28 for 6 frames, shot leaves after about 2; 37 for 4; 29 for about 30 (1515.5 s) |
| Charge shot | 8 px per frame, about 17 px above the feet, two pictures alternating every 2-3 frames |
| Punch while running | Raita kept moving 0.7-0.9 px per frame (two clips, 71.0-71.3 s); the port uses 1 |
| Crouch | Raita 10, Azuki 9 |
| Drop through platform | Raita crouched, showed 18 for about 8 frames, then fell (214.95-215.25 s) |
| Hurt | frozen about 10 frames (Raita 19, Azuki 18), then thrown back at 2 px per frame, rising at 3 with normal gravity (Raita 22, Azuki 21) |
| Down | lands on its back (Raita 23, Azuki 22), bounces about 6 px, stands up 24-28 frames after landing |
| Damage | exactly one cell of life for every blow (ROM `0x2EC7`). The 3-4 px once read at 63.2 s and 71.8 s were wrong |

Hurt sources: Raita 63.17-64.1 s, Azuki 71.73-72.8 s, one hit each. Assumed, not seen: that B is what makes a
crouching hero drop, that Azuki's drop frame is 17 (it looks like Raita's 18), and that the slide comes from running
rather than from holding the direction.

## Stage 1 robot (video B)
| What | Value |
|---|---|
| Guard | frame 0 for 17 frames after landing, then it walks (ROM) |
| Walk | 1.65 px per frame; frame 3 for 10 frames, then 2 |
| Attack | starts about 28 px away with frame 9; both measured attacks were interrupted |
| Hit | frame 6, about 8 frames; sparks show dot 4, ball 6, ring 6 frames |
| Beaten by | two slashes (51.5 s) or one charge shot (87.4 s) |
| Launch | 2 px per frame back, rising at about 6 with gravity 80/256, frame 7, peak about 59 px |
| Down | frame 8 for about 32 frames, turning white near the end |
| Explosion | ring of 8 pieces from about 10 px out, growing about 2 px per frame |

The jump fit was within 0.6-1.2 px on three jumps (two of Azuki's, one of Raita's); similar combinations such as
12 frames and 88/256 fit about as well. All four measured jumps reached the same height, so whether a
short press gives a lower jump is **not known**; the port ignores it.

## Level 1 areas
| Area | Map | Background | Seen in video B |
|---|---|---|---|
| Street | 39 | 44 | 0:45-1:37 |
| Truck road | 40 | 44 | 1:38-2:30 |
| Steel building | 41 | 45 | 2:33-3:22 |
| Open framework | 42 | 46 | 3:23-3:55 |
| Boss | 123 | 46 | 4:07-4:20 |

An area ends when a hero touches a collision `20` cell. "START" shows for about 1.5 s on arriving.

## Other level 1 enemies (video B)
| What | Value |
|---|---|
| Spring robot hop | 2.5 px per frame, rising at 7 (ROM; 6.5 by eye) with gravity 80/256, frame 10 (108.4-110.0 s) |
| Soldier | frame 2 arm back, 4 thrown; its pickaxe leaves about 50 px above the feet (137.4 s, 141.6 s) |
| Pickaxe | heights read by eye at 141.6 s fit the ROM's numbers (up 4, gravity 0.125) within 3 px on average, if its middle starts 31 px above the feet |

## Level 1 boss (video B, 246.9-259.5 s)
A robot of balls, called "YUNOHE" on its bar. Its parts are tiles of block 21, palettes `0x2AD67` (body; fitted to
three balls, average error 23 of 255 at the video's muted range, next best 38) and `0x2AD87` (green glow and burst).

- Falls in at about x 230 at 7.5-8 px per frame, squashes about 35 px and recovers in about 24 frames.
- Walks at about 1.75 px per frame and stops about 70 px from the hero.
- Raises a fist holding a green ball, then throws it out on a chain in about 8 frames; a green burst follows.
- Turns red when hit and fades back in five steps of two frames: colours 1-6 from the sets listed at `0x2ADA7` (`0x24E89`-`0x24EC8`).
- When beaten it stands for about 0.8 s, then falls apart ball by ball, the head and eyes last.
- Life bar: 80 px, filling one a frame. Bars are described by records from `0x1D43F` to `0x1ED01`, with their length in tiles and the health each px stands for
  (`0x42A4`). Its health is in the ROM, how it fights is by eye.

## Level 2 (video B, 347-670 s)
Order: museum hall (map 53), storage (54), great hall with a fighter (128), aquarium (55), tunnels (56), last boss (129).

| What | Value |
|---|---|
| Dinosaur | set `0x1A2FF` frames 0-9: walks 0-2, stands 3, breathes fire 5, hurt 8, thrown 6, lies 9. Palette `0x29795` |
| Clay idol | same set, frames 10-18 turning, 19-20 whirling; hangs in the air. Palette `0x29775` |
| Their palettes | colours fitted to sharp pictures (408.27, 416.45, 417.05, 417.85 s), then searched for: errors 10 and 13 of 255, next best 49 and 22 |
| Fire breath | about 1.4 s (416.3-417.7 s); flames of block 0, tiles `66` `65` `60`, reach about 40 px |
| Pots | block 6 in the hero palette: open `00` and `03`, body `20`, lid `22`, bubbles `4A` `4B`. They stand on the metal plates drawn in the floor |
| Green doors | solid in the map; seen blown up at 589-592 s. The port lets the heroes break them |
| Fighter, "KAGE" on his bar | set `0x1D7AC` frames 24-36, palette `0xC58CB` (chosen by eye) |
| Octopus, "TAKO" on its bar | block 23, palette `0x1DCEA`, its water `0x1DCCA` (the palette before it; by eye). Head `CC-CF AE AF`, face `66-6B`, neck `83`, neck's head `80`, ball `B8` |
| Octopus | comes up for about 2.5 s at a time, at different places; necks 45-75 px high rise from splashes and spit |

Placeholders: the bosses' speeds and pauses, how the fighter picks his moves, and that hitting a neck hurts the octopus. The
small sparks in the tunnels were the balls of fire (below). The talks are under "Talks".

While looking for the octopus's palette, one search ran over the whole ROM, so also over the sound program's bytes
(`0xD0000`-`0xD1498`) and other code, reading them only as colours. It found nothing there that was used; later searches
were kept to `0x1A000`-`0x2C000` and `0xC5000`-`0xC6000`.

## Level 3 (video B, 739-1173 s)
Order: forest with ponds (map 66, background 71), logs over thorns (67, 72), bridge (68, 73), castle gate (134), clockwork
(69, 74), lifts (70, 74), roof with the bosses (132). Map 133 is the talk at the hut afterwards, not in the port. Which
background goes with 132 and 134 is by eye. The front layers all use palettes `0x2989D`.

| What | Value |
|---|---|
| Hedgehog | set `0x1A455`, layouts from `0x1A445`: walks 0-2, curls 3, ball 4-6, uncurls 7, beaten 8. Palette `0x2997D` (fitted to 759.6 s: error 8 of 255, next best 40) |
| Fish | block 8: `08` normal, `48` puffed up, `4C` beaten. Palette `0x2995D`, by eye |
| Fish's leap | about 2.4 s above the bridge; up 50-56 px, puffed up for about 24 frames, drifts 0.78 px per frame (902.9-905.6 s, 911.4-912.6 s) |
| Floating logs | block 8 `00`, palette `0x2997D`, 64 px long. Left edges 1104, 1376, 1920, 2048, 2144, 2272. Bob with 12-22 px showing, low to low 0.8 s; sink at 1.3 px per frame under a hero (764.9-765.3 s) |
| Falling in | costs one cell of life; the hero comes back beside the other one (766.4-768.4 s) |
| Collision `02` | under the ponds, from 48 px below the surface, and among the thorns: where heroes are lost |
| Lifts | block 7 `2A`, left half, mirrored; palette `0x2999D`. Up and down 81 px, 1 px per frame (ROM), each at its own moment (1071-1089 s). Left edges 424, 536, 664, 936, 984, 1048, 1288, 1544 |
| Wheels | block 7 `08`, mirrored, palette `0x2995D`. On floors half sunk, 1.5 px per frame (1074.9-1077 s); back and forth between walls (1021-1026 s and ROM) |
| Spears | block 7 `40` (upright), `52 53 44 45` (level). From holes in pillars and ceilings, 10 px per frame, when somebody steps on a plate (954.6-956.0 s and ROM) |
| Blue plates | block 7 `46`, mirrored, palette `0x2997D`; `66` turned over is the white gleam |
| The twins | set `0x1E091`: robot 0-4 and 14-19, bird 5-10, hurt 11-13, hound 20-26. Palettes `0x2A297` (NIN1, fitted: error 13, next 56) and `0x2A2B7` (NIN2, the next one; by eye) |
| Their bombs | block 25 `0A`, bursts `00`-`08`, NIN1's palette. Dropped by the bird (1143.9-1144.9 s) |

The talks are under "Talks". Missing are the
little round walkers in block 7 (`00`-`07`, `20`-`25`), which no list places anywhere.

Our own rules: the computer's hero loses nothing by falling and does not weigh down logs.

## Title screen
Source: https://www.youtube.com/watch?v=qS3NMDGt5NY (original Japanese version), 64.5-76.2 s. Video B has a translated title.
- **Art**: skyline block 197 (2-bit, 119 tiles), menu lettering and window frame block 200, both heroes block 212, logo and
  copyright line block 215. Block 213 is the 2017 version of the logo. How the tiles are put together was found by
  matching them with the picture, and is in `title.py`. The picture sits one line higher than the 8-pixel grid; the port leaves that out.
- **Skyline**: 5.5 % of its picture is not explained by the tiles. Its last row is outside the video: PLACEHOLDER, a copy of another row.
- **Colours** are measured from the video. No palette in the known data fits them, so they can be a little off. The skyline's
  were grouped by us into 15 sets of three (the console allows 8), plus one for the stars.
- **Timing**, read every 4 frames: fades in over about 20 frames; PRESS START 16 frames on, 16 off; the chosen line 32 on, 32
  off, lit at once after a change; after choosing it flashes for about 60 frames, then fades out over about 18.
  The flashing was too quick to measure; 2 frames is a PLACEHOLDER.
- **Menu open**: everything behind the logo loses about 64 of 255 in brightness, which leaves the sky black.
- **Music**: song 20. The sound at 62.5, 64.8 and 71.5 s matches it at 57.9, 60.2 and 66.7 s (correlation 0.47-0.53; next is 19,
  whose ending is the same music), so it plays on from the scenes before the title. The port starts it from the beginning.
- **Ours**: the wider arrangement (logo in the middle, heroes at the right edge, skyline repeated), the game showing itself after
  30 s, going back to the title after the game, and the second player's keys. The scenes before it are in `opening.py` (the maker's logo of 1994 is not in this ROM, so it starts at the skyline).

## HD graphics
H switches it. Two patches, of no use without the ROM, as they only hold differences and no colours (`hd.py`):
- `hd/heroes.patch`: all 107 hero frames, redrawn by an image model from the originals and brought back to the original palette.
- `hd/everything.patch`: enemies, bosses, scenery, effects, items, lettering, title, opening and ending (5457 pictures). The people and
  robots among the enemies and bosses (245 frames) are redrawn by an image model like the heroes: `tools/hd_redrawn.py` turns the
  sheets in `extracted/hd/` back into pixels of the original colours, and `hd_build.py` puts them over its own. What is built from
  single tiles (fish, pots, octopus, dragon, the first and the last boss) and all the rest is computed: each picture is doubled along its edges, then every pixel gets a colour of that picture or the middle of two of them.
  `py tools/hd_collect.py`, then `py tools/hd_build.py`, make it anew in about a minute. A picture is found by the pattern of its
  colours, so recoloured and mirrored ones share a drawing. Unknown ones (such as the turned links of the last boss) are enlarged.

## Levels 4 to 6
Source: the longplay https://www.youtube.com/watch?v=qS3NMDGt5NY: level 4 1084-1420 s, level 5 1468-1801 s, level 6 1870-2470 s.
Times of single things are in the class descriptions of `cave.py`, `palace.py` and `fortress.py`.

| What | Where |
|---|---|
| Arm robot, miner | set `0x1A7BF`, frames 0-12 palette `0x29B29`, 13-18 `0x29B49` |
| Dragon, NORE and Master | block 9 `0x29B09`; NORE's ball `0x1E5DB`; Master's arms block 26 `0x1E5BB`, clown set `0x1E287` |
| Rabbit, acrobat | set `0x1ABB1`, frames 0-9 `0x29E1B`, 10-23 `0x29DFB` |
| Hover platform, blade, missiles | block 10 `0x29E3B`; missiles block 28 `0x2A2F7` |
| Jet robots | set `0x1AE21`, `0x2A1F7` and `0x2A217` |
| Galko's gifts, villain, moths | block 31 `0x2AA5A`/`0x2A44D`; set `0x1EBDC` `0x2A44D`; block 29 `0x2A46D` |
| Last boss, doctor, ships | blocks 32 and 34 `0x2A1B7`; set `0x2BCD0` `0x2A257`; block 37 `0x2AA5A` |
| Kage without his mask | the ninja's frames 0-23, `0xC58CB`, in level 6 `0x2A277` |
| Collision `03` | lava |
| Maps 174, 178, 182 | have no collision table: their floors are ours, read from the picture |
| Map 84 | its right half belongs below its left half |

- **Songs**, 6.6 s of the video's sound against all 21 songs (correlation, next best): cave and factory 1 (0.35/0.26, 0.55/0.25),
  train 3 (0.43/0.21), palace 2 (0.26-0.34, often not the best, but its title is "Dan's Palace"), all of the fortress 11
  (0.56/0.41, 0.45/0.24, 0.40/0.25), Kage 13 (0.33/0.30, 0.39/0.35), big bosses 12 (0.44/0.34, 0.48/0.23), escape 8 (0.47/0.41).
  Unclear: 14 for the last two bosses, 12 for Galko and Meke.
- How bosses, platforms and traps work is under "Rules read from the ROM's code".

## Ending
2478-2646 s: the harbour (map 124 before map 147, glow measured at 2490 s), then the staff roll in the first street (map 122 before 127).
Staff roll song 16 (0.51-0.67, next 0.28-0.43, five places); the harbour's 15 is a guess from its title. The names are read from the
video, where they are in hiragana, and written in our letters. What the characters do follows the scripts (see Talks); the staff's cards are at
`0xB39E1`-`0xB7000`.

## Camera
Across, it goes an eighth of the way to the hero (or the middle of two), at most 8 px a frame. Up and down it does not follow anybody
(`0x4EB1`-`0x5036`): each area has a list of heights, by where the view's left edge is; it goes a 16th of the way, at most 2 px a frame, and
shows from 160 px above that height, between 0 and 255. The lists are named in the areas' records (14 bytes each, at `0x2929D`, `0x29483`,
`0x297B5`, `0x299BD`, `0x29B69`, `0x29E83`). The port uses them, except on the stairs (map 95), which it stacks up differently.

## Wide view
The maps of the story scenes are at least 512 px wide, so the wide view shows more of them. Those who wait just outside the original's 256 px
are drawn further out (`Stage.seen_at`); in the opening they set out earlier instead.

Tiles with bit `0x2000` set in their metatile word stand in front of the characters, in every level: trucks, crates, the fence at the exit, water.

The original's enemies notice a hero 72-210 px away, enough for its narrow screen. In ours those near the edge stood idle, so our
rule is: whoever is in view notices the heroes, except at the edge of a pit, and shoots half as often from beyond the old distance.

## Rules read from the ROM's code
Read on 2026-12-22 with our own disassembler; no listing is kept. Addresses are file offsets.

**Who stands where.** Each area's start-up code copies a list: a count, then six bytes per enemy: column, row, bank, address (two
bytes), one extra. Position is column * 16, row * 16: the middle and the feet. An enemy wakes 18 columns right of the view's left edge
or 8 columns left of it (`0x5180`-`0x5230`). The offsets of all 26 lists are in `placements.py`, which reads them at run time.
Nearly every entry lands exactly on a floor of its map, which confirms the reading. Boss rooms have no list.

| Address | What | Health |
|---|---|---|
| `0x10B04` `0x1115E` `0x09C60` `0x116DA` | robot, gunner, pickaxe soldier, spring robot | 300 |
| `0x1392D` | robot in hiding: bursts out 16 px right and 32 below when a hero is within 64 px | 300 |
| `0x0A861` `0x0A356` `0x0AEF9` | dinosaur, clay idol, pot | 600, 100, 300 |
| `0x11BE4` `0x1212F` | hedgehog, fish | 300, 50 |
| `0x12405` `0x22DFD` `0x0B261` | arm robot, miner (only one in the game), dragon | 300 |
| `0x0B991` `0x12892` `0x0BFBB` | rabbit, acrobat, jet robot | 300, 800, 300 |
| `0x13B89` | breakable: green doors (extra 1) and cracked pillars in the castle (2-5) | 300 |
| `0x136A9` `0x13356` `0x13259` `0x13831` | plate, wheel, blade, lamp | - |
| `0x26936` `0x26A6B` | ball of fire going left / up at the speed in the extra byte, turning back at solid cells | - |
| `0x266A7` | trap of fire; extra = which shape | - |
| `0x12D55` `0x12D93` `0x13029` `0x13067` `0x2100E` | lifts, logs, hover platforms, the exit | - |

**Plates** set off the spears in the table at `0x1CE7D`, once per step: `0x1348C` down, `0x134D0` left, `0x13514` right.
**Traps of fire**: table `0x1ED48`: list of balls (angle, distance), first angle, size, turning speed, and steps: turn to an
angle, wait, grow or shrink, go back.

**Platforms** (x is the middle in the list; feet stand 15 px above y, 31 for logs)

| What | Rule | Where |
|---|---|---|
| Lift, and hover platform `0x13067` | 81 frames up, 81 down, 1 px each, beginning at the bottom | `0x12F63` `0x1321B` |
| Hover platform `0x13029` | begins leftwards, 1 px a frame, turns where the cell 32 px ahead is solid, slowing by 80/256 | `0x131C3` |
| Log | sinks 1.25 px a frame for as long as it is stood on; otherwise pulled to its level: 13/256 up a frame (at most 1), 8/256 down (at most 0.625) | `0x12FA1` |

The moments at which the lifts and logs set out are ours: in the ROM each starts when it comes into the narrower view.

**Traps**

| What | Rule | Where |
|---|---|---|
| Lamp | all go by one clock of 128 frames: glow at 64, lightning from 80, 80 px down, 4 wide. Corrects "they take turns" from the video | `0x138B3` |
| Blade | falls 10 px a frame when the clock (64 frames) equals x / 8, until it meets the floor; rises by 2 | `0x1328A` |
| Wheel | 1.5 px a frame, falls, turns at what stands 16 px ahead; takes 300 | `0x13356` |
| Plate | works again 6 frames after the last foot has left it | `0x1378C` |
| Spear | starts at its place in the table, sticks in the wall for about 15 frames | `0x135AD` |
| Ball of fire | its middle has to be inside a hero; rests 10 frames when it turns | `0x26936` |
| Traps of fire | angle 0 is straight up; distance * size / 512 | `0x2678B` |
| Cannon | at 2304,128 in the light halls, 600: waits 100, opens 8, fires 60, closes 32. Its beam is 64 px high, crosses the whole area and takes 603 from robots too. The "beams" once placed by eye were this one | `0x261DF`-`0x266A6` |
| Escape | an explosion every 4 frames somewhere in the picture, harmless; the picture shakes by 2 px | `0x22217` |

**Who hits whom.** A blow is a point in front of whoever strikes; it lands inside a box of the other (`0x20401`-`0x20560`). Traps
use boxes and strike everybody (`0x206C5`-`0x208C2`). Bodies that overlap are pushed apart, each by half and by less than 3 px
(`0x208C3`-`0x20A00`). The heroes' boxes: 16 x 27, crouching 18 x 15 (`0x1815F`, `0x18167`). Every kind of enemy has its own, most of
them 20 x 30; they are in the classes.

**Bosses** (what each does is in its class)

| Who | Where |
|---|---|
| First boss: walks up, punches; poses in block 22 | `0x24600`; movements `0x2AB12`-`0x2AC7A` |
| Fighter in the museum, Kage, Kage with the beam | `0x14000`, `0x149DA` |
| Octopus, and its necks: dragon, then drill, then sign | `0x1580E`; order `0x1D973` |
| Twins | `0x162CE` |
| Master | `0x16980` |
| Meke: three rows of openings for his rockets | `0x17340`; rows `0x1E62E` |
| Galko, her pillars | `0x23E10`-`0x24560` |
| Capsule: first the wall, then the core | `0x23244`-`0x23C80` |
| Iron face; last boss and its young | `0x25280`, `0x25BCE` |

Pictures made of loose tiles are lists of four bytes per tile: x, y, number, flags (`0x1604`). Sines come from the table at `0x18F99`.

**Bosses' health**: YUNOHE 1030 (`0x2469E`), fighter in the museum 2000 (`0x1413A`), octopus 2000 (`0x15865`), twins 1400 each
(`0x161B2`, `0x1621D`), Kage 2500 (`0x149CF`), Master 1800 (`0x169C4`), Meke 2400 (`0x17369`), Galko's pillars 2000 each (`0x2445C`),
capsule 2000 (`0x23AE4`), iron face 1000 (`0x252A3`), last boss 4000 (`0x25BDA`).

**Heroes.** Four cells of life (`0x5271`), one more and all refilled at 50,000, 150,000, 250,000, 350,000 and 450,000 points
(`0x18255`, `0x3721`). Every blow and every fall costs one cell. What their blows take (`0x1816F`-`0x1824B`): Raita's row 60, 60, 88,
365, kick in the air 90; Azuki 40, second press 120 and 171, in the air 70; charge shot four times 80. The 90 and 70 are crouching attacks, not kicks in the air; those take 100 and 110.

**What the heroes can do**

| What | Rule | Where |
|---|---|---|
| Jump | rises 4 px a frame while B is held, at most 12 frames; the computer's heroes always jump full height | `0x22BB` |
| Raita's row | four blows (60, 60, 88, 365); each needs the one before to have landed, a miss on the third starts over | `0x2341`-`0x2602`, poses `0x182A8`-`0x182E0` |
| Azuki's second slash | only after one that landed | same |
| Crouching attack | Raita frame 34, takes 90; Azuki frame 31, takes 70 | `0x2603` |
| Attack in the air | frame 35, 100 / 110, until landing or a hit | `0x26C3`, `0x181A1`, `0x18205` |
| Raita's rising blow | forward, down, forward + attack within 15 frames; 100, knocks down | `0x32C7`, `0x181B5` |
| Azuki's dash | attack again in the air with a direction held; 3 px a frame, 70, knocks down | `0x333D`, `0x18219` |
| Joint attack | a charge shot that meets the charging partner: Raita rushes 6 px a frame for 18 frames (780), Azuki fires a beam (80 a piece, every 4 of 39 frames, 10 px a frame) | `0x2829` `0x2CFA` `0x2B18` `0x2987` `0x1824B` |
| Charge shot | starts 16 px ahead and 16 up; the pose afterwards lasts 15 frames | `0x28E4`, `0x18302` |

The option word at `$00B4` starts as 0x8600: special moves on; double jump (0x4000) and hitting each other (0x100) are off, and the
port has neither. Ours: a computer partner only catches the shot when charging, and the last few turns count, so rolling through
the diagonals works.

**Camera.** Sideways an eighth of the way left, at most 8 px a frame, to the middle of two players (`0x4EC0`-`0x5036`). In height the ROM
follows a list per map, a sixteenth of the way and at most 2 px; the port follows the hero instead, since its view is wider.

**Points** (called with an amount in decimal digits, `0x21430`-`0x214B5`). Every blow that lands gives 10 (`0x23E8` and others).

| Whom | Points | Where |
|---|---|---|
| Soldier, idol, robot, spring robot, hedgehog | 200 | `0xA30F` `0xA709` `0x110EC` `0x11BBD` `0x120E8` |
| Gunner, pot | 300 | `0x116CE` `0xB13E` |
| Dinosaur, arm robot, miner | 700 | `0xAEB2` `0x1284B` `0x2317C` |
| Fish 100, rabbit 500, jet robot 800, acrobat 1000, dragon 1200, cannon 5000 | | `0x123F9` `0xBF74` `0xC596` `0x12D3B` `0xB7A6` `0x2623D` |
| Neck of the octopus 1000, clown's arm 2000 | | `0x15EB3` `0x16F45` |
| Fighter in the museum 3000, each twin 3000, Kage 10000 | | `0x14885` `0x16912` `0x15175` |

**Bonus** for both heroes once an area's bosses are beaten, counted up by 100 a frame (`0x214B6`-`0x21524`): first boss 7000 (`0x6AAF`),
octopus 10000 (`0x76A0`), twins 12000 (`0x81FB`), clown 15000 (`0x10AB8`), Meke 20000 (`0x9718`), capsule 23000 (`0x22835`), iron face
13100 (`0x25492`), last boss 39900 (`0x22A1B`). Which of them belongs to which area was judged by the order of the code.

**Who plays.** A game starts with both heroes, Raita alone or Azuki alone (`0x52B4`, `0x52CD`, `0x52E6`), and nobody else follows a
lone hero. What chooses between the last two was not found; the port starts with Raita. A second player can join for a credit
(`0x10092`-`0x10210`), and so in the port. The computer's partner is only there while the game plays itself.

**Credits.** 3 for one player, 2 for two (`0x52B2`-`0x52E9`).

**Fighters at an edge** with a hero below: the one in the museum lunges off it (`0x1435F`), Kage just runs on (`0x14BFC`); both turn to
the hero after landing.

**Score table** after the staff roll: 90 scores of four bytes in decimal digits, lowest first (`0x29135`). Each player's place is found
in it, the other player included. Checked against a recording (YouTube qS3NMDGt5NY, 2649-2662 s): 249,400 and 347,700 points gave
places 48 and 38. The pages after "THE END" (`0xB3F2A`) hold the words of the theme song; the port leaves them out.

**How they move** (gravity 80/256 unless noted):

| Who | What | Where |
|---|---|---|
| Robot | walks to and fro, turns at walls and edges; punches a hero 20 px in front: 15 frames back, 18 striking, 15 to recover | `0x10C7F`-`0x10E9F` |
| Gunner | stands 20, aims 26, fires, recovers 25, whatever the height, within 256 px; ball 3 px per frame | `0x112D5`-`0x113DA` |
| Soldier | stands 20, throws after 15; the pickaxe rises at 4, gravity 0.125, sideways a 64th of the distance per frame | `0x09DDE`-`0x09F3D` |
| Spring robot | stands 8, hops 7 up and 2.5 along, lands 15, punches 18, 15 to recover; turns with a hop of 2 | `0x11830`-`0x11985` |
| Dinosaur | walks 1.19; within 60 px warms up 50, breathes 100, rests 50 | `0x0A9AD`-`0x0AC7B` |
| Pot | round of 102 frames; 30 after opening one bubble each way: 1 along, 3 up, gravity 0.082 | `0x0AFC0`-`0x0B01C` |
| Hedgehog | walks 0.75; within 90 px curls 8, hops 4 up, rolls 3 px per frame for 42 | `0x11D43`-`0x11EA7` |
| Acrobat | jumps 6 up and 2.5 along, lands, turns, kicks 8 + 8, rests 10 | `0x129E8`-`0x12B0C` |
| Arm robot | never walks; arm out within 85 px | `0x12555`-`0x12610` |
| Lifts | 81 frames up, 81 down | `0x12F63`-`0x12FA0` |

Idol, rabbit, dragon, fish, jet robot and miner follow the ROM as well (the miner only stands there); the addresses are in their classes.

**Things left behind.** The extra byte is the number of the thing; 0 looks it up at `0x1D141` with (place in the list * 6 / 4) mod 16.
Table `0x1D151`, names `0x28001` + 32 each. A coin found that way becomes a red battery while a hero has fewer than two
cells of life (`0x13D66`). They pop up at 5, vanish after 300 frames, blinking for the last 90. AKADEN gives one cell, else 500 points; KURODEN
all, else 2000. All 29 with their points and pictures are in `items.py`; those of level 6 are drawn from block 12, not checked
against block 11, which has other pictures at the same tiles.

## Talks (ROM code and data)
- 35 scripts lie in bank 0xB from `0xB9785`; the code that starts each is at `0x26B8E`-`0x27169`. Which area each belongs to follows from
  the scene that starts it and the map that scene loads. The tables in `talks.py` hold the result. `0xB9785` comes before level 1. Two scripts,
  at the very end (`0xBD76F`) and in level 6 (`0xBBDA6`), say nothing.
- A script can ask whether a button was pressed to leave the scene out (`0xC5ADC`). Taking that for "yes" once made `0xB9785` look
  empty.
- What is said depends on who is there (`0x7FEF4E`: 1 Raita, 2 Azuki, 3 both); a lone hero has about 70 lines of their own.
- Songs in the scripts count from 1 (routine `0xB81D5`); the port counts from 0. By this the first boss has song 12, not 5, which is only for his talk.
- **Before level 1** (map 122 before 127, as in the staff roll): seen in the longplay at 78.5-110 s. Galko and two robots arrive, the
  heroes appear in school uniform, change, and the robots are sent at them. Ours: the red of the fires, how the heroes arrive,
  and the part of the sky.
- A script is a row of commands, each a word and its arguments: show a portrait, type a text, wait, jump, call, compare, and orders to the
  characters to walk or pose. The port follows them all (`stage.py`): the orders
  written in the game's own machine code were read at `0x178AE`-`0x17C1D`, where everybody begins at `0x26B7A`-`0x27180`.
- The scene before level 4 plays at the bottom left of the lava cave, where its floor and its hole fit; the level itself begins at the top.
- Text is Shift-JIS, two lines of up to 13 characters. The lettering is at `0xCAEF0`: pairs of a character (without its top bit) and the
  distance to its picture, 64 bytes of 16x16 in 2 bits, 207 of them.
- A portrait is described by five bytes: where its tiles are in bank 0xC (4x4, 4 bits), the bank, where its colours are in bank 1.
- Ours: the window's look and place, how long a finished text stays (40 to 120 frames, or until a button is pressed), the
  part of the map seen in the scenes between areas, and the English in `english.py`, a new translation from the Japanese. "Cyber Citizens"
  stands for *kaizou chounin*, a "remodelled townsperson", itself a pun on *kaizou choujin*, a "remodelled superhuman".

## Lettering (data block 1, 2-bit tiles)
Tiles `00`-`3F` follow ASCII from the space, with a few replaced by symbols. Portraits for the life bars are
`05 06 1C 1E` (Raita) and `3B 3C 3D 3E` (Azuki). Big words, two tiles high: START `80`-`86`, "GE" `87`-`89`, GAME
`8A`-`8F`, OVER `A0`-`A5`, CLEAR `A6`-`AD`. Their colours in the port are chosen by eye.

## Items, score and continues (video B)
| What | Value |
|---|---|
| "LIFE" and "MAX" | rise from the red and the black battery (113.8 s, 129.6 s, 915.3 s) |
| Picking up | not while the thing still flies up (`0x13E20`-`0x13EB3`); its box is 8 or 16 wide and high (`0x1D151`); its name shows for 100 frames; the word rises 1 px for 20 frames and stands for 20 (`0x13EDA`) |
| Going away | after 300 frames, blinking every other one for the last 90 |
| GAME OVER | song 10, then 500 frames (`0x5BC8`-`0x5C15`) |
| No life left | the hero lies there, explodes, and CONTINUE counts down from 10 about once a second (912.9 s) |
| Continuing | takes a credit, adds 1 to the score, refills the bar in about 0.6 s (914.5 s) |

The things themselves are in the next section.

Our own rules: the computer's hero, in the game that plays itself, returns free at count 5, and a game over starts the level again.

## Sound data
First worked out from the data alone, then (2026-12-22) by reading the sound program (file `0xD0000`-`0xD1498`), which settled what was
left. Where the two differ, the program is right. From it:
- **Time**: tempo and song timer count to 10000; sound effects have a timer of their own (133/8000 s). 6 tracks for a song and 2 for effects.
- **Tables** (addresses in the sound memory): instruments `0x0E52`, drums `0x0E47`, pitches `0x0C4B`, places left to right `0x0C2C`, vibrato
  `0x0CF5` and `0x0CFD`, effects from `0x1100`.
- **Effects** by number and where the game starts them: swing 0, hit 1 (`0x2414`), pickup 3 (`0x13EB8`), alarm 4 (`0x2F09`), longer life 6 (`0x3756`),
  small 7 (`0x9C58`), blast 8, heavy blow 10 (`0x2529`), cries 28 and 31 (`0x2836`), hurt 29 and 32 (`0x2F21`).

The rest of this section is how it was found before that, kept for its measurements.

- **Samples**: standard BRR. Banks `0xF0000` (slots 0-23), `0xF8000` (24-45) and `0xA8000` (46-63) start with 16-bit
  offsets; each sample is `[length][loop offset][blocks]`, loop = length meaning none. Slots a bank does not own repeat
  one filler offset. The common bank is in the upload at `0x1600`: a directory of `[start][loop]` pairs, then blocks.
  Together the four fill the slots 0-63 without a clash.
- **Songs**: banks `0xD8000` (songs 0-9), `0xE0000` (10-15), `0xE8000` (16-21; 21 is silent). A song is `[length]`, tempo in
  beats per minute, six 16-bit track offsets, tracks. 48 ticks to a beat.
- **Tracks**: `note length gate velocity`; `note|80` repeats those three; `00 length` rest; `80` rest again. `FC` instrument
  (127 = drums, see below), `FA` pan, `F7` volume (inferred), `FD` pitch slide (inferred; the unit is 12/128 of a semitone,
  because slides of 126 and -128 end on the note an octave away),
  `F9` loop start, `F8 n` loop end (0 = for ever), `FE` end. Read this way, 123 of 132 tracks in a song end together.
- **Which song**: note patterns compared with the sound of video B: street and road 0, building and framework 3, boss 5,
  later confirmed by the soundtrack below. Level 2: museum 17 (score 24.7, next 8.6),
  aquarium 9 (17.0, next 7.1), octopus 12 (correlation 0.24, next 0.10). The tunnels were not compared; the port goes on
  with 9. Level 3: castle 18 (0.33, next 0.19), roof 12 (0.31, next 0.28). In the great hall the fighter's speech has
  4 (0.61, next 0.34); the fight itself is most likely 13 (0.32, next 0.26), whose title on the soundtrack, "Kate", also fits
  the "KAGE" on his bar.
- **Soundtrack**: https://www.youtube.com/watch?v=H3xij_Wc0ZU is a clean recording of all songs with titles. Each of 16
  clips from it matched one song and no other: Busy Street and Deep Forest 0, Attack! 1, Dan's Palace 2, Storehouse 3,
  Pirate 4, Puppy Drama 5, Stage Clear 6, Victory 7, Imminent Danger 8, Aquarium 9, Game Over 10, Worrying State 11, the four
  bosses 12, Kate 13, Final 14 (or 16), Revelation 15, Museum 17, Factory Temple 18, Staff Roll 19, Opening 20.
  An earlier version used 7 for a cleared level. In the video that tune was too covered by noises to tell, but it lasts
  about 3.3 s, which fits 6 (3.9 s) and not 7.
- **How the next points were measured**: 24 clips of 16 songs from that recording as loudness per semitone (up to 4.7 kHz), and
  9 clips up to 14 kHz. Each clip is explained as a sum of our instruments; what changes the remaining error is kept.
- **Tempo**: a tick lasts 8000 * 60 / (tempo * 48) timer steps of 1/8000 s, rounded down, times 0.986. All 24 clips then
  agree within 1 %, 0.1 % on average. Songs 1 and 18 are nearer 81 and 83.4 steps than 80 and 83, so the rounding may not be exactly this.
  Without it the songs were 1-3 % slow, which also spoiled the first round of fitting.
- **Samples**: as public hardware documentation says, values past 15 bits wrap round, and a repeat goes on from the values
  before it. Samples 33 and 34 depend on it (34 is a buzz, heard as a rising sweep in song 0).
- **Drums** are numbered as in General MIDI, not by sample: 36 is slot 2, 38 and 40 slot 4 at -4 semitones, 41-50 slot 5
  (-18, -8.5, -2, +2.5), 42 slot 6 at -4. What 46 and 69 play is a guess. They ring until the next note on their track.
- **How notes sound**: loudness is in proportion to the velocity; held notes fade to 0.9 in a second (14 and 18 to 0.2, 29 to
  0.4, snares to 0.003) and stop almost at once when they end. Against what their wave
  lengths suggest, 12, 17 and 19 sound one octave lower, 16 and 28 two (both uncertain) and 31 one higher; 13, 14 and 34 sound as
  expected. Notes with the same start are chords, and a note that begins as
  another ends can be tied to it and slide there. The octave of 28 is uncertain.
- **Echo**: 48 ms, strength about 0.28, repeating at about 0.2; measured again after the changes, still the best.
- **Result**, finished songs against the recording (correlation): 0.51 before this round, 0.67 after, better in all of the
  14 clips compared. Weakest is song 13 (0.41 to 0.46), for an unknown reason.
- **Sound effects**, compared with video B: Azuki's cry slot 57 (0.64, next 0.29), Raita's cry 52 (0.52, next 0.29), a
  hit 36 (0.31-0.33), a swing 35 (0.43-0.46). Nothing was found at jumps, so the port's jumps are silent. The explosion
  (49) is only the closest of those tried; the charge shot (37) and the pickup's sample (33) are guesses.
- **Clicks**: the port once changed the loudness of a voice in jumps, 60 times a second, and cut a voice off when another took its place. Both
  clicked. Now loudness changes over 5 ms (ours; the console does it otherwise). In the remix of song 0, sudden spikes away from any
  note's start fell from 61 to 14.
- **Tuning**: a note number is a MIDI note. Each instrument's own pitch was first measured from its wave length, then fitted to about 0.1 semitone. The port's songs
  0 and 3 correlate with the video at the right place (0.29, 0.24) and not elsewhere (about 0.06).

## Unknown
- Raita frame index 41 has a piece using tile 5 of a 5-tile row, so the frame doesn't supply it.
  We draw nothing there; check what the console shows.
- Colour 6 (yellow) also darkens and brightens over time in the video.
- Marked PLACEHOLDER in the code: the rhythm of the plate's gleam and how long the title waits. By eye: some colours, how the first boss fights.
