"""A line that opens `none` and carries a P1 is not an answer of "reports no defect"."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402

REPORT = 'Two things.\n\n' + '1. bug number 1 in a.py\n'
NOTED = 'P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n'


class NoneSwallowsTest(base.Repository):
    def test_the_merge_keeps_a_none_line_that_says_it_could_not_check(self) -> None:
        for line in ('S2 none of these could be verified: P1, the resize deletes the original\n',
                     'S2 none of it was run, so the P1 in it stands\n', 'S2 none: P1, the resize deletes the original\n'):
            with self.subTest(line=line):
                root = self.grade_root(self.run_step('rank', str(self.read(REPORT))))
                (root / 'prove' / 'grade.md').write_text(NOTED + line)
                out = base.grade_block.merge(root)
                self.assertNotRegex(out, r'(?m)^Score: 5/5$', 'a P1 the prover never checked scores 5/5')

    def test_the_split_refuses_a_none_line_that_carries_a_rank(self) -> None:
        ranks = ''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 8))
        root = self.read('Also the resize deletes the original.\n\n' + self.items(7))
        self.run_step('rank', str(root))
        (root / base.read_first.RANKS).write_text(
            ranks + 'S8 none of the numbered items covers it: P1 L9 a.py:3 - the resize deletes the original\n')
        try:
            defects = base.read_first.read_ranks((root / base.read_first.RANKS).read_text(), 8, 8)
        except SystemExit:
            return
        self.assertIn('P1', [d['rank'] for d in defects], 'the P1 line was consumed as `none` and dropped with no word')


if __name__ == '__main__':
    unittest.main()
