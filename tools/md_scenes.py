"""Read the DOS MADDOG.SCN scene table and its linked shooting zones.

Keep laserdisc times and VGA coordinates intact until a zone is attached to
a particular MM movie. Several movies share a zone or start partway into it.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Rectangle:
    x0: int
    y0: int
    x1: int
    y1: int
    dest: str
    points: int
    action: str
    argument: int

    def pixels(self):
        # DOS shows the 256 x 160 picture at (56,8). Both edges are inclusive.
        return [self.x0 - 56, self.x1 - 56, self.y0 - 8, self.y1 - 8]


@dataclass
class Block:
    start: int
    end: int
    fields: dict[str, tuple[str, ...]] = field(default_factory=dict)
    rects: list[Rectangle] = field(default_factory=list)

    def get(self, op, fallback=None):
        """Return the first argument of a directive, if present."""
        return self.fields.get(op, (fallback,))[0]


@dataclass
class Script:
    start: str
    scenes: dict[str, Block] = field(default_factory=dict)
    zones: dict[str, Block] = field(default_factory=dict)

    def targets(self, scene):
        name = self.scenes[scene].get('zones')
        seen = set()
        while name:
            if name in seen or name not in self.zones:
                raise ValueError(f'Invalid zone chain at {scene} / {name}')
            seen.add(name)
            zone = self.zones[name]
            for rect in zone.rects:
                yield zone.start, zone.end, rect
            name = zone.get('next')


def parse(scn_bytes):
    """Parse the original ASCII script, accepting DOS line ends and EOF."""
    script = Script('')
    block = None
    done = False
    for line_no, line in enumerate(scn_bytes.decode('ascii').rstrip('\x1a').splitlines(), 1):
        if not line.strip():
            continue
        op, *args = line.lower().split()
        try:
            if op == 'start' and not script.start:
                script.start, = args
            elif op in ('scene', 'zone') and block is None:
                name, start, end = args
                table = script.scenes if op == 'scene' else script.zones
                if name in table or int(start) > int(end):
                    raise ValueError(f'Invalid or duplicate {op} {name}')
                block = table[name] = Block(int(start), int(end))
            elif op == 'end' and block is None:
                done = True
                break
            elif block is None:
                raise ValueError('Expected SCENE or ZONE')
            elif op == ';':
                block = None
            elif op == 'rect':
                x, y, right, bottom, dest, points, action, arg = args
                rect = Rectangle(int(x), int(y), int(right), int(bottom),
                                 dest, int(points), action, int(arg))
                if not (56 <= rect.x0 <= rect.x1 <= 311 and 8 <= rect.y0 <= rect.y1 <= 167):
                    raise ValueError('Target outside movie')
                block.rects.append(rect)
            elif not args or op in block.fields:
                raise ValueError(f'Bad or duplicate directive {op}')
            else:
                block.fields[op] = tuple(args)
        except ValueError as exc:
            raise ValueError(f'MADDOG.SCN line {line_no} ({line.strip()}): {exc}') from exc
    if not done or script.start not in script.scenes:
        raise ValueError('Incomplete MADDOG.SCN')
    return script
