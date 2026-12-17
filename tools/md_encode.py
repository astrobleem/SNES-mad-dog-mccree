"""Adapt the DOS version's indexed video to SNES Mode 1, at the native 10 Hz."""
from __future__ import annotations

import os
for backend in ('OPENBLAS', 'OMP', 'MKL'):
    os.environ[backend + '_NUM_THREADS'] = '1'

import hashlib
from pathlib import Path
import struct
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import repeat
import numpy as np

from md_decode import decode_mm
from md_index import Library, PCM_HEADER
from msu_package import MsuFrame, MSU_TITLE, _write_msu
from tiledpalettequant import fit_tile_palettes, color_distances, palette_colors

TILE_COUNT = 32 * 20
FRAME_BYTES = 1280 + 20480 + 256
BASE = 32
NAME = 'MadDogMcCree'


def fit(pixels):
    """Learn a single set of palettes over the shot, avoiding frame-to-frame shimmer."""
    # Sample whole tiles evenly across space and time. Every clip has its own
    # MM palette and each DAC component maps directly to a five-bit value.
    t = pixels.reshape(-1, 20, 8, 32, 8, 3).transpose(0,1,3,2,4,5)
    n = len(t) * TILE_COUNT
    samples = np.random.default_rng(0).choice(n, min(n, 4096), replace=False)
    group = t[samples // 640, (samples // 32) % 20, samples % 32]
    return np.array(fit_tile_palettes(group.reshape(-1,64,3).astype(np.float32)), dtype='<u2')


def encode_rgb(rgb, *, card=False):
    """Yield tilemap, pattern and palette bytes. No patterns are discarded."""
    if card:
        pixels = np.rint(np.asarray(rgb, dtype=np.float32) * (31/255)).astype(np.uint8)
    else:
        pixels = rgb >> 3
    pixels = pixels.reshape(-1,160,256,3)
    pals = fit(pixels)
    # The video has only 128 distinct input colours per shot. Cache the
    # nearest opaque index and matching error for every RGB555 colour used.
    words = pixels[...,0].astype('uint16')
    words |= pixels[...,1].astype('uint16') << 5
    words |= pixels[...,2].astype('uint16') << 10
    used = np.flatnonzero(np.bincount(words.ravel()))
    values = ((used[:,None] >> [0,5,10]) & 31).astype(np.float32)
    centers = palette_colors(pals)
    cost = color_distances(values, centers.reshape(-1,3)).reshape(-1,8,15)
    loss = np.zeros((32768,8), dtype=np.float32)
    index = np.zeros((32768,8), dtype=np.uint8)
    loss[used] = cost.min(axis=2)
    index[used] = cost.argmin(axis=2) + 1
    pal = pals.tobytes()
    tile_id = np.arange(TILE_COUNT, dtype='<u2')
    shift = np.arange(4, dtype=np.uint8)[None,:,None]
    for frame in words:
        tiles = frame.reshape(20,8,32,8).transpose(0,2,1,3).reshape(640,64)
        # Compare *all* palettes per tile. The same input tile always gets
        # the same colors, even if a neighboring tile changes.
        best = np.argmin(loss[tiles].sum(axis=1), axis=1)
        cols = index[tiles,best[:,None]].reshape(640,8,8)
        planes = np.packbits((cols[:,:,None,:] >> shift) & 1, axis=-1)
        patterns = planes.reshape(640,8,2,2).transpose(0,2,1,3).tobytes()
        tilemap = (tile_id | (best.astype('<u2') << 10)).astype('<u2').tobytes()
        yield tilemap, patterns, pal


def _work(mm, filename, ffmpeg):
    rgb = decode_mm(mm, ffmpeg)
    path = Path(filename)
    temp = path.with_suffix('.part')
    with temp.open('wb') as f:
        for parts in encode_rgb(rgb):
            f.writelines(parts)
    temp.replace(path)
    return len(rgb)


def _prepared(path, count, tail=0):
    with path.open('rb') as stream:
        for i in range(count):
            data = stream.read(FRAME_BYTES)
            if len(data) != FRAME_BYTES:
                raise ValueError(f'Truncated frame {i} of {path}')
            frame = MsuFrame(data[1280:-256],data[:1280],data[-256:])
            yield frame
        yield from repeat(frame,tail)


def cache_shots(library, cache, workers=4, ffmpeg='ffmpeg'):
    cache.mkdir(parents=True, exist_ok=True)
    version = hashlib.sha256()
    for name in ('md_encode.py','md_decode.py','tiledpalettequant.py'):
        version.update(Path(__file__).with_name(name).read_bytes().replace(b'\r\n',b'\n'))
    table, todo = {}, []
    for key in library:
        clip = library[key]
        label = hashlib.sha256(version.digest()+clip.payload()).hexdigest()
        file = cache / (label + '.bin')
        table[key] = file
        if not file.exists() or file.stat().st_size != clip.count * FRAME_BYTES:
            todo.append(key)
    if todo:
        print(f'Encoding {len(todo)} clips, {workers} workers', flush=True)
        with ProcessPoolExecutor(max_workers=workers) as pool:
            jobs = {pool.submit(_work, library[n].payload(), table[n], ffmpeg): n
                    for n in sorted(todo, key=lambda x:-library[x].count)}
            for i, job in enumerate(as_completed(jobs),1):
                if job.result()!=library[jobs[job]].count:
                    raise ValueError(jobs[job])
                if i % 10 == 0 or i==len(todo):
                    print(f'{i}/{len(todo)} clips encoded', flush=True)
    return table


def package(library, cache, output, workers=4, ffmpeg='ffmpeg'):
    from md_cards import screen
    table = cache_shots(library, cache, workers, ffmpeg)
    output.mkdir(exist_ok=True, parents=True)
    chapters = []
    for cid in [*range(9), *range(16,32)]:
        im = screen(7, cleared=cid-16) if cid>=16 else screen(cid)
        tilemap, patterns, pal = next(encode_rgb(im,card=True))
        n = 11 if cid==8 else 1
        chapters.append((cid,n,repeat(MsuFrame(patterns,tilemap,pal),n),b''))
        (output/f'{NAME}-{cid}.pcm').write_bytes(PCM_HEADER + bytes(n*4410*4))
    for cid, key in enumerate(library,BASE):
        clip = library[key]
        chapters.append((cid,clip.play_count,_prepared(table[key],clip.count,clip.play_count-clip.count),b''))
        (output/f'{NAME}-{cid}.pcm').write_bytes(clip.pcm(clip.play_count))
    _write_msu(output/(NAME+'.msu'),chapters,MSU_TITLE,10,4)


if __name__ == '__main__':
    cache_shots(Library(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]))
