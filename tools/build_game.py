"""Build all MSU-1 files from the Mad Dog McCree PC disc, including on Windows."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import struct
import tempfile

# Set the numerical backend thread limits before any other NumPy imports.
import md_encode
from md_compile import compile_game
from md_index import Library

ROOT = Path(__file__).resolve().parents[1]
NAME = md_encode.NAME
RECORDS = 0xe0008


def rom_bytes(template: Path, records: bytes) -> bytes:
    data = bytearray(template.read_bytes())
    if len(data) != 0x100000 or data[RECORDS-8:RECORDS] != b'MDGAME01':
        raise ValueError('Expected the Mad Dog McCree 1 MiB game ROM')
    if sum(data) & 0xffff != struct.unpack_from('<H', data, 0xffde)[0]:
        raise ValueError('Bad input ROM checksum')
    if len(records) > 65528:
        raise ValueError('Scene records do not fit the reserved ROM bank')
    data[RECORDS:RECORDS+len(records)] = records
    struct.pack_into('<HH', data, 0xffdc, 0xffff, 0)
    checksum = sum(data) & 0xffff
    struct.pack_into('<HH', data, 0xffdc, checksum ^ 0xffff, checksum)
    return bytes(data)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('disc', type=Path, help='ZIP, BIN, CUE, ISO or extracted PC disc folder')
    cli.add_argument('--rom', type=Path, default=ROOT / 'build' / (NAME+'.sfc'))
    cli.add_argument('--cache', type=Path, default=ROOT / 'cache')
    cli.add_argument('--output', type=Path, default=ROOT / 'distribution')
    cli.add_argument('--workers', type=int, default=4)
    cli.add_argument('--ffmpeg', default=None)
    cli.add_argument('--test-data', action='store_true', help='Also export campaign.json for check_game.py')
    args = cli.parse_args()
    if args.workers < 1:
        cli.error('--workers must be positive')
    exe = args.ffmpeg or (str(ROOT / 'ffmpeg.exe') if (ROOT / 'ffmpeg.exe').is_file() else shutil.which('ffmpeg'))
    if not exe:
        cli.error('Install FFmpeg on PATH or put ffmpeg.exe next to BuildGame.cmd')
    if not args.disc.exists():
        cli.error(f'PC disc not found at {args.disc}')
    if not args.rom.is_file():
        cli.error('Build the ROM first with make or supply --rom')
    output = args.output.resolve()
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix='.maddog-', dir=output.parent) as tmp:
        stage = Path(tmp)
        compile_game(args.disc, stage)
        rom = rom_bytes(args.rom, (stage / 'md-records.bin').read_bytes())
        library = Library(args.disc)
        print('Packing video, title cards and audio. The first build takes longer.', flush=True)
        md_encode.package(library, args.cache, stage, args.workers, exe)
        tracks = sorted(stage.glob(NAME+'-*.pcm'))
        if len(tracks) != len(library) + 25:
            raise ValueError('Incomplete audio export')
        (stage / (NAME+'.sfc')).write_bytes(rom)
        output.mkdir(exist_ok=True)
        files = tracks + [stage / (NAME+'.msu'), stage / (NAME+'.sfc')]
        if args.test_data:
            files.append(stage / 'campaign.json')
        for path in files:
            path.replace(output / path.name)
    print(f'Ready. Keep the ROM, video and {len(tracks)} PCM tracks together in {output}')


if __name__ == '__main__':
    main()
