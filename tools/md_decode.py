"""Decode an American Laser Games DOS .MM clip from the CD's library."""

from __future__ import annotations

import os
import struct
import subprocess

import numpy as np


def decode_mm(payload: bytes, ffmpeg: os.PathLike | str = 'ffmpeg') -> np.ndarray:
    """Return the original 10 fps frames in N x 160 x 256 x 3 RGB order.

    Supply the MM data without the LIB's four-byte size prefix. FFmpeg's MM
    decoder preserves the changing blocks across frame boundaries. Let it
    expand the VGA palette once, without a YUV conversion or scaling. This
    disc uses only even six-bit DAC values. FFmpeg scales those by four, so
    shifting each RGB channel right three bits recovers the exact 5-bit level.
    """
    if len(payload) < 16:
        raise ValueError('Truncated MM header')
    kind, length, count, fps, _, width, height = struct.unpack_from('<HIHHHHH', payload)
    if (kind or length not in (22, 24) or not count
            or (fps, width, height) != (10, 256, 160)):
        raise ValueError('Expected a 256x160, 10 fps DOS Mad Dog MM clip')
    cmd = [ffmpeg, '-hide_banner', '-v', 'error', '-nostdin',
           '-threads', '1', '-f', 'mm', '-i', 'pipe:0',
           '-map', '0:v:0', '-an', '-threads', '1', '-pix_fmt', 'rgb24',
           '-f', 'rawvideo', 'pipe:1']
    try:
        result = subprocess.run(cmd, input=payload, capture_output=True)
    except FileNotFoundError as exc:
        raise FileNotFoundError('Install FFmpeg with the MM demuxer and mmvideo decoder '
                                'and add it to PATH.') from exc
    # The MM demuxer in some FFmpeg builds logs EIO at the very end of a
    # pipe, including on a successful complete decode. Check the exact
    # number of bytes against the frame count from the clip header.
    expected = count * width * height * 3
    if result.returncode or len(result.stdout) != expected:
        detail = result.stderr.decode(errors='replace').strip()[-600:]
        raise ValueError(f'MM decode returned {len(result.stdout)} of {expected} bytes '
                         f'(FFmpeg exit {result.returncode}). {detail}')
    return np.frombuffer(result.stdout, dtype=np.uint8).reshape(count, height, width, 3)
