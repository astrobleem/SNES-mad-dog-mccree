#!/usr/bin/env python3
"""Drive the Mad Dog McCree port using Snes9x libretro and ordinary controller input.

The checker reads the matching WLA symbol map and observes WRAM, PPU output
and stereo samples. No controller position or game state is injected.
"""

import argparse
import ctypes as c
import json
import os
from pathlib import Path
import struct
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

# libretro.h IDs. Snes9x registers Scope and Justifier as lightgun subclasses 1 and 2.
PAD, MOUSE, LIGHTGUN, SCOPE, JUSTIFIER = 1, 2, 4, 0x104, 0x204
B, Y, SELECT, START, UP, DOWN, LEFT, RIGHT, A = range(9)
M_LEFT, M_RIGHT = 2, 3
FIRE, CURSOR, PAUSE, OFFSCREEN = 2, 3, 6, 15
GUN_START = PAUSE  # Lightgun Start is the Scope's Pause button.
SYSTEM_RAM = 2
TITLE, LEVEL, TOWN, PLAY, MISS, CONTINUE, OVER, WIN, HELP, UNUSED, TRAINED, INTRO = range(12)


def read_symbols(path):
    """WLA emits absolute WRAM labels as bbbb:7exxxx or bbbb:7fxxxx."""
    symbols = {}
    for line in path.read_text().splitlines():
        if line[4:7] in (':7e', ':7f'):
            addr, name = line.split()[:2]
            symbols[name] = int(addr.split(':')[1], 16) - 0x7e0000
    return symbols


class GameInfo(c.Structure):
    _fields_ = [('path', c.c_char_p), ('data', c.c_void_p), ('size', c.c_size_t), ('meta', c.c_char_p)]


class Console:
    """Minimal libretro frontend. Ports in the callback are zero-based."""

    def __init__(self, core_path, path, symbols, ports):
        self.symbols = symbols
        self.path = path
        self.ports = ports
        self.tick_count = 0
        self.frame = None
        self.peak = 0
        self.buttons = {}
        self.aim = (128, 80)
        self.callbacks = []
        core = self.core = c.CDLL(str(core_path.resolve()))
        ptr, ui, size = c.c_void_p, c.c_uint, c.c_size_t

        def register(name, fn, *types):
            callback = c.CFUNCTYPE(*types)(fn)
            self.callbacks.append(callback)
            getattr(core, 'retro_set_' + name)(callback)

        def environment(cmd, data):
            if cmd == 15 and data:  # RETRO_ENVIRONMENT_GET_VARIABLE
                option = (c.c_char_p * 2).from_address(data)
                if option[0] in (b'snes9x_superscope_crosshair', b'snes9x_justifier1_crosshair'):
                    # Compare the actual game reticle without the host overlay.
                    option[1] = b'0'
                    return True
            return cmd in (10, 11, 18, 35, 36)

        register('environment', environment, c.c_bool, ui, ptr)
        register('video_refresh', self.video, None, ptr, ui, ui, size)
        register('audio_sample', lambda l, r: None, None, c.c_int16, c.c_int16)
        register('audio_sample_batch', self.audio, size, ptr, size)
        register('input_poll', lambda: None, None)
        register('input_state', lambda p, d, i, b: self.buttons.get((p, d, b), 0),
                 c.c_int16, ui, ui, ui, ui)
        rom = path.read_bytes()
        checksum = sum(rom) & 0xffff
        if struct.unpack_from('<HH', rom, 0xffdc) != (checksum ^ 0xffff, checksum):
            raise AssertionError('Invalid HiROM checksum')
        core.retro_init()
        self.buf = c.create_string_buffer(rom)
        info = GameInfo(os.fsencode(path.resolve()), c.addressof(self.buf), len(rom), None)
        core.retro_load_game.restype = c.c_bool
        if not core.retro_load_game(c.byref(info)):
            core.retro_deinit()
            raise RuntimeError('Snes9x failed to load ROM')
        self.pal = bool(core.retro_get_region())
        self.height = 224
        core.retro_get_memory_data.restype = ptr
        core.retro_get_memory_size.restype = size
        addr = core.retro_get_memory_data(SYSTEM_RAM)
        if not addr or core.retro_get_memory_size(SYSTEM_RAM) < 0x20000:
            self.close()
            raise RuntimeError('Snes9x did not expose WRAM')
        self.ram = (c.c_ubyte * 0x20000).from_address(addr)
        for index, device in enumerate(ports):
            core.retro_set_controller_port_device(index, device)

    def video(self, data, width, height, pitch):
        if data:
            self.height = height
            pixels = (c.c_uint16 * (height * pitch // 2)).from_address(data)
            self.frame = np.ctypeslib.as_array(pixels).reshape(height, -1)[:, :width].copy()

    def audio(self, data, n):
        if n:
            samples = (c.c_int16 * (n * 2)).from_address(data)
            self.peak = max(self.peak, int(np.abs(np.ctypeslib.as_array(samples)).max()))
        return n

    def close(self):
        self.core.retro_unload_game()
        self.core.retro_deinit()

    def word(self, name):
        return struct.unpack_from('<H', self.ram, self.symbols[name])[0]

    def position(self):
        return self.word('pointerPixelX'), self.word('pointerPixelY')

    def check_reticle(self):
        x, y = self.position()
        # The gold center of the sprite must land on the selectable pixel.
        pixel = self.frame[self.word('pointerTop') + y, x]
        self.require(pixel & 0xffdf == 0xfe8b, f'Wrong reticle center at {(x, y)}')

    def require(self, condition, message):
        if not condition:
            fields = ('cpState', 'cpCleared', 'cpIndex', 'cpClock', 'cpActive',
                      'cpHit', 'cpScore', 'cpLives', 'cpAmmo', 'cpContinues', 'cpPaused',
                      'pointerDevice', 'pointerPixelX', 'pointerPixelY', 'GLOBAL.currentChapter',
                      'GLOBAL.currentFrame')
            details = ' '.join(f'{k}={self.word(k)}' for k in fields if k in self.symbols)
            raise AssertionError(f'Tick {self.tick_count} on ports {self.ports}: {message}\n{details}')

    def tick(self, *, pad=(), mouse=(), delta=(0, 0), scope=(), justifier=(), aim=None):
        self.buttons.clear()
        for p, device in enumerate(self.ports):
            if device == PAD:
                self.buttons.update({(p, PAD, button): 1 for button in pad})
            elif device == MOUSE:
                self.buttons[p, MOUSE, 0], self.buttons[p, MOUSE, 1] = delta
                self.buttons.update({(p, MOUSE, button): 1 for button in mouse})
            elif device in (SCOPE, JUSTIFIER):
                # The Justifier samples the beam between button presses too.
                if aim is not None:
                    self.aim = aim
                buttons = scope if device == SCOPE else justifier
                # Send the centre of each pixel in libretro's full-screen coordinates.
                top = self.word('pointerTop')
                self.buttons[p, LIGHTGUN, 13] = int((self.aim[0] + 0.5) * 65535 / 256) - 32767
                self.buttons[p, LIGHTGUN, 14] = int((self.aim[1] + top + 0.5) * 65535 / self.height) - 32767
                self.buttons.update({(p, LIGHTGUN, button): 1 for button in buttons})
        self.core.retro_run()
        self.tick_count += 1

    def idle(self, ticks=5):
        for _ in range(ticks):
            self.tick()

    def wait(self, limit=240, **fields):
        for _ in range(limit):
            if all(self.word(k) == v for k, v in fields.items()):
                return
            self.tick()
        self.require(False, f'Timed out waiting for {fields}')

    def card(self, chapter, label):
        # Art can be identical across a chapter boundary. The ROM discards
        # button edges until the new chapter has completed its first frame.
        self.wait(**{'GLOBAL.currentChapter': chapter})
        if not self.word('GLOBAL.currentFrame'):
            self.wait(**{'GLOBAL.currentFrame': 1})
        self.check_picture(chapter, 0, label)

    def check_picture(self, chapter, frame, label=None, limit=8):
        image = movie_frame(self.path.with_suffix('.msu'), chapter, frame)
        self.wait_art(image, label or f'Chapter {chapter} image {frame}', limit=limit)

    def wait_art(self, expected, label, limit=40):
        """Check the actual PPU output, excluding the movable OBJ cursor."""
        # Snes9x sends RGB565. Ignore the extra green bit.
        top = self.word('pointerTop')
        best = expected.size
        for _ in range(limit):
            wrong = (self.frame[top:top + 160] & 0xffdf) != expected
            x, y = self.position()
            wrong[max(0, y-7):y+9, max(0, x-7):x+9] = False
            best = min(best, np.count_nonzero(wrong))
            if not best:
                return
            self.tick()
        self.require(False, f'{label} never displayed correctly ({best} pixels differ)')

    def tap(self, **inputs):
        self.tick(**inputs)
        self.idle(5)

    def move(self, x, y):
        """Mouse deltas are signed magnitudes limited to 127 per packet."""
        for _ in range(6):
            old_x, old_y = self.position()
            if (x, y) == (old_x, old_y):
                return
            delta = tuple(max(-127, min(127, d)) for d in (x - old_x, y - old_y))
            self.tick(delta=delta)
            self.idle(3)
        self.require(self.position() == (x, y), f'Expected pointer at {(x, y)}')

    def click(self, x, y):
        self.move(x, y)
        self.tap(mouse=(M_LEFT,))

    @property
    def chapter(self):
        return self.word('GLOBAL.currentChapter')

    @property
    def position_in_chapter(self):
        return self.word('GLOBAL.currentFrame')

    def movie(self, chapter, limit=18000):
        for _ in range(limit):
            if self.chapter == chapter and self.position_in_chapter:
                return
            self.tick()
        self.require(False, f'Timed out waiting for chapter {chapter}')

    def boot(self):
        self.scenes = json.loads((self.path.parent / 'campaign.json').read_text(encoding='utf-8'))['scenes']
        self.idle(100)
        self.require(self.frame is not None and self.frame.shape == (224, 256),
                     'Expected 256x224 output')
        self.require(self.word('cpState') == INTRO, 'Expected the opening movie')
        self.require(self.word('pointerTop') == (31 if self.pal else 26), 'Incorrect video origin')
        self.movie(self.scenes['scene4']['id'])
        self.require(self.position_in_chapter > 0, 'Opening movie failed to start')

    def title(self, **inputs):
        if inputs:
            self.tap(**inputs)
        self.wait(cpState=TITLE, limit=1600)
        self.card(0, 'Title')

    def scene(self, name, limit=4800):
        scene = self.scenes[name]
        self.movie(scene['id'], limit=limit)
        self.require(self.word('cpState') == PLAY, f'Expected {name} in play state')
        return scene

    def begin(self, arcade=True):
        self.click(48, 126)
        self.wait(cpState=LEVEL)
        self.card(1, 'Difficulty')
        self.click(180 if arcade else 60, 90)
        self.scene('scene24')
        self.wait(cpDifficulty=2 if arcade else 1, cpAmmo=6, cpLives=3, cpScore=0)


def movie_frame(path, chapter, frame):
    """Independently read one frame from the MSU pointer tables and decode its pixels."""
    with path.open('rb') as stream:
        stream.seek(32 + 4 * chapter)
        chapter_pos, = struct.unpack('<I', stream.read(4))
        stream.seek(chapter_pos + 4 + 4 * frame)
        frame_pos, = struct.unpack('<I', stream.read(4))
        stream.seek(frame_pos)
        index, lengths = struct.unpack('<HI', stream.read(6))
        if index != frame:
            raise ValueError(f'Wrong frame ID in chapter {chapter}: expected {frame}, got {index}')
        tilemap = stream.read((lengths & 0x7ff) * 2)
        tiles = stream.read(((lengths >> 11) & 0x7ff) * 32)
        palette = stream.read((lengths >> 22) * 2)
    # Rebuild the 32×20 plane from the hardware-facing 4bpp tile stream.
    entries = np.frombuffer(tilemap, dtype='<u2')
    data = np.frombuffer(tiles, dtype='u1').reshape(-1, 2, 8, 2)
    planes = np.unpackbits(data.transpose(0, 2, 1, 3).reshape(-1, 8, 4, 1), axis=-1)
    patterns = (planes * np.array([1, 2, 4, 8], 'u1')[None, None, :, None]).sum(2)
    indices = patterns[entries & 0x3ff]
    h, v = entries & 0x4000 != 0, entries & 0x8000 != 0
    indices[h] = indices[h, :, ::-1]
    indices[v] = indices[v, ::-1]
    colors = np.frombuffer(palette, dtype='<u2')
    mapped = colors[indices + (((entries >> 10) & 7) * 16)[:, None, None]]
    rgb = ((mapped & 31) << 11) | ((mapped & 992) << 1) | (mapped >> 10)
    return rgb.reshape(20, 32, 8, 8).transpose(0, 2, 1, 3).reshape(160, 256)


def center(zone):
    left, right, top, bottom = zone['rect']
    return (left + right) // 2, (top + bottom) // 2


def check_pad(g):
    # Let the entire intro finish, observing PPU timing and the PCM output.
    first = g.position_in_chapter
    g.peak = 0
    g.idle(250 if g.pal else 300)
    g.require(g.position_in_chapter - first in (49, 50), 'Expected 10 pictures per second')
    g.require(g.peak > 500, 'Opening scene is silent')
    g.title()
    g.wait(pointerDevice=0, pointerPixelX=128, pointerPixelY=80)
    for _ in range(24):
        g.tick(pad=(LEFT,))
    g.idle()
    g.wait(pointerPixelX=56)
    g.tap(pad=(Y, LEFT))
    g.wait(pointerPixelX=55)
    g.check_reticle()
    g.tap(pad=(START,))
    g.wait(cpState=LEVEL)
    g.card(1, 'Difficulty')
    g.tap(pad=(B,))
    g.wait(cpState=TITLE)
    g.card(0, 'Back to title')
    g.tap(pad=(START,))
    g.wait(cpState=LEVEL)
    g.card(1, 'Difficulty')
    g.tap(pad=(A,))
    g.scene('scene24')
    g.wait(cpDifficulty=1)
    g.tap(pad=(START,))
    g.wait(cpPaused=1)
    before = g.position_in_chapter
    g.idle(50)
    g.require(before == g.position_in_chapter, 'Pad pause failed')
    g.tap(pad=(START,))
    g.wait(cpPaused=0)
    g.idle(18)
    g.require(before < g.position_in_chapter, 'Pad resume failed')


def check_mouse(g):
    g.title(mouse=(M_LEFT,))
    for x, y, value in ((0, 0, 0), (255, 159, 100)):
        g.move(x, y)
        g.tap(delta=((-50, -50) if value == 0 else (50, 50)))
        g.wait(mouseDetected=2, pointerDevice=1, pointerPixelX=x, pointerPixelY=y,
               pointerNormX=value, pointerNormY=value)
        g.check_reticle()
    g.click(208, 126)
    g.wait(cpState=HELP)
    g.card(5, 'Controls')
    g.tap(mouse=(M_RIGHT,))
    g.wait(cpState=TITLE)
    g.card(0, 'Back to title')
    g.begin()
    g.tick(mouse=(M_LEFT, M_RIGHT))
    g.tick(mouse=(M_LEFT,))
    g.idle()
    g.wait(cpPaused=1)
    before = g.position_in_chapter
    g.idle(50)
    g.require(before == g.position_in_chapter, 'Movie advanced during mouse pause')
    g.tick(mouse=(M_LEFT, M_RIGHT))
    g.tick(mouse=(M_RIGHT,))
    g.idle()
    g.wait(cpPaused=0)
    g.idle(18)
    g.require(before < g.position_in_chapter, 'Mouse resume failed')


def check_scope(g):
    g.title(pad=(START,))
    g.wait(scopeDetected=1)
    for x, y in ((0, 0), (255, 159), (219, 108), (38, 51)):
        g.tap(scope=(CURSOR,), aim=(x, y))
        g.wait(pointerDevice=2, pointerPixelX=x, pointerPixelY=y, cpState=TITLE)
        g.check_reticle()
    # A deliberate offset at the calibration pip should be subtracted later.
    g.tap(pad=(SELECT,), scope=(FIRE,), aim=(130, 77))
    g.wait(cpState=TITLE, scopeOffsetX=0xfffe, scopeOffsetY=3,
           pointerPixelX=128, pointerPixelY=80)
    g.tap(scope=(FIRE,), aim=(50, 123))
    g.wait(cpState=LEVEL, pointerPixelX=48, pointerPixelY=126)
    g.card(1, 'Difficulty')
    g.tap(scope=(FIRE,), aim=(62, 87))
    g.scene('scene24')
    g.wait(cpDifficulty=1)
    g.tap(scope=(PAUSE,))
    g.wait(cpPaused=1)
    g.tap(scope=(PAUSE,))
    g.wait(cpPaused=0)
    scene = g.scene('scene24a')
    zone = next(z for z in scene['zones'] if z['dest'] == 'scene25')
    g.wait(cpClock=zone['first'], limit=1600)
    x, y = center(zone)
    g.tap(scope=(FIRE,), aim=(x + 2, y - 3))
    g.scene('scene25', limit=100)
    g.wait(cpScore=100, cpAmmo=5, pointerDevice=2, pointerPixelX=x, pointerPixelY=y)
    g.tap(scope=(OFFSCREEN, FIRE))
    g.wait(cpAmmo=6, cpScore=100)


def check_justifier(g):
    g.wait(justifierDetected=1, scopeDetected=0)
    g.title(justifier=(GUN_START,))
    # Only the blue gun is connected. Tracking must work with no trigger.
    for x, y in ((0, 0), (255, 159), (219, 108), (38, 51)):
        g.tick(aim=(x, y))
        g.idle(5)
        g.wait(pointerDevice=3, pointerPixelX=x, pointerPixelY=y, cpState=TITLE, limit=4)
        g.check_reticle()

    # Moving off-screen from Play and firing in the same frame must not select it.
    # Eleven frames per attempt exercise both phases of the gun selection.
    g.tick(aim=(48, 126))
    for _ in range(2):
        g.idle(5)
        g.require(g.position() == (48, 126), 'Expected to be aiming at Play')
        g.tick(justifier=(OFFSCREEN, FIRE))
        for _ in range(5):
            g.tick(justifier=(OFFSCREEN,))
        g.require(g.word('cpState') == TITLE, 'Off-screen trigger clicked the last target')

    for _ in range(3):
        g.tick(pad=(SELECT,))
    g.require(g.word('scopeCalibrating'), 'Select did not arm Justifier calibration')
    g.tap(pad=(SELECT,), justifier=(FIRE,), aim=(130, 77))
    g.wait(cpState=TITLE, scopeOffsetX=0xfffe, scopeOffsetY=3,
           pointerPixelX=128, pointerPixelY=80, scopeCalibrating=0, limit=12)
    for x, y, state in ((48, 126, LEVEL), (60, 90, PLAY)):
        # A tap at a new position must never reuse the previous beam.
        g.tap(justifier=(FIRE,), aim=(x + 2, y - 3))
        g.wait(cpState=state, pointerPixelX=x, pointerPixelY=y, limit=24)
    g.scene('scene24')
    g.wait(cpDifficulty=1)
    for _ in range(8):
        g.tick(justifier=(GUN_START,))
    g.idle()
    g.wait(cpPaused=1, limit=6)
    g.tap(justifier=(GUN_START,))
    g.wait(cpPaused=0, limit=6)

    scene = g.scene('scene24a')
    zone = next(z for z in scene['zones'] if z['dest'] == 'scene25')
    x, y = center(zone)
    g.tick(aim=(x + 2, y - 3))
    g.wait(cpClock=zone['first'], limit=1600)
    # Holding the trigger through several blue/pink selections spends one round.
    for _ in range(12):
        g.tick(justifier=(FIRE,))
    g.idle()
    g.scene('scene25', limit=100)
    g.wait(cpScore=100, cpAmmo=5, pointerDevice=3, pointerPixelX=x, pointerPixelY=y, limit=8)
    g.tick(justifier=(OFFSCREEN, FIRE))
    for _ in range(5):
        g.tick(justifier=(OFFSCREEN,))
    g.wait(cpAmmo=6, cpScore=100, cpLives=3, limit=8)


def check_retries(g):
    """Exercise nonlethal misses, empty shots, timeouts and town retries."""
    g.title(mouse=(M_LEFT,))
    g.begin(arcade=False)
    g.click(128, 80)
    g.scene('scene24a')
    g.click(60, 70)
    g.wait(cpScore=50, cpAmmo=5)
    g.tap(mouse=(M_LEFT,))
    g.wait(cpScore=50, cpAmmo=4)
    for count in (3, 2, 1, 0, 0):
        g.click(15, 130)
        g.wait(cpAmmo=count, cpScore=50, cpLives=3, limit=15)
    g.tap(mouse=(M_RIGHT,))
    g.wait(cpAmmo=6)
    g.move(210, 80)
    g.wait(cpClock=33, limit=300)
    g.tap(mouse=(M_LEFT,))
    g.scene('scene25')
    g.wait(cpScore=150, cpAmmo=5, cpLives=3)
    # Let this scene time out before retrying successfully.
    g.wait(cpState=MISS, cpLives=2, limit=800)
    g.card(8, 'Timeout')
    g.scene('scene25')
    g.wait(cpScore=150, cpAmmo=6, cpLives=2)
    g.wait(cpClock=34, limit=400)
    g.tap(mouse=(M_LEFT,))
    scene = g.scene('scene26')
    g.wait(cpScore=250)
    # A bonus on an otherwise skippable film must take precedence over skip.
    bonus = next(z for z in scene['zones'] if z['kind'] == 'bonus')
    g.click(*center(bonus))
    g.wait(cpState=PLAY, cpScore=300)
    g.click(128, 80)
    g.wait(cpState=TOWN)
    g.card(16, 'Assist town')
    g.click(38, 85)
    # A bystander crossing the bank must not score as a successful hit.
    for credits, maximum in ((7, 2), (6, 3)):
        for lives in range(maximum, 0, -1):
            g.scene('scene45')
            g.wait(cpLives=lives, cpContinues=credits, cpAmmo=6)
            g.move(135, 85)
            g.wait(cpClock=16)
            g.tap(mouse=(M_LEFT,))
            g.wait(cpState=MISS, cpLives=lives-1, cpScore=300)
            g.card(8, 'Bystander')
        g.wait(cpState=CONTINUE)
        g.card(2, 'Continue')
        g.click(60 if credits == 7 else 180, 90)
    g.wait(cpState=OVER, cpContinues=6)
    g.card(3, 'Game over')
    g.tap(mouse=(M_LEFT,))
    g.wait(cpState=TITLE, cpLives=3, cpAmmo=6, cpContinues=7, cpScore=0)


def check_practice(g):
    g.title(mouse=(M_LEFT,))
    g.click(128, 126)
    g.scene('scene7')
    g.scene('scene11')
    g.click(0, 0)
    g.wait(cpAmmo=5, cpLives=3, cpScore=0)
    g.tap(mouse=(M_RIGHT,))
    g.wait(cpAmmo=6)
    for n in range(11, 22, 2):
        key = f'scene{n}'
        scene = g.scene(key)
        zone = next(z for z in scene['zones'] if z['dest'] == f'scene{n+1}')
        g.click(*center(zone))
        g.scene(zone['dest'], limit=80)
        g.wait(cpScore=50 * ((n-9) // 2), cpLives=3)
    g.wait(cpState=TRAINED, cpScore=300, cpLives=3, limit=800)
    g.card(6, 'Practice completed')
    g.tap(mouse=(M_LEFT,))
    g.wait(cpState=TITLE)


# Exercise the mine puzzle and back approach with a deterministic route.
# Non-choice encounters use the first legal scoring rectangle.
CHOICES = {'scene186': 'scene158', 'scene158': 'scene159', 'scene163': 'scene164',
           'scene187': 'scene208', 'scene188': 'scene194', 'scene210': 'scene214'}


def pick_zone(name, zones, choices):
    candidates = [z for z in zones if z['kind'] in ('choice', 'hit')]
    if name in choices:
        candidates = [z for z in candidates if z['dest'] == choices[name]]
        if not candidates:
            raise AssertionError(f'No path {name} to {choices[name]}')
    for z in sorted(candidates, key=lambda z: z['first']):
        x, y = center(z)
        for tick in range(z['first'], z['last'] + 1):
            if not any(hit['kind'] == 'hazard' and hit['first'] <= tick <= hit['last']
                       and hit['rect'][0] <= x <= hit['rect'][1]
                       and hit['rect'][2] <= y <= hit['rect'][3] for hit in zones):
                return z, tick
    if candidates:
        raise AssertionError(f'All available choices covered by hazards in {name}')
    return None, None


def follow(g, name, choices):
    """Play a scene using chapter metadata and a real mouse-edge event."""
    scene = g.scene(name)
    chapter = scene['id']
    target, when = pick_zone(name, scene['zones'], choices)
    if not target:
        if 'after_saloon' in scene and g.word('cpCleared') & 2:
            return scene['after_saloon']
        return scene['next']
    if not g.word('cpAmmo'):
        g.tick(mouse=(M_RIGHT,))
        g.tick()
        g.wait(cpAmmo=6, limit=10)
    x, y = center(target)
    # Place the mouse with 7-bit magnitudes. Leave short windows enough time
    # to accept a click in the first one or two pictures of a movie.
    for _ in range(3):
        old_x, old_y = g.position()
        if (x, y) == (old_x, old_y):
            break
        g.tick(delta=tuple(max(-127, min(127, d)) for d in (x - old_x, y - old_y)))
        g.tick()
    g.require(g.position() == (x, y), f'Could not position mouse for {name}')
    for _ in range(6400):
        if g.word('cpClock') >= when:
            break
        g.tick()
        g.require(g.chapter == chapter, f'Left {name} before the input window')
    clock = g.word('cpClock')
    g.require(when <= clock <= target['last'], f'Missed {name} window')
    # Sample the exact image on which each shot is accepted, independently
    # of the converter. Arcade mode keeps the target area free of guides.
    if g.word('cpDifficulty') == 2:
        g.check_picture(chapter, clock, name, limit=1)
    score = g.word('cpScore')
    g.tick(mouse=(M_LEFT,))
    g.tick()
    g.wait(cpScore=score + target['score'], limit=5)
    return target['dest']


def check_campaign(g, arcade=True):
    # Change the town order to test both office versions. The alternate
    # path through the rocks also exercises another set of signposts.
    g.title(mouse=(M_LEFT,))
    g.begin(arcade=arcade)
    choices = CHOICES if arcade else dict(CHOICES, scene187='scene228', scene189='scene200')
    order = [2, 0, 1, 3] if arcade else [1, 0, 3, 2]
    destinations = ['scene45', 'scene67', 'scene114', 'scene122']
    buttons = [(192, 120), (192, 40), (64, 120), (64, 40)] if arcade else [
        (38, 85), (98, 85), (158, 85), (218, 85)]
    name, visited, completed = 'scene24', [], 0
    for _ in range(260):
        if name == '@win':
            break
        if name == '@town' and completed == 15:
            name = 'scene186'
        if name == '@town':
            g.wait(cpState=TOWN, limit=1800)
            mask = g.word('cpCleared')
            g.require(mask == completed, 'Wrong area cleared')
            slot = next(i for i in order if not (mask & (1 << i)))
            name = destinations[slot]
            g.wait(**{'GLOBAL.currentFrame': 1})
            if not arcade:
                g.card(16 + mask, 'Assist town')
            if mask:
                blocked = next(i for i in order if mask & (1 << i))
                g.click(*buttons[blocked])
                g.require(g.word('cpState') == TOWN, 'Reentered a cleared town area')
            g.click(*buttons[slot])
            print(f'  Map {mask:04b}: {name}', file=sys.stderr)
        if name in visited and name not in ('scene114', 'scene115'):
            raise AssertionError(f'Repeated scene {name} after {visited[-5:]}')
        visited.append(name)
        completed |= g.scenes[name].get('clear', 0)
        name = follow(g, name, choices)
        g.require(g.word('cpLives') == 3, f'Lost a life after {visited[-1]}')
    g.require(name == '@win', 'Did not reach the final sequence')
    g.wait(cpState=WIN, limit=4000)
    g.require(g.word('cpCleared') == 15, 'Missing town clearance at victory')
    milestones = {'scene163', 'scene210', 'scen250b', 'scene251', 'scen252a'}
    milestones.add('scene208' if arcade else 'scene228')
    if 'after_saloon' in g.scenes['scene115']:
        if arcade:
            milestones.update(('scene119', 'scene259', 'scene117', 'scene118'))
        else:
            g.require('scene119' not in visited, 'Wrong office scene after winning saloon')
    g.require(milestones <= set(visited), 'Campaign missed a required milestone')
    g.card(4, 'Victory')
    print(f'  {len(visited)} movie scenes, {g.word("cpScore")} points', file=sys.stderr)
    g.tap(mouse=(M_LEFT,))
    g.wait(cpState=TITLE)


TESTS = {
    'pad': ((PAD, 0), check_pad),
    'mouse': ((PAD, MOUSE), check_mouse),
    'scope': ((PAD, SCOPE), check_scope),
    'justifier': ((PAD, JUSTIFIER), check_justifier),
    'practice': ((MOUSE, 0), check_practice),
    'retries': ((PAD, MOUSE), check_retries),
    'campaign': ((MOUSE, 0), check_campaign),
    'assist': ((PAD, MOUSE), lambda g: check_campaign(g, arcade=False)),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path, help='Snes9x libretro shared library')
    parser.add_argument('--folder', type=Path, default=ROOT / 'distribution')
    parser.add_argument('--symbols', type=Path, default=ROOT / 'build/MadDogMcCree.sym')
    parser.add_argument('--only', choices=TESTS)
    args = parser.parse_args()
    symbols = read_symbols(args.symbols)
    for name, (ports, test) in TESTS.items():
        if args.only and name != args.only:
            continue
        game = Console(args.core, args.folder / 'MadDogMcCree.sfc', symbols, ports)
        try:
            game.boot()
            test(game)
            print(f'PASS {name} ({game.tick_count} frames)', file=sys.stderr)
        finally:
            game.close()


if __name__ == '__main__':
    main()
