"""No answer but a rank or a verdict closes the text the reader wrote outside its numbered items."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402

REPORT = 'Two things.\n\n' + '1. bug number 1 in a.py\n'
NOTED = 'P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n'


class NoneSwallowsTest(base.Repository):
    def test_a_none_line_closes_nothing_in_the_merge(self) -> None:
        for line in ('S2 none: an opening line', 'S2 none: the two P1s in it were not run',
                     'S2 none of these could be verified: P1, the resize deletes the original'):
            with self.subTest(line=line):
                root = self.grade_root(self.run_step('rank', str(self.read(REPORT))))
                (root / 'prove' / 'grade.md').write_text(NOTED + line + '\n')
                self.assertNotRegex(base.grade_block.merge(root), r'(?m)^Score: 5/5$')

    def test_a_none_line_stops_the_split(self) -> None:
        root = self.read('Also the resize deletes the original.\n\n' + self.items(7))
        self.run_step('rank', str(root))
        (root / base.read_first.RANKS).write_text(
            ''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 8)) + 'S8 none: an opening line\n')
        self.assertIn('no rank for S8', self.run_step('split', str(root), ok=False))


if __name__ == '__main__':
    unittest.main()
