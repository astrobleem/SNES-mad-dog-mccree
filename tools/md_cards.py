"""Hand-drawn Mad Dog McCree menus. One opaque 15-color SNES palette."""

import math

from PIL import Image, ImageDraw, ImageFilter


def _rgb(r, g, b):
    return tuple(round(v * 255 / 31) for v in (r, g, b))


INK, BARK, WINE, RUST, OCHRE, FIRE, APRICOT, GOLD, CREAM, PAPER = (
    _rgb(2, 2, 3), _rgb(6, 3, 4), _rgb(11, 5, 6), _rgb(16, 7, 5),
    _rgb(22, 11, 6), _rgb(29, 15, 6), _rgb(31, 21, 10),
    _rgb(31, 25, 12), _rgb(31, 29, 22), _rgb(31, 31, 28))
SLATE, TEAL, SAGE, BRICK, RED = (_rgb(4, 6, 8), _rgb(6, 12, 13), _rgb(17, 23, 18),
                                _rgb(20, 4, 3), _rgb(29, 8, 5))

# Five-column lettering shared with the Crime Patrol control cards.
_FONT = {
    'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30),
    'C': (15, 16, 16, 16, 16, 16, 15), 'D': (30, 17, 17, 17, 17, 17, 30),
    'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16),
    'G': (15, 16, 16, 23, 17, 17, 15), 'H': (17, 17, 17, 31, 17, 17, 17),
    'I': (31, 4, 4, 4, 4, 4, 31), 'J': (7, 2, 2, 2, 2, 18, 12),
    'K': (17, 18, 20, 24, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31),
    'M': (17, 27, 21, 21, 17, 17, 17), 'N': (17, 25, 25, 21, 19, 19, 17),
    'O': (14, 17, 17, 17, 17, 17, 14), 'P': (30, 17, 17, 30, 16, 16, 16),
    'Q': (14, 17, 17, 17, 21, 18, 13), 'R': (30, 17, 17, 30, 20, 18, 17),
    'S': (15, 16, 16, 14, 1, 1, 30), 'T': (31, 4, 4, 4, 4, 4, 4),
    'U': (17, 17, 17, 17, 17, 17, 14), 'V': (17, 17, 17, 17, 17, 10, 4),
    'W': (17, 17, 17, 21, 21, 27, 17), 'X': (17, 17, 10, 4, 10, 17, 17),
    'Y': (17, 17, 10, 4, 4, 4, 4), 'Z': (31, 1, 2, 4, 8, 16, 31),
    '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14),
    '2': (30, 1, 1, 14, 16, 16, 31), '3': (30, 1, 1, 14, 1, 1, 30),
    '4': (2, 6, 10, 18, 31, 2, 2), '5': (31, 16, 16, 30, 1, 1, 30),
    '6': (14, 16, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8),
    '8': (14, 17, 17, 14, 17, 17, 14), '9': (14, 17, 17, 15, 1, 1, 14),
    '-': (0, 0, 0, 31, 0, 0, 0), '/': (1, 1, 2, 4, 8, 16, 16),
    '?': (14, 17, 1, 2, 4, 0, 4), '+': (0, 4, 4, 31, 4, 4, 0),
    ' ': (0,) * 7,
}


def _text(d, x, y, text, color, scale=1, center=True):
    if center:
        x -= (len(text) * 6 - 1) * scale // 2
    for char in text:
        for j, row in enumerate(_FONT[char]):
            for i in range(5):
                if row & (16 >> i):
                    a, b = x + i * scale, y + j * scale
                    d.rectangle((a, b, a + scale - 1, b + scale - 1), color)
        x += 6 * scale


def _star(d, x, y, r, color, rim=None):
    points = []
    for i in range(10):
        a = i * math.pi / 5
        size = r * (0.45 if i % 2 else 1)
        points.append((x + round(math.sin(a)*size), y - round(math.cos(a)*size)))
    d.polygon(points, color, rim)


def _sunset(d):
    # Hand-stepped sky, backlit dry washes, and lava-capped mesas.
    for y, color in ((0, SLATE), (9, WINE), (22, RUST), (36, OCHRE),
                     (48, FIRE), (61, APRICOT), (72, GOLD)):
        d.rectangle((0, y, 255, 159), color)
    for x, y, length, shadow, shine in (
            (-12, 8, 68, SLATE, RUST), (80, 10, 72, SLATE, WINE),
            (99, 22, 68, WINE, OCHRE), (132, 35, 38, RUST, FIRE),
            (228, 17, 35, WINE, RUST), (-8, 33, 55, WINE, OCHRE),
            (17, 49, 63, OCHRE, APRICOT), (236, 46, 36, RUST, FIRE)):
        d.polygon([(x, y), (x+6, y-1), (x+12, y-4), (x+23, y-4),
                   (x+27, y-2), (x+length-8, y-2), (x+length, y)], shadow)
        d.line((x+2, y+1, x+length-2, y+1), shine)
        d.line((x+length-8, y+3, x+length+6, y+3), shine)
    for r, color in ((38, APRICOT), (35, GOLD), (32, CREAM), (30, PAPER)):
        d.ellipse((193-r, 69-r, 193+r, 69+r), color)
    for n, x in enumerate(range(-30, 265, 48)):
        y = (67, 71, 64, 66, 77, 72, 59)[n]
        d.polygon([(x, 87), (x+10, y+10), (x+14, y+8), (x+16, y+8),
                   (x+16, y+4), (x+19, y+3), (x+19, y), (x+31, y),
                   (x+32, y+6), (x+38, y+6), (x+38, y+11),
                   (x+43, y+14), (x+55, 87)], OCHRE)
        d.polygon([(x+19, y+1), (x+23, y+1), (x+22, y+10),
                   (x+16, y+12), (x+12, y+14), (x+17, y+7)], RUST)
    d.rectangle((0, 85, 255, 159), RUST)
    d.polygon([(0, 75), (30, 70), (76, 78), (128, 83), (177, 86),
               (211, 85), (247, 72), (255, 70), (255, 91), (0, 91)], WINE)
    d.polygon([(0, 96), (32, 88), (88, 86), (149, 92), (192, 88),
               (255, 97), (255, 159), (0, 159)], BARK)
    d.polygon([(0, 91), (7, 89), (97, 96), (149, 93), (176, 89),
               (231, 88), (255, 84), (255, 159), (0, 159)], INK)
    # Telegraph posts and a stepped main street behind the rider.
    for x, y in ((12, 48), (45, 61), (66, 69)):
        d.line((x, y, x, 87), BARK, width=2)
        d.line((x-6, y+3, x+6, y+3), BARK, width=2)
        for dx in (-5, -2, 2, 5):
            d.line((x+dx, y+1, x+dx, y+3), BARK)
    d.line([(0, 48), (7, 49), (18, 50), (31, 58), (40, 62),
            (50, 62), (62, 69), (71, 70), (84, 75)], BARK)
    for i, (x, y, w) in enumerate(((81, 78, 16), (66, 75, 14), (43, 72, 21),
                                    (18, 67, 21), (-7, 62, 24))):
        d.rectangle((x, y, x+w, 90), BARK)
        d.rectangle((x-1, y, x+w+1, y+1), INK)
        if i % 2:
            d.rectangle((x+4, y-2, x+w-4, y), BARK)
        d.rectangle((x+w-2, y+2, x+w, 90), WINE)
        for wx in range(x+3, x+w-3, 5):
            d.rectangle((wx, y+4, wx+1, y+7), FIRE if (wx+i) % 3 else OCHRE)
        d.rectangle((x-1, y+9, x+w+1, y+10), INK)
        d.rectangle((x+w//2-2, y+11, x+w//2+1, max(y+11, 90)), INK)
    for x, h in ((137, 9), (246, 31), (238, 12), (109, 7)):
        y = 92-h
        w = 3 if h > 20 else 1
        d.line((x, y, x, 92), INK, width=w)
        for s in (-1, 1):
            end = x+s*(w+2)
            d.line([(end, y+2+s), (end, y+5+s), (x, y+6+s)], INK, width=w)
    for x in range(0, 256, 13):
        y = 92 + x*19 % 6
        d.line((x, y, x+3, y-4, x+2, y, x+7, y-2), INK)


def _rider(d):
    # Profile against the sun. Coordinates are on the actual PPU pixel grid.
    def shape(points, color=INK):
        d.polygon(points, color)

    shape([(165, 73), (156, 72), (148, 77), (144, 86), (137, 90),
           (146, 88), (144, 91), (153, 86), (157, 80), (164, 81)])
    shape([(178, 67), (162, 72), (157, 78), (158, 83), (166, 89), (168, 94),
           (175, 94), (173, 91), (170, 91), (166, 85), (177, 81), (188, 81),
           (196, 78), (203, 71), (209, 61), (213, 51), (214, 44), (218, 48),
           (222, 48), (224, 45), (220, 40), (217, 34), (217, 28), (213, 33),
           (209, 29), (210, 34), (204, 36), (198, 44), (194, 48), (198, 48),
           (192, 55), (190, 59)])
    shape([(171, 80), (170, 85), (178, 86), (188, 91), (195, 91), (192, 88),
           (190, 88), (181, 82), (179, 78)])
    shape([(199, 66), (214, 63), (221, 68), (226, 66), (225, 71), (221, 71),
           (213, 67), (199, 73)])
    shape([(197, 71), (211, 71), (217, 79), (220, 80), (218, 84), (215, 82),
           (211, 77), (209, 76), (193, 77)])
    d.line([(209, 40), (202, 50), (201, 57), (196, 61)], WINE)
    d.point((216, 39), GOLD)
    # Coat, hat, extended arm, reins, then the boot and saddle blanket.
    shape([(173, 57), (172, 50), (175, 42), (178, 38), (177, 34), (185, 32),
           (186, 37), (184, 38), (184, 41), (188, 43), (190, 51), (200, 49),
           (200, 52), (187, 56), (184, 53), (184, 59), (193, 61), (190, 72),
           (194, 74), (185, 75), (185, 65), (176, 68), (162, 67)])
    shape([(167, 36), (175, 33), (176, 27), (179, 26), (184, 26), (186, 32),
           (193, 33), (190, 35), (173, 37)])
    d.line((177, 31, 184, 30), RUST)
    d.line((172, 61, 179, 58, 183, 59), WINE, width=2)
    d.line((174, 68, 182, 67, 184, 74, 176, 75, 174, 68), WINE, width=2)
    d.line((186, 50, 193, 53, 202, 48, 214, 45), INK)
    d.line((198, 51, 206, 53, 216, 44), INK)
    d.line((181, 40, 169, 40, 161, 37, 166, 42, 161, 43, 172, 45, 181, 42), BRICK)
    d.line((181, 39, 172, 41, 164, 39), RED)


# Slab-serif cutouts on a 16 by 20 design grid. The narrow C is the small
# raised letter in McCree. Each entry carries an optional counter.
_SLAB = {
    'M': (((0, 0), (6, 0), (8, 7), (10, 0), (16, 0), (16, 3), (15, 3),
           (15, 16), (16, 16), (16, 20), (10, 20), (10, 16), (11, 16),
           (11, 9), (8, 17), (5, 9), (5, 16), (6, 16), (6, 20),
           (0, 20), (0, 16), (1, 16), (1, 3), (0, 3)),),
    'A': (((3, 0), (13, 0), (13, 3), (15, 16), (16, 16), (16, 20),
           (10, 20), (10, 16), (11, 16), (10, 13), (6, 13), (5, 16),
           (6, 16), (6, 20), (0, 20), (0, 16), (1, 16), (3, 3)),
          ((7, 5), (9, 5), (9, 10), (7, 10))),
    'D': (((0, 0), (12, 0), (16, 4), (16, 16), (12, 20), (0, 20),
           (0, 17), (2, 17), (2, 3), (0, 3)),
          ((7, 4), (9, 4), (11, 6), (11, 14), (9, 16), (7, 16))),
    'O': (((4, 0), (12, 0), (16, 4), (16, 16), (12, 20), (4, 20),
           (0, 16), (0, 4)), ((6, 4), (10, 4), (10, 16), (6, 16))),
    'G': (((4, 0), (16, 0), (16, 7), (11, 7), (11, 4), (6, 4),
           (6, 16), (10, 16), (10, 13), (8, 13), (8, 10), (16, 10),
           (16, 20), (4, 20), (0, 16), (0, 4)),),
    'C': (((4, 0), (16, 0), (16, 7), (11, 7), (11, 4), (6, 4),
           (6, 16), (11, 16), (11, 13), (16, 13), (16, 20), (4, 20),
           (0, 16), (0, 4)),),
    'R': (((0, 0), (13, 0), (16, 3), (16, 8), (13, 10), (15, 12),
           (15, 16), (16, 16), (16, 20), (10, 20), (10, 13), (8, 12),
           (7, 12), (7, 17), (8, 17), (8, 20), (0, 20), (0, 17), (2, 17),
           (2, 3), (0, 3)), ((7, 4), (11, 4), (11, 8), (7, 8))),
    'E': (((0, 0), (16, 0), (16, 7), (12, 7), (12, 4), (7, 4),
           (7, 8), (11, 8), (11, 12), (7, 12), (7, 16), (12, 16),
           (12, 13), (16, 13), (16, 20), (0, 20), (0, 17), (2, 17),
           (2, 3), (0, 3)),),
}


def _logotype(image):
    mask = Image.new('L', image.size)
    d = ImageDraw.Draw(mask)
    for word, top, steps in (
        ('MADDOG', 8, ((13, 24, 25), (40, 17, 21), (60, 17, 21),
                       (86, 21, 25), (110, 17, 21), (130, 17, 21))),
        ('MCCREE', 40, ((13, 25, 26), (41, 14, 14), (58, 21, 26),
                        (82, 20, 23), (105, 20, 23), (128, 20, 23)))):
        for i, (char, (x, width, height)) in enumerate(zip(word, steps)):
            y = top + (2 if (word == 'MCCREE' and i == 1) else steps[0][2]-height)
            for j, contour in enumerate(_SLAB[char]):
                d.polygon([(x+round(u*width/16), y+round(v*height/20))
                           for u, v in contour], 255 if j == 0 else 0)
    d.line((41, 60, 55, 60), 255, width=3)
    bold = mask.filter(ImageFilter.MaxFilter(5))
    for dx, dy, color, silhouette in ((1, 3, INK, bold), (0, 0, INK, bold),
                                       (0, 1, RUST, mask.filter(ImageFilter.MaxFilter(3))),
                                       (0, 0, INK, mask.filter(ImageFilter.MaxFilter(3)))):
        image.paste(color, (dx, dy, 256+dx, 160+dy), silhouette)
    for y in range(6, 68):
        for x in range(10, 150):
            if not mask.getpixel((x, y)):
                continue
            row = (y-8) % 32
            tone = (CREAM if row < 11 else GOLD if row < 16 else
                    APRICOT if row < 19 else FIRE if row < 23 else GOLD)
            if not (mask.getpixel((x, y-1)) and mask.getpixel((x-1, y))):
                tone = PAPER
            elif not (mask.getpixel((x, y+1)) and mask.getpixel((x+1, y))):
                tone = OCHRE
            image.putpixel((x, y), tone)


def _plate(d, box, warm=False):
    x, y, r, b = box
    def slab(i, color, shift=0):
        left, right, top, bot = x+i, r-i, y+i+shift, b-i+shift
        k = max(1, 4-i//2)
        d.polygon([(left+k, top), (right-k, top), (right, top+k), (right, bot-k),
                   (right-k, bot), (left+k, bot), (left, bot-k), (left, top+k)], color)
    slab(0, BARK, 3)
    slab(0, OCHRE)
    slab(1, BARK)
    slab(2, APRICOT if warm else SAGE)
    slab(3, GOLD if warm else CREAM)
    d.line((x+5, y+3, r-5, y+3), PAPER)
    d.line((x+4, b-3, r-4, b-3), APRICOT if warm else SAGE)
    for cx in (x+5, r-5):
        for cy in (y+5, b-5):
            d.rectangle((cx, cy, cx+1, cy+1), RUST)
            d.point((cx, cy), OCHRE)


def _bullseye(d, x, y, r):
    for radius in range(r, -1, -3):
        d.ellipse((x-radius, y-radius, x+radius, y+radius),
                  (BRICK, PAPER)[((r-radius)//3) % 2])


def _title(image, d):
    _sunset(d)
    _rider(d)
    _logotype(image)
    for i, word in enumerate(('PLAY', 'PRACTICE', 'CONTROLS')):
        x = 48+80*i
        _plate(d, (x-36, 108, x+36, 146), i == 0)
        if i == 0:
            _star(d, x, 121, 9, RUST, BARK)
        elif i == 1:
            _bullseye(d, x, 121, 8)
        else:
            d.rounded_rectangle((x-11, 116, x+11, 126), 4, SLATE)
            d.rectangle((x-8, 120, x-2, 122), PAPER)
            d.rectangle((x-6, 118, x-4, 124), PAPER)
            for dx, dy, color in ((4, 1, GOLD), (7, -1, RED)):
                d.rectangle((x+dx-1, 120+dy, x+dx+1, 122+dy), color)
        _text(d, x, 132, word, INK)
def _header(d, word, note=''):
    # The long brass sign is a single piece with a folded red ribbon.
    d.rectangle((0, 0, 255, 38 if note else 31), INK)
    d.rectangle((0, 0, 255, 1), OCHRE)
    d.line((13, 3, 242, 3), RUST)
    d.line((13, 25, 242, 25), RUST)
    for x in (21, 235):
        _star(d, x, 14, 7, APRICOT)
        d.point((x, 12), PAPER)
    _text(d, 129, 9, word, RUST, 2)
    _text(d, 128, 7, word, CREAM, 2)
    if note:
        _text(d, 128, 29, note, GOLD)


def _footer(d, word):
    d.rectangle((0, 135, 255, 159), INK)
    d.line((14, 136, 241, 136), RUST)
    d.line((0, 158, 255, 158), OCHRE)
    _text(d, 128, 144, word, CREAM)
    for x in (12, 243):
        d.polygon([(x, 133), (x+3, 136), (x, 139), (x-3, 136)], GOLD)


def _choice(d, retry):
    _sunset(d)
    _header(d, 'CONTINUE?' if retry else 'DIFFICULTY')
    for i, x in enumerate((68, 188)):
        _plate(d, (x-56, 64, x+55, 128), i == 0)
        if retry:
            label, note = (('YES', 'TRY AGAIN'), ('NO', 'END GAME'))[i]
            if i == 0:
                d.line((x-9, 80, x-3, 86, x+8, 74), TEAL, width=5)
            else:
                d.line((x-7, 73, x+7, 87), BRICK, width=5)
                d.line((x-7, 87, x+7, 73), BRICK, width=5)
        else:
            label, note = (('ASSIST', 'AIM GUIDES'), ('ARCADE', 'NO GUIDES'))[i]
            _bullseye(d, x, 80, 9 if not i else 6)
            for dx in (-13, 13):
                d.line((x+dx, 80, x+dx*2, 80), OCHRE)
                d.point((x+dx*2, 79), OCHRE)
        _text(d, x, 94, label, INK, 2)
        _text(d, x, 113, note, WINE)
    _footer(d, 'CHOOSE YES OR NO' if retry else 'B  /  BACK')


def _controls(d):
    _header(d, 'CONTROLS', 'START PAUSES    LIGHT GUN IN PORT 2')
    d.rectangle((0, 39, 255, 133), BARK)
    for y, label, line in (
        (42, 'PAD', 'D-PAD AIM  Y FINE A HIT B RELOAD'),
        (54, 'MOUSE', 'LEFT HIT RIGHT RELOAD BOTH PAUSE'),
        (101, 'GUNS', 'TRIGGER FIRE   OFFSCREEN RELOAD'),
        (112, 'SCOPE', 'CURSOR TRACK   PAUSE / RESUME'),
        (123, 'JUSTIFIER', 'AUTO TRACK   START PAUSES')):
        _text(d, 10, y, label, GOLD, center=False)
        _text(d, 75 if label == 'JUSTIFIER' else 51, y, line, PAPER, center=False)
    d.rectangle((0, 65, 255, 97), INK)
    for y in (65, 97):
        d.line((0, y, 255, y), OCHRE)
    _text(d, 57, 71, 'CALIBRATE GUN', GOLD)
    _text(d, 57, 83, 'HOLD PAD SELECT', PAPER)
    d.ellipse((114, 66, 142, 94), GOLD)
    _bullseye(d, 128, 80, 12)
    _text(d, 199, 71, 'AIM AT CENTER', GOLD)
    _text(d, 199, 83, 'PRESS TRIGGER', PAPER)
    _footer(d, 'CLICK TO RETURN')


def _building(d, x, i):
    # Brick bank, saloon with batwing doors, sheriff's office, barn and rail.
    front, shadow = ((APRICOT, RUST), (OCHRE, WINE),
                     (SAGE, TEAL), (RUST, WINE))[i]
    d.rectangle((x-19, 66, x+19, 86), shadow)
    d.rectangle((x-19, 66, x+15, 86), front)
    d.rectangle((x-20, 85, x+20, 87), BARK)
    d.line((x-21, 87, x+21, 87), OCHRE)
    for y in range(69, 84, 3):
        d.line((x-19, y, x+15, y), shadow)
    for dx in (-13, 11):
        d.rectangle((x+dx-2, 74, x+dx+2, 81), INK)
        d.rectangle((x+dx-1, 75, x+dx+1, 79), GOLD)
        d.line((x+dx, 75, x+dx, 79), RUST)
        d.line((x+dx-1, 77, x+dx+1, 77), RUST)
    d.rectangle((x-6, 73, x+4, 85), INK)
    d.rectangle((x-5, 74, x+3, 84), WINE)
    if i == 0:
        for dx in (-18, -7, 5, 16):
            d.rectangle((x+dx, 67, x+dx+2, 84), CREAM)
            d.line((x+dx+2, 67, x+dx+2, 84), GOLD)
            for y in (69, 83):
                d.line((x+dx-1, y, x+dx+3, y), BARK)
        d.polygon([(x-23, 67), (x-1, 54), (x+22, 67)], BARK)
        d.polygon([(x-18, 66), (x-1, 56), (x+17, 66)], GOLD)
        d.ellipse((x-4, 59, x+2, 65), RUST)
        d.point((x-1, 61), CREAM)
        d.line((x-22, 67, x+21, 67), INK, width=2)
    elif i == 3:
        d.polygon([(x-21, 68), (x-15, 58), (x, 53), (x+15, 58), (x+21, 68)], RUST)
        d.line((x-22, 68, x-15, 57, x, 52, x+15, 57, x+22, 68), INK, width=3)
        d.rectangle((x-5, 59, x+3, 65), CREAM)
        d.rectangle((x-4, 60, x+2, 64), INK)
        d.rectangle((x-8, 71, x+6, 85), CREAM, outline=INK)
        d.rectangle((x-6, 73, x+4, 83), RUST)
        for sign in (-1, 1):
            d.line((x-1+5*sign, 73, x-1-5*sign, 83), CREAM)
        for offset in (-22, 12):
            d.rectangle((x+offset, 79, x+offset+10, 80), BARK)
            d.rectangle((x+offset, 82, x+offset+10, 83), BARK)
            for post in (offset, offset+8):
                d.line((x+post, 77, x+post, 86), INK, width=2)
    else:
        d.rectangle((x-21, 58, x+19, 69), shadow, outline=INK)
        if i == 1:
            d.rectangle((x-14, 55, x+12, 59), shadow)
            d.rectangle((x-10, 53, x+8, 56), shadow)
            d.rectangle((x-5, 75, x+3, 81), APRICOT)
            d.line((x-1, 74, x-1, 82), BARK)
            for y in (76, 79):
                d.line((x-5, y, x-3, y), RUST)
                d.line((x+1, y, x+3, y), RUST)
            for dx in (-8, 6):
                _star(d, x+dx, 62, 3, CREAM)
        _star(d, x-1, 62, 5 if i == 2 else 4, GOLD)
        d.rectangle((x-22, 68, x+20, 70), BARK)
        d.line((x-22, 68, x+20, 68), OCHRE)
        for dx in (-19, 17):
            d.line((x+dx, 71, x+dx, 84), INK, width=2)


def _town(d, cleared):
    _sunset(d)
    _header(d, 'MAIN STREET', 'CHOOSE YOUR DESTINATION')
    for i, label in enumerate(('BANK', 'SALOON', 'OFFICE', 'CORRAL')):
        # See the town picker. These are the inclusive pixel bounds.
        x = 38+60*i
        done = cleared & (1 << i)
        _plate(d, (x-27, 43, x+27, 128), not done)
        _building(d, x, i)
        _text(d, x, 93, label, INK)
        d.ellipse((x-8, 106, x+8, 122), TEAL if done else RUST, outline=BARK)
        if done:
            d.line((x-4, 114, x-1, 117, x+5, 111), PAPER, width=2)
        else:
            _star(d, x, 114, 6, CREAM)
    _footer(d, 'ALL CLEAR' if cleared == 15 else 'PICK A STAR')


def _outcome(d, chapter):
    _sunset(d)
    word = {3: 'GAME OVER', 4: 'TOWN SAVED', 6: 'PRACTICE OVER', 8: 'MISSED'}[chapter]
    passed = chapter in (4, 6)
    # The sheriff's badge catches the light on completion.
    for radius, color in ((35, INK), (32, GOLD if passed else FIRE),
                          (30, BARK), (27, INK)):
        d.ellipse((128-radius, 44-radius, 128+radius, 44+radius), color)
    if passed:
        for y in (37, 46):
            for x, s in ((87, -1), (169, 1)):
                d.line((x, y, x+s*35, y), GOLD, width=2)
                d.line((x, y+4, x+s*26, y+4), FIRE)
        _star(d, 128, 45, 25, GOLD)
        _star(d, 128, 45, 14, OCHRE)
        d.ellipse((122, 39, 134, 51), CREAM, outline=GOLD)
        _star(d, 128, 45, 5, RUST)
    elif chapter == 8:
        _bullseye(d, 128, 44, 23)
        d.ellipse((144, 25, 153, 34), INK, outline=CREAM)
    else:
        d.ellipse((110, 23, 146, 55), CREAM)
        d.rectangle((117, 47, 139, 58), CREAM)
        for x in (121, 126, 131, 136):
            d.rectangle((x-1, 58, x+1, 63), GOLD)
        for x in (120, 136):
            d.ellipse((x-5, 35, x+5, 46), INK)
        d.polygon([(128, 44), (125, 52), (131, 52)], BARK)
    d.rectangle((0, 89, 255, 159), INK)
    _text(d, 129, 97, word, RUST, 2)
    _text(d, 128, 95, word, CREAM, 2)
    _plate(d, (54, 119, 202, 146), passed)
    _text(d, 128, 129, 'TRY AGAIN' if chapter == 8 else 'CLICK FOR TITLE', INK)


def screen(chapter_id, cleared=0):
    """Return a 256×160 RGB menu frame. Town bits run from bank to corral."""
    image = Image.new('RGB', (256, 160), INK)
    d = ImageDraw.Draw(image)
    if chapter_id == 0:
        _title(image, d)
    elif chapter_id in (1, 2):
        _choice(d, chapter_id == 2)
    elif chapter_id == 5:
        _controls(d)
    elif chapter_id == 7:
        _town(d, cleared)
    elif chapter_id in (3, 4, 6, 8):
        _outcome(d, chapter_id)
    else:
        raise ValueError(f'Unknown menu card {chapter_id}')
    return image
