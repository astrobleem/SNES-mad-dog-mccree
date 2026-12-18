"""Build the four SPC700 effects, either from a local PC disc or by synthesis."""

from __future__ import annotations

import argparse
from pathlib import Path
import struct

import numpy as np

if __package__:
    from .md_index import read_file
else:
    from md_index import read_file


def _predict(mode, a, b):
    # a and b are the two most recently decoded samples in DSP 15-bit units.
    if mode == 0:
        return 0
    if mode == 1:
        return a + (-a >> 4)
    if mode == 2:
        return 2 * a - b + (b >> 4) + (-3 * a >> 5)
    return 2 * a - b + (3 * b >> 4) + (-13 * a >> 6)


def _block(samples, prev, older):
    """Try all useful BRR filters and ranges against the reconstructed history."""
    best_error = float('inf')
    best = None
    for mode in range(4):
        for shift in range(1, 13):
            a, b = prev, older
            step = 1 << (shift - 1)
            error = 0
            nibbles = 0
            for target in samples:
                prediction = _predict(mode, a, b)
                code = (target - prediction + step // 2) // step
                code = min(7, max(-8, code))
                current = prediction + code * step
                # Reject overflows instead of letting the DSP wrap to opposite polarity.
                if current < -16384 or current > 16383:
                    break
                error += (target - current) ** 2
                if error >= best_error:
                    break
                b, a = a, current
                nibbles = (nibbles << 4) | (code & 15)
            else:
                best_error = error
                header = (shift << 4) | (mode << 2)
                best = bytes([header]) + nibbles.to_bytes(8, 'big'), a, b
    return best


def _encode(samples):
    # Two silent filter-zero blocks start and end each non-looping instrument.
    signal = samples - np.median(samples)
    peak = np.max(np.abs(signal))
    if not peak:
        raise ValueError('Empty disc effect')
    signal *= 12288 / peak
    signal[-40:] *= np.linspace(1.0, 0.0, 40)
    signal = np.pad(np.rint(signal).astype(int), (0, -len(signal) % 16))
    result = bytearray(9)
    a = b = 0
    for block in signal.reshape(-1, 16):
        encoded, a, b = _block(block.tolist(), a, b)
        result.extend(encoded)
    result.extend(b'\x01' + bytes(8))
    return result


def _effects(source):
    def sample(name):
        raw = read_file(source, name + '.8B')
        if not 400 <= len(raw) <= 8192:
            raise ValueError(f'Unexpected {name}.8B length')
        return np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128

    # The PC's LOADED recording belongs to its saved-game UI. Compose the
    # reload from two differently pitched onsets of the mechanical click.
    click = sample('EMPTY')[112:544]
    slower = np.interp(np.arange(0, len(click), 0.77), np.arange(len(click)), click)
    reload = np.concatenate((slower * 0.8, np.zeros(256), click))
    return ((sample('BLOW'), 88), (reload, 108), (click, 110), (sample('SKULL'), 84))


def _synth_effects():
    """Original 8 kHz feedback sounds for the downloadable ROM."""
    def seconds(n):
        return np.arange(n, dtype=np.float64) / 8000

    # A short noise burst with a falling low note, then two mechanical
    # clicks for a reload, one dry click for an empty cylinder, and a miss.
    rng = np.random.RandomState(1851)
    t = seconds(2560)
    shot = rng.uniform(-1, 1, len(t)) * np.exp(-28 * t)
    shot += 0.68 * np.sin(2 * np.pi * (162 * t - 185 * t**2)) * np.exp(-17 * t)
    t = seconds(448)
    click = (rng.uniform(-1, 1, len(t)) + np.sin(2 * np.pi * 1472 * t)) * np.exp(-105 * t)
    reload = np.concatenate((click[::2] * 0.8, np.zeros(416), click))
    t = seconds(2352)
    miss = np.sin(2 * np.pi * (550 * t - 660 * t**2)) * np.exp(-9 * t)
    return ((shot, 92), (reload, 100), (click, 104), (miss, 54))


def write_fx(source, output_path):
    """Write the sample count, 16-byte SPC directory records and BRR payload."""
    effects = _synth_effects() if source is None else _effects(source)
    record = struct.Struct('<HHBBHHB5x')
    header = bytearray([len(effects)])
    data = bytearray()
    for samples, volume in effects:
        offset = 1 + len(effects) * record.size + len(data)
        # $1000 is unity at 32 kHz. The unsigned DOS .8B sources are 8 kHz.
        header.extend(record.pack(offset, offset, volume, volume, 0x400, 0, 0x7f))
        data.extend(_encode(samples))
    pack = header + data
    # The CPU sends two three-byte words per iteration.
    pack.extend(bytes(-len(pack) % 6))
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(pack)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, nargs='?', help='PC disc (omit to synthesize original sounds)')
    parser.add_argument('output_path', type=Path)
    args = parser.parse_args()
    write_fx(args.source, args.output_path)
