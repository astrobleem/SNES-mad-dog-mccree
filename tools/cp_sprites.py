#!/usr/bin/env python3
"""Build the original OBJ graphics, palettes and OAM template for the MSU-1 overlays."""

from pathlib import Path
import struct
import sys


# Palette entry zero is transparent. The reticle swaps only palette bits.
COLORS = (
    0x000000, 0x170D11, 0x361919, 0x6B3427,
    0x994A35, 0x66EADA, 0x228E90, 0xFFF6D6,
    0xFFC887, 0xFFDB5F, 0xF69339, 0xFF6263,
    0xAB3451, 0x60FBA5, 0x11A474, 0x020710,
)

# Five columns, most significant bit at the left.
GLYPHS = {
    '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14),
    '2': (14, 17, 1, 2, 4, 8, 31), '3': (30, 1, 1, 14, 1, 1, 30),
    '4': (2, 6, 10, 18, 31, 2, 2), '5': (31, 16, 16, 30, 1, 1, 30),
    '6': (14, 16, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8),
    '8': (14, 17, 17, 14, 17, 17, 14), '9': (14, 17, 17, 15, 1, 1, 14),
    'A': (14, 17, 17, 31, 17, 17, 17), 'C': (15, 16, 16, 16, 16, 16, 15),
    'D': (30, 17, 17, 17, 17, 17, 30), 'E': (31, 16, 16, 30, 16, 16, 31),
    'F': (30, 16, 16, 28, 16, 16, 16), 'J': (7, 2, 2, 2, 2, 18, 12),
    'H': (17, 17, 17, 31, 17, 17, 17), 'I': (14, 4, 4, 4, 4, 4, 14),
    'L': (16, 16, 16, 16, 16, 16, 31), 'M': (17, 27, 21, 21, 17, 17, 17),
    'N': (17, 25, 25, 21, 19, 19, 17), 'V': (17, 17, 17, 17, 17, 10, 4),
    'O': (14, 17, 17, 17, 17, 17, 14), 'P': (30, 17, 17, 30, 16, 16, 16),
    'R': (30, 17, 17, 30, 20, 18, 17), 'S': (15, 16, 16, 14, 1, 1, 30),
    'T': (31, 4, 4, 4, 4, 4, 4), 'U': (17, 17, 17, 17, 17, 17, 14),
    'Y': (17, 17, 10, 4, 4, 4, 4),
}


def lettering(word, width, color, background=0, positions=None):
    pixels = [[background] * width for _ in range(8)]
    if positions is None:
        left = (width - (6 * len(word) - 1)) // 2
        positions = range(left, left + 6 * len(word), 6)
    for left, letter in zip(positions, word):
        for y, row in enumerate(GLYPHS[letter]):
            for x in range(5):
                if row & (16 >> x):
                    pixels[y][left + x] = color
    return pixels


def reticle(calibrating=False):
    pixels = [[0] * 16 for _ in range(16)]
    # A hollow ring, a single pixel at the exact hit-test coordinate, and
    # black key lines keep the pointer legible over dark or very bright video.
    for y in range(-7, 8):
        for x in range(-7, 8):
            radius = x*x + y*y
            end = min(abs(x), abs(y))
            axis = max(abs(x), abs(y))
            ink = 0
            if calibrating:
                if radius <= 43:
                    ink = 7 if radius > 14 else 15
            else:
                if 16 <= radius <= 39 or (end <= 1 and axis >= 3):
                    ink = 15
                if 22 <= radius <= 30:
                    ink = 5
                if end == 0 and axis >= 3:
                    ink = 7
                if axis == 1:
                    ink = 15
            pixels[7 + y][7 + x] = ink
    pixels[7][7] = 9
    return pixels


def checkmark():
    pixels = [[0] * 16 for _ in range(16)]
    for y in range(16):
        for x in range(16):
            r = (2*x-15)**2 + (2*y-15)**2
            pixels[y][x] = 1 if r < 140 else 13 if r < 202 else 15 if r < 254 else 0
    for x in range(3, 13):
        y = 10 - abs(6 - x)
        pixels[y][x] = pixels[y+1][x] = 13
    return pixels


def bitplanes(tile):
    return bytes(sum(((color >> bit) & 1) << (7-x) for x, color in enumerate(row))
                 for pair in (0, 2) for row in tile for bit in (pair, pair+1))


def palette_data():
    out = bytearray()
    for bright, shade in ((5, 6), (13, 14), (9, 10), (11, 12)):
        palette = list(COLORS)
        palette[5], palette[6] = COLORS[bright], COLORS[shade]
        for rgb in palette:
            color = sum(((rgb >> (16 - 8*c)) & 255) * 31 // 255 << (5*c) for c in range(3))
            out.extend(struct.pack('<H', color))
    return bytes(out)


def build(folder):
    directory = Path(folder)
    directory.mkdir(parents=True, exist_ok=True)
    ids = {}
    tiles = [bytes(32) for _ in range(32)]

    # The PPU addresses the bottom row of a 16x16 object at tile number +16.
    for index, image in enumerate((reticle(), checkmark(), reticle(True))):
        for y in (0, 8):
            for x in (0, 8):
                tile = [row[x:x+8] for row in image[y:y+8]]
                tiles[2*index + x//8 + 2*y] = bitplanes(tile)

    # The PPU mirrors this corner into the other three. Use palette index
    # five for the same cyan-to-gold transition as the cursor.
    corner = ('11111110', '15555551', '15111110', '15100000',
              '15100000', '15100000', '15100000', '01000000')
    tiles[6] = bitplanes([[int(c) for c in row] for row in corner])

    def add(name, image):
        ids[name] = len(tiles)
        for left in range(0, len(image[0]), 8):
            tiles.append(bitplanes([row[left:left+8] for row in image]))

    for i in range(10):
        add('DIGIT' + str(i), lettering(str(i), 8, 7))
    for name, color in (
        ('PAD', 7), ('MOUSE', 7), ('SCOPE', 7), ('HIT', 13), ('RELOAD', 5),
        ('EMPTY', 11), ('MISS', 11), ('CLEAR', 13), ('AIM', 9),
    ):
        add(name, lettering(name, 48, color))
    # Tighten the two narrow I's and the F to fit all nine letters in six tiles.
    add('JUSTIFIER', lettering('JUSTIFIER', 48, 7, positions=(0, 6, 12, 18, 23, 28, 32, 37, 43)))
    paused = lettering('PAUSED', 64, 9, 1)
    for row in paused:
        row[1] = row[2] = row[-2] = row[-3] = 9
    add('PAUSED', paused)
    for name, pattern, colors in (
        ('HEART', ('01101100', '12112110', '11111110', '11111110',
                   '01111100', '00111000', '00010000', '00000000'), (11, 7)),
        ('CHARGE', ('00111110', '02111100', '02111100', '02111100',
                    '01111100', '01111100', '01111000', '00000000'), (9, 7)),
    ):
        for suffix, inks in (('_OFF', (3, 4)), ('_ON', colors)):
            add(name + suffix, [[(0, *inks)[int(ch)] for ch in row] for row in pattern])
    for label in ('STATUS', 'SCORE', 'LIVES', 'CREDITS', 'AMMO'):
        art = lettering(label, 48, 8 if label != 'AMMO' else 9, 2)
        for i, row in enumerate(art):
            row[0] = row[1] = row[-1] = row[-2] = 0
            row[2] = row[-3] = 3 if i not in (0, 7) else 0
        add('BAR_' + label, art)

    # The first two 16x16 OBJs alias the same pointer with opposite high X
    # bits. We can therefore reach x=0 without changing high OAM every frame.
    oam = bytearray()
    high = bytearray(32)

    def group(name, x, y, tile, count, step=8, sequential=False, large=False, negative=False):
        ids[name] = len(oam)
        for i in range(count):
            idx = len(oam) // 4
            high[idx // 4] |= (large * 2 + negative) << (2 * (idx % 4))
            oam.extend((x + i*step, y, tile + i*sequential, 0x30))

    group('CURSOR', 0, 239, 0, 1, large=True)
    group('EDGE', 0, 239, 0, 1, large=True, negative=True)
    group('BADGES', 40, 239, 2, 3, 80, large=True)
    group('PAUSE', 96, 239, ids['PAUSED'], 8, sequential=True)
    # Keep the numbers away from CRT overscan while clearing the first row
    # of video at y=26 on NTSC. The header fits in 30 of 32 OBJs per line.
    label_y, value_y = 7, 16
    group('STATUS', 8, value_y, ids['PAD'], 6, sequential=True)
    group('GUIDE', 0, 239, 6, 4)
    group('SCORE', 60, value_y, ids['DIGIT0'], 5)
    group('LIVES', 114, value_y, ids['HEART_OFF'], 3, 11)
    group('CREDITS', 172, value_y, ids['DIGIT0'], 1)
    group('AMMO', 200, value_y, ids['CHARGE_OFF'], 6)
    group('TITLES', 56, label_y, ids['BAR_SCORE'], 24, sequential=True)
    ids['SIZE'] = len(oam)
    # STATUS never moves, so it only needs the initial OAM upload.
    group('LABEL', 8, label_y, ids['BAR_STATUS'], 6, sequential=True)
    assert len(tiles) <= 256 and ids['SIZE'] <= 256 and len(oam) <= 512
    oam.extend(bytes((0, 239, 0, 0)) * ((512 - len(oam)) // 4))
    (directory / 'tiles.bin').write_bytes(b''.join(tiles))
    (directory / 'palette.bin').write_bytes(palette_data())
    (directory / 'oam.bin').write_bytes(oam + high)
    (directory / 'layout.inc').write_text(''.join(
        f'.def CPUI.{name} {value}\n' for name, value in ids.items()), encoding='ascii')


if __name__ == '__main__':
    build(sys.argv[1])
