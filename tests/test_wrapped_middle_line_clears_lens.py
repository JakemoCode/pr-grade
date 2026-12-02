import json
import tempfile
import unittest
from pathlib import Path

from test_grade_block import HEAD, LENSES, floor, grade_block, report


class WrappedMiddleLineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'grade.json').write_text(json.dumps(
            {'mode': 'fan-out', 'head': HEAD, 'lenses': LENSES, 'groups': {'timing': ['L1', 'L2'], 'reach': ['L3']}}))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, group: str, text: str) -> None:
        (self.root / group).mkdir(exist_ok=True)
        (self.root / group / 'grade.md').write_text(text)

    def test_a_lens_named_only_on_the_middle_line_of_a_wrapped_note_stays_unaccounted(self) -> None:
        for indent in ('', '  '):
            with self.subTest(indent=repr(indent)):
                self.write('timing', report('5/5', '\nL2 (raced two writers at line 40, both lost)\n'
                                                   f'L2 (also walked the callers named in\n{indent}L1\n{indent}and none is stale)'))
                self.write('reach', report('5/5', 'L3'))
                merged = grade_block.merge(self.root)
                self.assertIn('L1  unaccounted: ask timing which', merged)
                self.assertEqual(floor(grade_block.parse(merged)), '2/5')


if __name__ == '__main__':
    unittest.main()
