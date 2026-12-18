#!/usr/bin/env python3
"""Run the linked input and NMI routines on a 65C816 with scripted ports.

After building a ROM, run with py65 and tmr4/py65816 on PYTHONPATH.
Usage: python tools/check_cp_input.py [build/MadDogMcCree.sfc]

These tests model controller data, missed ticks and asynchronous counter
latches. They cannot verify beam detection on a physical CRT.
"""

from pathlib import Path
import sys

from py65816.devices.mpu65c816 import MPU


A, B, Y, START, SELECT = 0x80, 0x8000, 0x4000, 0x1000, 0x2000
LEFT, RIGHT, UP, DOWN = 0x200, 0x100, 0x800, 0x400
SCOPE, FIRE, CURSOR, TURBO, PAUSE = 0x00ff, 0x8000, 0x4000, 0x2000, 0x1000
NOISE, OFFSCREEN = 0x100, 0x200
M_LEFT, M_RIGHT = 0x40, 0x80


def mouse(x=0, y=0, buttons=0):
    def signed(n):
        assert -127 <= n <= 127
        return n if n >= 0 else 0x80 | -n
    return (0x11 | buttons) << 16 | signed(y) << 8 | signed(x)


def packet(data):
    if data > 0xffff:  # mouse or Justifier
        return data
    return data << 16 | 0xffff


class InputBus:
    def __init__(self, rom_path, pal=False):
        self.sym = {}
        for line in rom_path.with_suffix('.sym').read_text().splitlines():
            if not line or line.startswith(';') or ':' not in line:
                continue
            address, name = line.split()[:2]
            self.sym[name] = int(address.replace(':', ''), 16)

        self.ram = bytearray(1 << 24)
        image = rom_path.read_bytes()
        self.ram[0xc00000:0xc00000 + len(image)] = image
        # Simulate nonzero WRAM on power up.
        self.ram[self.sym['inputBegin']:self.sym['inputEnd']] = (
            b'\x55' * (self.sym['inputEnd'] - self.sym['inputBegin']))
        self.pal = pal
        self.beam = None
        self.cpu = MPU(memory=self)
        self.cpu.mode = 0
        self.cpu.pbr, self.cpu.dbr, self.cpu.dpr = 0xc0, 0x7e, 0
        self.call('core.input.init')
        assert self.word('pointerTop') == (31 if pal else 26)
        assert self.word('inputDevice.mask') == 0xffff
        assert not self.word('GLOBAL.pendingTrigger')
        self.position(128, 80, 0)

    def __getitem__(self, address):
        if address in (0x4016, 0x4017):
            port = address - 0x4016
            assert not self.ram[0x4016] and self.strobes == 1
            self.index[port] -= 1
            assert self.index[port] >= 0
            return 0x1c | ((self.ports[port] >> self.index[port]) & 1)
        if address == 0x213f:
            self.latch, self.beam = self.beam, None
            self.toggle = [0, 0]
            return 0x23 | (0x40 if self.latch else 0) | (0x10 if self.pal else 0)
        if address in (0x213c, 0x213d):
            axis = address - 0x213c
            assert self.latch is not None
            counter = self.latch[axis] + (40 if axis == 0 else 1 + self.word('pointerTop'))
            self.toggle[axis] ^= 1
            return counter & 255 if self.toggle[axis] else 0xfe | ((counter >> 8) & 1)
        return self.ram[address]

    def __setitem__(self, address, value):
        if address == 0x4016 and value & 1:
            self.strobes += 1
            self.index = [32, 32]
        self.ram[address] = value

    def word(self, key):
        return self.cpu.WordAt(self.sym[key])

    def call(self, name):
        cpu = self.cpu
        cpu.pc, cpu.sp, cpu.p = self.sym[name] & 0xffff, 0x1eff, 0
        if name == 'core.nmi.play':
            cpu.stPush(cpu.pbr)
            cpu.stPushWord(0xffff)
            cpu.stPush(cpu.p)
        else:
            cpu.stPushWord(0xfffe)
        for _ in range(3000):
            if cpu.pc == 0xffff:
                assert cpu.sp == 0x1eff
                return
            cpu.step()
        raise AssertionError(f"{name} failed to return, {cpu!r}")

    def tick(self, one=0, two=0, beam=None, consume=True):
        self.ports = packet(one), packet(two)
        self.strobes, self.beam = 0, beam
        self.call('core.nmi.play')
        assert self.strobes == 1 and self.index in ([16, 16], [16, 0], [0, 16], [0, 0])
        assert self.ram[0x4201] & 0x80 and not self.ram[0x4200] & 1
        if consume:
            self.call('core.input.consume')
        return self.word('inputDevice.trigger')

    def position(self, x, y, device):
        actual = tuple(self.word(key) for key in (
            'pointerPixelX', 'pointerPixelY', 'pointerNormX', 'pointerNormY', 'pointerDevice'))
        expected = (x, y, (x*100+127)//255, (y*100+79)//159, device)
        assert actual == expected, (actual, expected)


def check_pad(rom):
    b = InputBus(rom)
    assert b.tick(LEFT | UP | A) == LEFT | UP | A
    b.position(125, 77, 0)
    assert b.tick(LEFT | UP | A) == 0
    b.position(122, 74, 0)
    assert b.tick(0, RIGHT | DOWN | Y) == RIGHT | DOWN | Y
    b.position(123, 75, 0)
    b.tick(START, consume=False)
    b.tick(0, consume=False)
    assert b.tick() == START
    assert not b.tick()
    assert not b.tick(0xffff, 0xffff)
    assert not b.word('scopeDetected')
    print("PASS both pad ports, fine aiming, taps, holds, absent devices")


def check_mouse(rom, port):
    b = InputBus(rom)

    def tick(data, **kwargs):
        return b.tick(data, 0, **kwargs) if port == 1 else b.tick(0, data, **kwargs)

    assert tick(mouse(-127, 127, M_LEFT)) == A
    assert b.word('mouseDetected') == port and not b.word('scopeFired')
    b.position(1, 159, 1)
    assert not tick(mouse(-50, 0, M_LEFT))
    b.position(0, 159, 1)
    assert tick(mouse(127, -127, M_RIGHT)) == B
    b.position(127, 32, 1)
    assert not tick(mouse(127, -127))
    b.position(254, 0, 1)
    assert not tick(mouse() | 0x8080)  # negative zero
    b.position(254, 0, 1)
    assert tick(mouse(12, 0, M_LEFT | M_RIGHT)) == START
    b.position(255, 0, 1)
    assert not tick(mouse(buttons=M_LEFT))
    assert not tick(mouse())
    tick(mouse(-50, 10, M_LEFT), consume=False)
    tick(mouse(40, 20), consume=False)
    assert tick(mouse()) == A
    b.position(205, 10, 1)
    assert not tick(mouse())
    b.position(245, 30, 1)
    assert b.tick(0, A) == A
    b.position(245, 30, 0)
    assert not b.word('mouseDetected')
    print(f"PASS mouse port {port}, signed motion, clamping, chords and queued click")


def check_scope(rom, pal):
    b = InputBus(rom, pal)
    assert b.tick(0, SCOPE | CURSOR, (0, 0)) == 0
    b.position(0, 0, 2)
    assert b.word('scopeDetected') and not b.word('scopeFired')
    assert b.tick(0, SCOPE | FIRE, (255, 159)) == A
    b.position(255, 159, 2)
    assert b.word('scopeFired')
    assert not b.tick(0, SCOPE | FIRE, (0, 0))
    assert not b.word('scopeFired')
    assert b.tick(0, SCOPE | PAUSE) == START
    for point in ((100, -1), (100, 160), (-1, 80), (256, 80)):
        assert b.tick(0, SCOPE | FIRE, point) == B
        assert not b.tick(0, SCOPE)
    assert b.tick(0, SCOPE | FIRE | OFFSCREEN) == B
    assert not b.tick(0, SCOPE)
    assert not b.tick(0, SCOPE | FIRE)
    assert not b.tick(0, SCOPE | NOISE, (50, 40))
    assert not b.tick(0, SCOPE, (100, 0))
    assert not b.tick(0, SCOPE | FIRE | NOISE, (50, 40))
    assert not b.tick(0, SCOPE | FIRE)
    assert b.tick(0, SCOPE, (200, 100)) == A
    b.position(200, 100, 2)
    # A missing beam must never cause an A press at the previous aim.
    assert not b.tick(0, SCOPE | FIRE)
    assert [b.tick(0, SCOPE) for _ in range(6)] == [0, 0, 0, 0, B, 0]
    assert b.tick(SELECT, SCOPE | FIRE, (133, 77)) == SELECT
    assert b.word('scopeCalibrating') and not b.word('scopeFired')
    b.position(128, 80, 2)
    assert not b.tick(SELECT, SCOPE)
    assert not b.tick(SELECT, SCOPE | FIRE, (19, -3))
    b.position(128, 80, 2)
    assert not b.tick(0, SCOPE)
    assert not b.word('scopeCalibrating')
    assert b.tick(0, SCOPE | FIRE, (115, 30)) == A
    b.position(110, 33, 2)
    # Pad and mouse remain usable with an idle receiver, even when
    # unrelated counter values happen to be present.
    b.tick(UP, SCOPE, (100, 60))
    b.position(110, 30, 0)
    b.tick(mouse(5, 3), SCOPE)
    b.position(115, 33, 1)
    presses = [b.tick(0, SCOPE | FIRE | TURBO, (85, 67)) for _ in range(13)]
    assert presses == [A] + [0]*5 + [A] + [0]*5 + [A]
    print(f"PASS {'PAL' if pal else 'NTSC'} Scope trigger, cursor, late latch, offscreen, pause, calibration and turbo")



def check_justifier(rom, pal):
    b = InputBus(rom, pal)
    ident, blue, fire, start, pink = 0x000e5500, 8, 0x80, 0x20, 0x50

    # Both halves of the signature and the three reserved bits must match.
    for bad in (ident ^ 0x100, ident | 1, ident | 2, ident | 4, 0x000effff):
        assert not b.tick(0, bad | blue | fire | start, (3, 7))
        assert not b.word('justifierDetected') and b.index == [16, 0]
    assert not b.tick(ident | fire, 0)
    assert b.index == [16, 16] and not b.word('justifierDetected')
    assert not b.tick(0, ident | pink, (209, 77))
    assert b.word('justifierDetected') and not b.word('scopeDetected')
    b.position(128, 80, 0)
    assert not b.tick(0, ident | blue | pink, (255, 159))
    b.position(255, 159, 3)
    assert b.tick(0, ident | start) == START
    assert not b.tick(0, ident | blue | start, (0, 0))
    b.position(0, 0, 3)

    # One-frame trigger on either phase. Ignore even a valid latch from
    # before the trigger and any subsequent beam from the second gun.
    assert not b.tick(0, ident | fire, (12, 13))
    assert b.tick(0, ident | blue, (211, 83)) == A
    assert b.word('justifierFired') and not b.word('scopeFired')
    b.position(211, 83, 3)
    assert not b.tick(0, ident)
    assert not b.tick(0, ident | blue | fire, (211, 83))
    assert not b.tick(0, ident | fire, (17, 23))
    assert b.tick(0, ident | blue | fire, (28, 111)) == A
    b.position(28, 111, 3)
    for phase in (0, blue, 0, blue):
        assert not b.tick(0, ident | phase | fire, (255, 3))
        assert not b.word('justifierFired')
    assert not b.tick(0, ident)

    for off in (None, (10, -1), (10, 160), (-1, 60), (256, 60)):
        assert not b.tick(0, ident | blue | fire, (210, 96))
        assert not b.tick(0, ident, (70, 70))
        assert b.tick(0, ident | blue, off) == B
        assert not b.tick(0, ident)

    # Select is sampled on the edge, even if released before the blue field.
    assert b.tick(SELECT, ident | blue | fire, (12, 91)) == SELECT
    assert b.word('scopeCalibrating')
    assert not b.tick(0, ident)
    assert not b.tick(0, ident | blue, (133, 77))
    b.position(128, 80, 3)
    assert b.tick(SELECT, ident | fire) == SELECT
    assert not b.tick(0, ident | blue)  # calibration miss does not reload
    b.tick(0, ident | fire, consume=False)
    b.tick(0, ident | blue, (115, 30), consume=False)
    b.tick(0, ident, consume=False)
    assert b.tick(0, ident | blue, (213, 32)) == A
    b.position(110, 33, 3)
    assert not b.tick(0, ident)
    b.position(208, 35, 3)

    # A port 1 mouse and a port 2 gun can each need all 32 clocks.
    assert b.tick(mouse(4, 1, M_LEFT), ident | blue, (17, 20)) == A
    assert b.index == [0, 0]
    b.position(212, 36, 1)
    assert not b.tick(mouse(), ident)
    assert b.tick(UP, ident | blue, (17, 20)) == UP
    b.position(212, 33, 0)

    # A changed peripheral cancels the queued shot and its calibration.
    assert not b.tick(0, ident | fire)
    assert not b.tick(0, SCOPE | CURSOR, (90, 70))
    b.position(90, 70, 2)
    assert b.word('scopeDetected') and not b.word('justifierDetected')
    assert not b.tick(0, SCOPE | FIRE)
    assert not b.tick(0, ident | blue, (75, 39))
    b.position(75, 39, 3)
    print(f"PASS {'PAL' if pal else 'NTSC'} Justifier signature, aim, trigger phases, reload, Start, calibration, coexistence")


if __name__ == '__main__':
    rom = Path(sys.argv[1] if len(sys.argv) > 1 else 'build/MadDogMcCree.sfc')
    check_pad(rom)
    for port in (1, 2):
        check_mouse(rom, port)
    for pal in (False, True):
        check_scope(rom, pal)
        check_justifier(rom, pal)
