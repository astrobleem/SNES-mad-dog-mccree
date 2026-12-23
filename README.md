# Mad Dog McCree for SNES MSU-1

Play the American Laser Games PC CD adventure on an MSU-1 SNES using
a gamepad, SNES Mouse, Super Scope or Konami Justifier. This port builds on
[SNES VideoPlayer](https://github.com/astrobleem/SNES-VideoPlayer)
and [SNES Crime Patrol](https://github.com/astrobleem/SNES-CrimePatrol).

## Download & play

**First-time players need both downloads:**

1. [**Download MadDogMcCree.sfc (ROM)**](https://github.com/astrobleem/SNES-mad-dog-mccree/releases/download/v0.2/MadDogMcCree.sfc)
2. [**Download Mad Dog McCree Converter ZIP**](https://github.com/astrobleem/SNES-mad-dog-mccree/releases/download/converter-v0.1/MadDogMcCree-Converter.zip) to convert your own PC CD. No source checkout, WSL or assembler required.

[ROM release notes](https://github.com/astrobleem/SNES-mad-dog-mccree/releases/tag/v0.2)

**Already have the game converted?** Back up your old ROM and replace only
`MadDogMcCree.sfc`. Leave `MadDogMcCree.msu` and all 297 numbered PCM
tracks together in the same folder. The downloadable ROM adds Konami
Justifier support and uses synthesized feedback sounds. Existing Controls
screens may still show only the Super Scope.

## Convert the movies and play

1. Extract the converter ZIP and put the downloaded ROM in its `prebuilt` folder.
2. Install Python 3.10+ with pip/venv and FFmpeg with the MM demuxer and mmvideo decoder. On Windows, FFmpeg can be on PATH or `ffmpeg.exe` can sit beside the launcher. It uses NumPy and Pillow or installs them in a local virtual environment.
3. Drag your own Mad Dog McCree (USA) PC CD ZIP, single-track BIN/CUE, ISO, or extracted CD directory onto **ConvertMovies.cmd**. Alternatively, put `Mad Dog McCree (USA).zip` next to the launcher and double-click it.
4. Copy the matched ROM, MSU and all 297 numbered PCM tracks from `distribution/` into one game folder. The converter uses your downloaded ROM as a template, with timing data compiled from your disc and the release's synthesized sound effects.

On Linux/macOS, install the same dependencies (see `requirements.txt`) and run this in the extracted converter folder:

```sh
python3 tools/build_game.py "/path/to/disc.zip" --rom prebuilt/MadDogMcCree.sfc --output distribution
```

Allow about 1.5 GB of working space. The kit contains no ROM or commercial media. Full original-disc conversion and the native Windows launcher were not rerun for this standalone kit; the extracted converter's actual synthetic MM decoding, encoding and MSU/PCM packaging passed.

## Build the source (developers only)

The following Windows and Linux instructions are for developers rebuilding the complete ROM from source, not first-time players. Local game source builds use the original sound effects from your own disc.

## Build on Windows

The bundled WLA-DX assembler and linker run on x86-64 Linux. Use a
current version of WSL with an x86-64 Linux distribution. For Ubuntu
24.04, install the build dependencies once in the WSL terminal.

```sh
sudo apt update
sudo apt install make ffmpeg python3 python3-venv python3-numpy python3-pil
```

Drag your PC CD ZIP onto `BuildGame.cmd`. Alternatively, put
`Mad Dog McCree (USA).zip` beside the launcher and double-click it.
The launcher runs the Linux build in your default WSL distribution.
If NumPy or Pillow is missing, it tries to install the Python
dependencies in a local virtual environment.

## Build on Linux

Use x86-64 Linux, GNU Make, Python 3.10 or newer, NumPy, Pillow and
FFmpeg with MM video support. The Ubuntu commands above install the
dependencies. You can also use `requirements.txt` in a Python environment.

From the source directory, run the following command. The default
disc name is `Mad Dog McCree (USA).zip` in that directory.

```sh
make -j4 game
```

To use a different path, pass `SOURCE_DISC="/path/to/your/disc.zip"`.
The converter also accepts a single-track BIN, CUE, ISO or extracted PC
CD directory. Set `WORKERS=2` to reduce memory use. Run `make clean`
before switching discs. Keep `cache/` for fast rebuilds.

To reproduce the downloadable ROM with synthesized effects, run
`make -j4 release` with the same disc. It writes `prebuilt/MadDogMcCree.sfc`
and leaves the media in `distribution/` unchanged.

## Play

Copy the `.sfc`, `.msu` and all 297 `.pcm` files from `distribution/`
into one folder on your SD card. Open `MadDogMcCree.sfc` on an MSU-1
cartridge or in Snes9x. Keep the filenames unchanged. See
[PLAY.txt](PLAY.txt) for all controls and light gun calibration.

For a Justifier, connect the blue gun to port 2 and a pad to port 1.
Open Controls on a CRT, hold pad Select and shoot the center mark.
Aim tracks automatically. Fire offscreen to reload or go back. Gun Start
pauses and resumes. Only the blue gun controls this single-player game.
In Snes9x select Justifier for port 2 and keep the offscreen input held
until the reload registers.

## Test

After building, run the route tests and compare all converted tracks and
frames against your disc and the encoder cache. The last command needs
a separate Snes9x libretro core and uses `distribution/campaign.json`.

```sh
make test
python3 tools/check_assets.py "Mad Dog McCree (USA).zip"
python3 tools/check_game.py /path/to/snes9x_libretro.so
python3 tools/check_game.py /path/to/snes9x_libretro.so --only justifier
```

The optional `tools/check_cp_input.py` and `tools/check_msu_runtime.py`
tests need py65 and tmr4/py65816 on PYTHONPATH and use the linked ROM
in `build/`.

## Port details

- All 272 MM clips are converted from the PC disc. The opening,
  the four town locations, the mine and trails, the hideout, the hotel and
  the last duel are playable. The route through the sheriff's office
  changes according to whether you already have the saloon keys.
- The conversion preserves the 256 by 160 picture at 10 fps. Each clip
  uses a stable set of eight SNES palettes. The encoder evaluates all
  eight palettes per 8 by 8 tile and writes all 640 tile patterns per frame.
  The original 8 kHz mono audio is resampled to 44.1 kHz and duplicated
  to both channels. The HUD and aim markers are sprites.
- Arcade uses the town photographs. Assist uses illustrated cards, wider
  hit areas and an advance aiming cue. Both share the same campaign.
  Practice has six bottle targets. Reloading is unlimited.
- Some DOS callbacks use fixed sequences, including the mine clue,
  encounters and practice order. Some alternate clips go unused in a
  playthrough. Short mandatory gunfights have at least 0.8 seconds to aim.
  This build does not implement the DOS save/load interface.

## Validation

Two automated Snes9x playthroughs reached the ending with all three lives.
Arcade used the office-first route and earned 8,300 points. Assist visited
the saloon first and earned 8,500. Both were repeated with a PAL-region
test ROM. The default build is NTSC. The emulator tests also exercise
gamepad, mouse on both ports, Scope and Justifier calibration, offscreen reload,
practice, civilian hits, empty shots, continues and game over.

The route tests check all 24 town orders. The asset checker verifies
13,254 original frames, two logo audio holds, the menu cards and all
297 audio tracks. Track numbers 9 through 15 are intentionally unused.
Actual cartridge, SD timing and optical performance on a CRT need
hardware testing. The Python builder was exercised on Linux. The
Windows batch launcher has not been run on Windows.

## Important files

- src/main.script handles gameplay, scoring, transitions and retries.
- src/core/input.65816 reads the controllers. src/cp_ui.inc draws the HUD.
- src/object/msu1 contains the streaming and audio code.
- tools/md_index.py and tools/md_decode.py read the disc and MM video.
- tools/md_encode.py and tools/tiledpalettequant.py convert the frames.
- tools/md_scenes.py, tools/md_routes.py and tools/md_compile.py translate
  MADDOG.SCN and supply the SNES callbacks and target records.
- tools/md_cards.py draws the menus. tools/md_sounds.py builds SPC effects.

The inherited VideoPlayer license is in LICENSE-VideoPlayer. The bundled
assembler has its own license under tools/wla-dx-9.5-svn. Those licenses
do not cover the commercial game data.

## Attract mode and Justifier tracking

The existing attract reel now starts even when the gun reports small movements. Press Start, A or B to return to the title. Leave the title menu idle for about 25 seconds. The blue Justifier reticle holds steady for movement up to three pixels per axis. Shots and calibration use fresh beam coordinates.
