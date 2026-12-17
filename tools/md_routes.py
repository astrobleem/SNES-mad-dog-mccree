"""Translate the supplied DOS script into a deterministic SNES campaign.

The DOS program dispatches named callbacks such as BANK, FINSALOON and
PICKSIGN. The SNES keeps four town completion bits and follows explicit
links for those callbacks. The movie index, shot timing, rectangles and
point values come from the user's disc.
"""
from __future__ import annotations

from md_scenes import parse


def _movie(n):
    return f'scene{n}' if isinstance(n, int) else n


# Timeouts and automatic cuts where DOS would consult a callback. Unchanged
# clips follow their NEXT lines. DIED callbacks charge a life on expiry.
_CUTS = {
    # End attract playback instead of looping indefinitely.
    'credits': '@title', 260: '@title',
    # Six fixed bottles, retry the same bottle after a timeout.
    7: 11, 11: 11, 12: 13, 13: 13, 14: 15, 15: 15, 16: 17, 17: 17,
    18: 19, 19: 19, 20: 21, 21: 21, 22: '@practice',
    # Town. Let the woman at the bank pass. Finish each of three other
    # locations with one of the filmed two-part quick draws.
    26: '@town', 27: '@die', 61: 65, 62: '@die', 66: 48, 48: '@town',
    74: 107, 75: 107, 111: '@town',
    # When the sheriff is still locked up he directs you to the saloon.
    # PICSALOON below takes the rescue branch if you already have the keys.
    121: 109, 117: 67, 113: '@town',
    147: 108, 128: '@town',
    # The prospector gives the lantern clue; the next clip names shaft #1.
    # The 164 map shows the lower left branch, reached by two left turns.
    160: 257, 163: '@die', 164: 170,
    # Three optional thrown-bottle shots. Keep the prospector's response
    # consistent with the preceding hit or miss.
    170: 177, 172: 173, 173: 175, 177: 178, 175: 181, 178: 181,
    176: 181, 181: 179, 179: 185, 180: 185, 185: 187,
    # The wrong trail leads to additional ambushes among the rocks.
    186: 186, 187: 187, 188: 188, 189: 189, 190: 190, 210: 210,
    209: 188, 199: 210, 242: 189, 249: 190, 207: 210,
    # Hideout, hostages and hotel. In particular scene81 NEXT is the same
    # film as its hit, although its timed gunman must be shot to proceed.
    225: '@die', 76: 77, 81: '@die', 106: 'scen250i',
    'scen252a': '@win',
}

# A separate miss movie must retry an interactive shot, never the miss movie.
_RETRY = {
    27: 'scene24a', 62: 61, 'scen110a': 110, 'scen112a': 112, 'scen126a': 126,
    256: 158, 257: 160, 163: 160, 192: 189, 193: 190, 211: 210, 213: 219,
    225: 224, 'scen250b': 'scen250a',
}
_CLEAR = {48: 1, 111: 2, 113: 4, 128: 8}

# Preserve the DOS target locations for every sign. Targets point at scene1
# in the source when a callback supplies the real destination.
_SIGNS = {
    'scene186': {'newscene': 187, 'minesign': 160, 'prospsign': 158},
    'scene187': {'shotleft': 208, 'shotright': 228},
    'scene188': {'shotleft': 194, 'shotright': 243},
    'scene189': {'shotleft': 200, 'shotright': 192},
    'scene190': {'shotleft': 200, 'shotright': 193},
    'scene210': {'hiderear': 214, 'hidefront': 211},
}


def _target(first, last, rect, dest, kind='hit', score=0):
    return dict(first=first, last=last, rect=rect.pixels(), dest=_movie(dest),
                kind=kind, score=score)


def _zones(script, name, count):
    start = script.scenes[name].start
    signs = _SIGNS.get(name)
    for a, b, r in script.targets(name):
        if name == 'scene99' and a == 1153:
            a = 11153  # Missing leading 1 on the disc.
        first = max(0, (a - start) // 3)
        last = min(count - 1, (b - start) // 3)
        if first > last:
            raise ValueError(f'Target outside movie {name} at {a}..{b}')
        if signs:
            dest = signs[r.action]
            kind = 'hazard' if dest in (192, 193, 211) else 'choice'
            yield _target(first, last, r, dest, kind)
        elif r.action == 'skull':
            yield _target(first, last, r, name, 'bonus', 50)
        elif r.action in ('killman', 'killwoman'):
            dest = '@die' if r.dest == 'scene28' else r.dest
            yield _target(first, last, r, dest, 'hazard')
        elif r.action == 'newscene' and r.dest != 'scene1':
            if r.dest in ('scene225', 'scene256'):
                yield _target(first, last, r, r.dest, 'hazard')
            else:
                score = 50 if name in ('scene170', 'scene175', 'scene178', 'scene179') else r.points
                yield _target(first, last, r, r.dest, 'hit', score)
        # MENUSELECT uses completion bits in the runtime. The mine has two
        # phases below. Ignore the unused scene1 fallback rectangles.


def _mine(script, scenes, counts):
    # scene160 ends with exactly the same view as the start of scene163.
    # Use these two stills for the two shots, keeping the actual explosion
    # movie for a wrong answer. No still image or duplicate media is needed.
    parts = [(a, b, r) for a, b, r in script.targets('scene163')
             if r.action.startswith('mine')]
    for name, correct, dest in [('scene160', 'minelantern', 163), ('scene163', 'mineitem1', 164)]:
        row = scenes[name]
        if name == 'scene160':
            row.update(hold=counts[name] - 1, delay=50)
        for a, b, r in parts:
            if name == 'scene160':
                first, last = max(0, row['hold'] - 10), row['hold']
            else:
                first = max(0, (a - script.scenes[name].start) // 3)
                last = min(counts[name] - 1, (b - script.scenes[name].start) // 3)
            good = r.action == correct
            row['zones'].append(_target(first, last, r, dest if good else 257,
                                        'hit' if good else 'hazard', 100 if good else 0))


def routes(scn_bytes, counts):
    """Return one record per MM movie; times are inclusive 10 Hz picture indices."""
    script = parse(scn_bytes)
    if set(counts) != set(script.scenes):
        raise ValueError(f'Script/movie mismatch: {sorted(set(counts) ^ set(script.scenes))}')
    scenes = {}
    for name, s in script.scenes.items():
        count = counts[name]
        if count < 1:
            raise ValueError(f'Empty movie {name}')
        dest = '@die' if s.get('nxtscn') == 'died' else s.get('next', '@title')
        if dest == 'scene28':
            dest = '@town'
        row = scenes[name] = dict(next=dest, zones=list(_zones(script, name, count)))
        if s.get('nxtscn') == 'picsaloon':
            row.update(next='scene119', after_saloon=dest)
        if s.get('insop') in ('pause', 'spause'):
            # Pause times are absolute 30 Hz frames. DATA durations are
            # 60 Hz ticks. Keep the held picture inside its shooting window.
            tick = int(s.fields['insop'][1])
            row['hold'] = min(count - 1, max(0, (tick - s.start) // 3))
            row['delay'] = max(1, (int(s.get('data')) + 3) // 6)
        if not any(z['kind'] != 'bonus' for z in row['zones']) and s.get('nxtscn') != 'drawgun':
            row['skip'] = True

    for n, dest in _CUTS.items():
        scenes[_movie(n)]['next'] = _movie(dest)
    for n, dest in _RETRY.items():
        scenes[_movie(n)]['retry'] = _movie(dest)
    for n, mask in _CLEAR.items():
        scenes[_movie(n)]['clear'] = mask

    _mine(script, scenes, counts)
    for name, row in scenes.items():
        # Priority matters where the innocent at the bank has just cleared
        # the gunman and their rectangles overlap for a fraction of a second.
        row['zones'].sort(key=lambda z: {'hit': 0, 'choice': 0, 'hazard': 1, 'bonus': 2}[z['kind']])
        hits = [z for z in row['zones'] if z['kind'] == 'hit']
        if hits:
            row.pop('skip', None)
        if hits and row['next'] == '@die':
            # Some quick draws start in the preceding film. Give each
            # gunman at least 0.8 seconds, without moving the hit rectangle
            # onto a frame where that gunman is no longer visible.
            active = {i for z in hits for i in range(z['first'], z['last'] + 1)}
            if len(active) + row.get('delay', 0) < 8:
                row.setdefault('hold', max(active))
                row['delay'] = 8 - len(active)
    return scenes
