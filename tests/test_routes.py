"""Run with MADDOG_DISC pointing at the PC CD ZIP, disc image or files folder."""
import itertools
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from md_compile import compile_game
from md_index import read_file
from md_scenes import parse


TOWN = {1: 'scene45', 2: 'scene67', 4: 'scene114', 8: 'scene122'}


@unittest.skipUnless(os.getenv('MADDOG_DISC'), 'Set MADDOG_DISC to the PC disc or files folder')
class Campaign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        disc = os.environ['MADDOG_DISC']
        cls.script = parse(read_file(disc, 'MADDOG.SCN'))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            compile_game(disc, folder)
            cls.rows = json.loads((folder / 'campaign.json').read_text())['scenes']
            cls.records = (folder / 'md-records.bin').read_bytes()

    def play(self, name, end, *, cleared=0, choices=None):
        """Take the first safe hit, let civilians pass and follow specified signs."""
        choices = choices or {}
        path = []
        while name != end:
            self.assertIn(name, self.rows, path)
            self.assertNotIn(name, path, 'Route looped before reaching ' + end)
            path.append(name)
            row = self.rows[name]
            safe = [z['dest'] for z in row['zones'] if z['kind'] in ('hit', 'choice')]
            if name in choices:
                self.assertIn(choices[name], safe, name)
                name = choices[name]
            elif safe:
                name = safe[0]
            elif cleared & 2 and 'after_saloon' in row:
                name = row['after_saloon']
            else:
                name = row['next']
        return path

    def test_disc_script_and_compiled_dispatch(self):
        self.assertEqual(len(self.script.scenes), 272)
        self.assertEqual(len(self.script.zones), 266)
        self.assertEqual(set(self.rows), set(self.script.scenes))
        self.assertEqual(struct.unpack_from('<HH', self.records, 48),
                         (self.rows['scene115']['id'], self.rows['scene118']['id']))
        for name, row in self.rows.items():
            if 'hold' in row and any(z['kind'] in ('hit', 'choice') for z in row['zones']):
                self.assertTrue(any(z['first'] <= row['hold'] <= z['last']
                                    for z in row['zones'] if z['kind'] in ('hit', 'choice')), name)
        self.assertEqual(self.rows['scene11']['zones'][0]['rect'], [49, 64, 23, 52])
        self.assertEqual(self.rows['scene24a']['zones'][0]['first'], 33)
        self.assertEqual(self.rows['scene99']['zones'][0]['first'], 2)

    def test_all_town_orders(self):
        self.assertEqual(self.play('scene24', '@town'), ['scene24', 'scene24a', 'scene25', 'scene26'])
        for order in itertools.permutations(TOWN):
            with self.subTest(order=order):
                cleared = 0
                for bit in order:
                    if cleared & bit:
                        continue
                    path = self.play(TOWN[bit], '@town', cleared=cleared)
                    if bit == 4 and not cleared & 2:
                        self.assertIn('scene259', path)
                        self.assertEqual(self.rows[path[-1]]['clear'], 2)
                        cleared |= 2
                        path = self.play(TOWN[bit], '@town', cleared=cleared)
                    if bit == 4:
                        self.assertIn('scene116', path)
                    self.assertFalse(any(self.rows[n].get('clear') for n in path[:-1]))
                    self.assertEqual(self.rows[path[-1]]['clear'], bit)
                    cleared |= bit
                self.assertEqual(cleared, 15)

    def test_practice_timeouts(self):
        path = self.play('scene7', '@practice')
        self.assertEqual(path, ['scene7'] + [f'scene{i}' for i in range(11, 23)])
        for name in path[1::2]:
            self.assertEqual(self.rows[name]['next'], name)
            self.assertGreaterEqual(self.rows[name]['delay'], 30)

    def test_clues_detours_and_victory(self):
        for sign in ('scene158', 'scene160', 'scene187'):
            for fork in ('scene208', 'scene228'):
                for turn in ('scene194', 'scene243'):
                    with self.subTest(sign=sign, fork=fork, turn=turn):
                        path = self.play('scene186', '@win', choices={
                            'scene186': sign, 'scene187': fork, 'scene188': turn,
                            'scene189': 'scene200', 'scene190': 'scene200', 'scene210': 'scene214',
                        })
                        if sign != 'scene187':
                            i = path.index('scene160')
                            self.assertEqual(path[i:i+3], ['scene160', 'scene163', 'scene164'])
                        self.assertIn('scene224', path)
                        self.assertEqual(path[-4:], ['scen250b', 'scene251', 'scene252', 'scen252a'])
        self.assertEqual(self.rows['scene160']['zones'][0]['rect'], [195, 210, 75, 91])
        self.assertEqual(self.rows['scene163']['zones'][0]['rect'], [98, 118, 37, 52])

    def test_no_death_retries_into_another_automatic_death(self):
        pending = [*TOWN.values(), 'scene24', 'scene186', 'scene7']
        seen = set()
        while pending:
            name = pending.pop()
            if name in seen or name.startswith('@'):
                continue
            seen.add(name)
            row = self.rows[name]
            edges = [row['next']] + [z['dest'] for z in row['zones']]
            if 'after_saloon' in row:
                edges.append(row['after_saloon'])
            pending.extend(edges)
            if '@die' in edges:
                retry = row.get('retry', name)
                checkpoint = self.rows[retry]
                self.assertTrue(checkpoint['next'] != '@die' or
                                any(z['kind'] == 'hit' for z in checkpoint['zones']), name)
        self.assertTrue({'scene62', 'scene225', 'scene256', 'scene257', 'scene211'} <= seen)


if __name__ == '__main__':
    unittest.main()
