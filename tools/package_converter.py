#!/usr/bin/env python3
"""Package the end-user media converter; never include the ROM or source media."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = ['START-HERE.txt', 'ConvertMovies.cmd', 'requirements.txt', 'LICENSE-VideoPlayer', 'PLAY.txt', 'tools/build_game.py', 'tools/check_assets.py', 'tools/md_cards.py', 'tools/md_compile.py', 'tools/md_decode.py', 'tools/md_encode.py', 'tools/md_index.py', 'tools/md_routes.py', 'tools/md_scenes.py', 'tools/msu_package.py', 'tools/tiledpalettequant.py']

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'MadDogMcCree-Converter.zip')
    args = parser.parse_args()
    # Explicit allowlist: locally acquired movies, ROMs and caches are excluded.
    with ZipFile(args.output, 'w', compression=ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(ROOT / name, name)
        archive.writestr('prebuilt/PUT-ROM-HERE.txt',
                         'Place the separately downloaded MadDogMcCree.sfc in this folder.\n')
    print(args.output)

if __name__ == '__main__':
    main()
