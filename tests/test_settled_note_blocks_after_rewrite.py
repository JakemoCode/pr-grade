#!/usr/bin/env python3
"""A side note a prover settled must stay settled when the outside-input grader rewrites its report to account for L17."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402
from test_read_first import grade_block  # noqa: E402

# The grader's first report leaves L17 unaccounted, so `rank` asks for it again before anything is ranked.
FIRST = ('Score: 5/5\nVerified and clear:\nCould not verify: none\nOutside my lenses:\n'
         '- L9, a.py:3: the total is read before it is written\n')
# Asked, it writes the report again: the same note, with backticks round one word.
SECOND = ('Score: 5/5\nVerified and clear:\nL17 (walked the id to 1 sink)\nCould not verify: none\nOutside my lenses:\n'
          '- L9, a.py:3: `total` is read before it is written\n')
SETTLED = 'P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\nS2 noted: P3 (cleanup), a.py:2\n'


class SettledNoteTest(base.Repository):
    def test_a_settled_note_stays_settled_when_the_report_is_rewritten(self) -> None:
        root = self.read(self.items(1))
        (self.outside / 'grade.md').write_text(FIRST)
        self.assertIn('L17', self.run_step('rank', str(root), ok=False))
        (self.outside / 'grade.md').write_text(SECOND)
        grade = self.grade_root(self.run_step('rank', str(root)))
        (grade / 'prove' / 'grade.md').write_text(SETTLED)
        # Whatever the wording of a ranked note becomes, its verdict stands.
        (grade / 'outside-input' / 'grade.md').write_text(SECOND.replace('is read', 'gets read'))
        out = grade_block.merge(grade)
        self.assertRegex(out, r'(?m)^Score: 5/5$', 'a note ranked and settled as P3 blocks again:\n'
                         + out[out.index('## Grade'):])


if __name__ == '__main__':
    unittest.main()
