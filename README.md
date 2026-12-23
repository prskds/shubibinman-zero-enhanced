# Shubibinman Zero, in Python

An unofficial, reverse-engineered Python port of *BS Kaizou Choujin Shubibinman Zero*, a Super Famicom game first broadcast
for the Satellaview. It runs in widescreen, with the story in English and with HD graphics.

**You need your own copy of the ROM; it is not included.** Graphics, music and level layouts are read from it while you
play. The game code here is our own, written from what we learned by studying the ROM and videos of the original. The HD
graphics come as patches that hold only what differs from the original art, so they need the ROM too.

| | |
|---|---|
| ![The street in level 1](docs/images/street.png) | ![The octopus in the aquarium](docs/images/aquarium.png) |
| ![The forest in level 3](docs/images/forest.png) | ![The lava cave in level 4](docs/images/lava-cave.png) |
| ![Blades and a hover platform in the palace](docs/images/palace.png) | ![Master in the big top](docs/images/big-top.png) |

*The port with HD graphics on, playing itself.*

## Playing on Windows

1. Download `Shubibinman.exe` from [the latest release](https://github.com/prskds/shubibinman-zero-enhanced/releases/latest)
   and put it in a folder of its own.
2. Put your ROM (`.sfc`, `.smc` or `.bs`) in the same folder.
3. Double-click `Shubibinman.exe`. You do not need Python.

Windows may warn that it does not know the publisher, because the file is not signed: choose *More info*, then *Run anyway*.
Saved games and music are kept in that folder. The program unpacks itself once into `%LOCALAPPDATA%\ShubibinmanZeroEnhanced`;
delete that folder too if you want to remove the game. Only one version of the ROM has been tried.

## Playing with Python

1. Install Python 3.11 or newer, then pygame: `py -m pip install pygame`
2. Put your ROM (`.sfc`, `.smc` or `.bs`) in this folder or in a folder called `rom`.
3. Start the game: `py run.py`

These commands are for Windows; elsewhere, use `python3` instead of `py`. Only one version of the ROM has been tried:
`py run.py info` tells you whether yours is the same.

What you will see:

1. **The opening**, just under a minute long. Any button skips it.
2. **The title screen.** Press Enter, then choose 1PLAYER (you alone, as Raita or Azuki: you are asked next, and Esc goes back) or 2PLAYERS (both together). If you leave the
   title alone for half a minute, the game plays itself; any button brings the title back.
3. **Six levels**, with story scenes before level 1, between levels, and before and after bosses. Enter skips one.
4. **The ending**, the staff roll, and your score's place in the ranking.

`py run.py play 3` skips the opening and the title and starts a one-player game at level 3 (any level from 1 to 6).
Esc opens a menu where you can save and load (three places), change the controls, go back to the title, or quit. A saved game goes on from the
beginning of the area you were in, with your score, life and credits. Saved games are kept in `saves/`.

## Controls

Every key and gamepad button below can be changed for each player: Esc, then CONTROLS. Choose a line, then press the new key or
button. If something else had it, the two change places. SWAP GAMEPADS decides who has which gamepad, and RESET ALL CONTROLS
brings back what is listed here. Your choices are kept in `saves/`.

| | Keyboard | Gamepad (Xbox layout) | Second player's keys |
|---|---|---|---|
| Move | arrows | stick or D-pad | J and L |
| Jump (hold for higher) | Z or Space | A | N |
| Attack | A | X | B |
| Charge shot | hold attack, let go | hold attack, let go | hold attack, let go |
| Crouch | down | down | K |
| Drop through a platform | down + jump | down + jump | K + N |
| Change between Raita and Azuki (one player only) | Shift | Back | |
| Pause, continue, skip a talk | Enter | Start | |
| Second player joins a one-player game (takes a credit) | | Start on another gamepad | U |
| Previous / next area | Q / W | LB / RB | |

With two players, the gamepad connected last belongs to the second player, unless you swap them. The stick always moves.

M turns the sound off and on, H the HD graphics. R switches between the remixed music and the console's own sound. T switches the talks between English and Japanese. Esc opens the menu.
These keys and F11 cannot be given to a player.
The game starts full screen; F11 or Alt+Enter switches to a window and back, and `py run.py --window` starts in one.
In a talk, jump or attack hurries the text along.

### Moves

| Move | How |
|---|---|
| Raita's row of four blows | attack again after each one that hits |
| Azuki's second slash | attack again after the first one hits |
| Low attack | down + attack |
| Raita's rising blow | forward, down, forward + attack, quickly |
| Azuki's dash | in the air, attack, then attack again while holding a direction |
| Joint attack (two players) | hit your partner with a charge shot while they are charging one |

## How close is it to the original?

**From the ROM:** the maps, where most enemies stand, how strong they are, how the heroes move, most of how enemies, bosses, traps and
platforms behave, what blows do, the camera's heights, the story scenes, sounds, points, credits, and the ranking.

**Ours, or different:**
- The view is 400x224 instead of 256x224, so you see more of each level and of the story scenes. In those, whoever
  waits for their turn stands further out and comes in a little faster.
- The English story is a new translation. The words of the theme song are left out.
- Saving and loading, changing hero in the middle of a one-player game, the pause, skipping areas and starting at a level.
- How the computer plays when the game shows itself.
- How the first boss fights and a few colours were judged by eye from videos.

[docs/findings.md](docs/findings.md) lists what is known about the ROM and what is still a guess.

## HD graphics

They are twice as fine as the originals and use the original colours and mixes of them. The heroes and most of the
human and robot enemies were redrawn with an AI image model, using the original pictures as the guide. Everything else was enlarged by a program that follows the edges.

The two patches are in `hd/`. Without them, the game shows the original pictures enlarged.

## Other commands

- `py run.py sounds` plays every song and sample
- `py run.py sprites` browses the heroes' animation frames
- `py run.py export` saves the graphics to `extracted/`
- `py tests/test_core.py` runs the tests
- `py tools/build_windows.py` makes `dist/Shubibinman.exe` (on Windows)

## Sound

The music is a remix by default: the same notes and the same recordings from your ROM, but without the console's muffling, with drums,
bass and melodies treated separately, wider and with more room. The sound effects are clearer too. R switches to the console's
own sound and back. `remix.py` makes the remix.

Songs are made from the ROM the first time they are needed, which takes a few seconds, and kept in `extracted/sound/`. The
remixes are made in the background after that, one after another, and each takes over as soon as it is ready. All of them together
take several minutes the first time and about 330 MB.
