"""Read the PC Mad Dog McCree MM archive and convert its original soundtracks.

The 30 Hz SCN timebase addresses the original laserdisc frame numbers. One
picture on this CD represents three of those ticks. Trust the MM frame count
for clip length, including the short alternatives and the two logo movies.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from math import gcd
from pathlib import Path
import struct
import re
import zipfile

import numpy as np

INDEX_ENTRY = struct.Struct('<I13s')
CHUNK = struct.Struct('<HI')
HEADER = struct.Struct('<5H')
VIDEO_TYPES = (5, 8, 12, 13, 14, 15)
PCM_RATE = 44100
PCM_HEADER = b'MSU1\0\0\0\0'
# Packet type 0x15 uses unsigned mono at 8 kHz. Two studio logo clips
# include extra audio packets after the final picture.
AUDIO_RATE = 8000


def _extent(data, offset):
    sector = struct.unpack_from('<I', data, offset + 2)[0]
    length = struct.unpack_from('<I', data, offset + 10)[0]
    start = sector * 2048
    if start + length > len(data):
        raise ValueError('Disc image ends before the file does')
    return start, start + length


@lru_cache(maxsize=1)
def _disc(path, modified_ns, file_size):
    """Cache the one expanded image while reading the script, movies and SFX."""
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as z:
            images = [i for i in z.infolist()
                      if Path(i.filename).suffix.lower() in ('.bin', '.iso')]
            if len(images) != 1:
                raise ValueError('Expected a ZIP with one PC Mad Dog BIN or ISO')
            if images[0].file_size > 256 * 1024 * 1024:
                raise ValueError('Disc is larger than the expected PC CD image')
            data = z.read(images[0])
    else:
        data = path.read_bytes()
    signature = b'\x01CD001\x01'
    pvd = 16 * 2048
    if data[pvd:pvd+7] != signature:
        # Single MODE1/2352 data track. Skip per-sector headers, EDC and ECC.
        if len(data) % 2352 or data[16*2352+16:16*2352+23] != signature:
            raise ValueError('Expected a single-track Mode 1 BIN or ISO 9660 disc image')
        data = np.frombuffer(data, dtype=np.uint8).reshape(-1, 2352)[:, 16:2064].tobytes()
    if len(data) < 17 * 2048 or struct.unpack_from('<H', data, pvd + 128)[0] != 2048:
        raise ValueError('Unsupported ISO volume descriptor')
    pos, end = _extent(data, pvd + 156)
    entries = {}
    while pos < end:
        length = data[pos]
        if length == 0:
            pos = (pos // 2048 + 1) * 2048
            continue
        if pos + length > end or length < 34 or 33 + data[pos + 32] > length:
            raise ValueError('Damaged ISO directory entry')
        if not data[pos + 25] & 2:
            raw = data[pos + 33:pos + 33 + data[pos + 32]]
            name = raw.split(b';', 1)[0].decode('ascii').upper()
            entries[name] = _extent(data, pos)
        pos += length
    return data, entries


def read_file(path_or_dir, filename):
    """Read a root-level asset from a BIN/CUE, ISO, zipped image or files folder.

    When passed a path to a loose game file, look for siblings alongside it.
    The ZIP is never extracted to disk and CD executables are never launched.
    """
    if not filename or any(ch in filename for ch in '/\\:') or filename in ('.', '..'):
        raise ValueError('Expected a root-level disc filename')
    path = Path(path_or_dir).resolve()
    key = filename.upper()
    if not path.exists():
        raise FileNotFoundError(path)
    if path.suffix.lower() == '.cue' and path.is_file():
        cue = path.read_text(encoding='utf-8-sig', errors='replace')
        matches = re.findall(r'^\s*FILE\s+"([^"]+)"\s+BINARY', cue, re.M | re.I)
        if len(matches) != 1 or any(ch in matches[0] for ch in '/\\:'):
            raise ValueError('Expected one local BIN file referenced by the CUE')
        path = path.with_name(matches[0])
    if path.is_dir() or path.suffix.lower() not in ('.bin', '.iso', '.zip'):
        folder = path if path.is_dir() else path.parent
        for f in folder.iterdir():
            if f.name.upper() == key and f.is_file():
                return f.read_bytes()
    else:
        info = path.stat()
        data, entries = _disc(path, info.st_mtime_ns, info.st_size)
        if key in entries:
            start, end = entries[key]
            return data[start:end]
    raise FileNotFoundError(f'Cannot find {filename} in {path}')


@lru_cache(maxsize=3)
def _filter(rate):
    # Precompute the finite set of rational sampling phases. A windowed
    # sinc interpolates the 8-bit master without adding high-frequency images.
    divisor = gcd(rate, PCM_RATE)
    num, den = rate // divisor, PCM_RATE // divisor
    phase = np.arange(den)[:, None] / den
    delta = np.arange(-15, 17)[None, :] - phase
    taps = np.sinc(delta) * np.sinc(delta / 16)
    taps /= taps.sum(axis=1, keepdims=True)
    return num, den, taps.astype(np.float32)


def make_pcm(raw, rate, samples):
    """Resample unsigned mono bytes to exactly samples stereo MSU-1 frames."""
    if samples < 0 or rate <= 0:
        raise ValueError('Invalid PCM duration or sample rate')
    if not raw:
        return PCM_HEADER + bytes(4 * samples)
    num, den, taps = _filter(rate)
    x = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(x, (15, 16)), 32)
    count = min(samples, (len(x) * den + num - 1) // num)
    y = np.zeros(samples, dtype=np.float32)
    for first in range(0, count, 16384):
        stop = min(first + 16384, count)
        idx, phase = np.divmod(np.arange(first, stop, dtype=np.int64) * num, den)
        y[first:stop] = np.einsum('ij,ij->i', windows[idx], taps[phase])
    # Soften nonzero sample boundaries at scene cuts (3 ms). Leave any
    # remaining fraction of the final video frame silent, preserving speed.
    fade = min(count // 2, PCM_RATE * 3 // 1000)
    if fade:
        ramp = np.linspace(0, 1, fade, dtype=np.float32)
        y[:fade] *= ramp
        y[count-fade:count] *= ramp[::-1]
    mono = np.clip(np.rint(y * 240), -32768, 32767).astype('<i2')
    return PCM_HEADER + mono.repeat(2).tobytes()


@dataclass(frozen=True)
class Clip:
    name: str
    count: int
    fps: int
    width: int
    height: int
    _mm: memoryview = field(repr=False)
    _audio: tuple = field(repr=False)

    @property
    def sample_rate(self):
        return AUDIO_RATE

    @property
    def play_count(self):
        """Frames including any final still needed for the soundtrack tail."""
        n = sum(end - start for start, end in self._audio)
        return max(self.count, (n * self.fps + self.sample_rate - 1) // self.sample_rate)

    def payload(self):
        """Return the complete MM file without the enclosing LIB size word."""
        return self._mm.tobytes()

    def audio(self):
        """Return the original unsigned 8-bit mono samples in packet order."""
        return b''.join(self._mm[start:end] for start, end in self._audio)

    def pcm(self, frames=None):
        """Return signed stereo MSU-1 PCM. Use play_count to keep logo tails."""
        frames = self.count if frames is None else frames
        return make_pcm(self.audio(), self.sample_rate, frames * PCM_RATE // self.fps)


def _clip(name, mm):
    if len(mm) < 28:
        raise ValueError(f'{name}: truncated MM header')
    kind, size = CHUNK.unpack_from(mm)
    count, fps, _, width, height = HEADER.unpack_from(mm, CHUNK.size)
    if (kind or size not in (22, 24) or not count or
            (fps, width, height) != (10, 256, 160)):
        raise ValueError(f'{name}: unexpected PC MM format')
    packets = []
    frames = 0
    pos = CHUNK.size + size
    while pos < len(mm):
        if pos + CHUNK.size > len(mm):
            raise ValueError(f'{name}: truncated MM packet header')
        kind, size = CHUNK.unpack_from(mm, pos)
        pos += CHUNK.size
        if pos + size > len(mm):
            raise ValueError(f'{name}: truncated MM packet data')
        if kind == 21:
            packets.append((pos, pos+size))
        elif kind in VIDEO_TYPES:
            frames += 1
        elif kind != 49:  # palette
            raise ValueError(f'{name}: unknown MM packet type {kind}')
        pos += size
    if frames != count:
        raise ValueError(f'{name}: expected {count} pictures but found {frames}')
    return Clip(name, count, fps, width, height, mm, tuple(packets))


class Library(Mapping):
    """Mapping from case-insensitive scene name to indexed video and sound."""

    def __init__(self, source):
        if isinstance(source, (str, Path)):
            source = read_file(source, "MADDOG.LIB")
        data = memoryview(source)
        if len(data) < 8:
            raise ValueError('Truncated Mad Dog McCree library')
        magic, index = struct.unpack_from('<HI', data)
        if magic != 0x03fc or not 6 <= index <= len(data) - 2:
            raise ValueError('Expected the PC MADDOG.LIB file')
        size, = struct.unpack_from('<H', data, index)
        index += 2
        if (size % INDEX_ENTRY.size or size < 2 * INDEX_ENTRY.size or
                index + size != len(data)):
            raise ValueError('Invalid MM library directory size')
        self._clips = {}
        expected = 6
        # The final record has an empty name and an unused offset.
        for offset, raw_name in INDEX_ENTRY.iter_unpack(data[index:-INDEX_ENTRY.size]):
            filename = raw_name.split(b'\0', 1)[0].decode('ascii').lower()
            if not filename.endswith('.mm') or filename[:-3] in self._clips:
                raise ValueError(f'Invalid MM member name {filename!r}')
            name = filename[:-3]
            if offset != expected or offset + 4 > index - 2:
                raise ValueError(f'{name}: invalid library offset')
            length, = struct.unpack_from('<I', data, offset)
            expected = offset + 4 + length
            if expected > index - 2:
                raise ValueError(f'{name}: member extends beyond library')
            self._clips[name] = _clip(name, data[offset+4:expected])
        if expected != index - 2:
            raise ValueError('MM library directory does not cover the movie data')

    def __len__(self):
        return len(self._clips)

    def __iter__(self):
        return iter(self._clips)

    def __getitem__(self, key):
        return self._clips[key.lower().removesuffix('.mm')]
