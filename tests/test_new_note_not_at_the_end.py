#!/usr/bin/env python3
"""A side note added after the ranking must hold the score wherever in the list it was written."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402
from test_read_first import grade_block  # noqa: E402

LENS = 'Score: 5/5\nVerified and clear:\nL17 (walked the id to 1 sink)\nCould not verify: none\nOutside my lenses:\n'
RANKED = '- L11, P3, a.py:3: the total is computed twice\n'
ADDED = '- L9, P1, c.py:5: the row is deleted twice\n'
SETTLED = 'P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\nS2 noted: P3 (cleanup), a.py:2\n'


class NewNoteTest(base.Repository):
    def merged(self, later: str) -> str:
        root = self.read(self.items(1))
        (self.outside / 'grade.md').write_text(LENS + RANKED)
        grade = self.grade_root(self.run_step('rank', str(root)))
        (grade / 'prove' / 'grade.md').write_text(SETTLED)
        (grade / 'outside-input' / 'grade.md').write_text(LENS + later)
        return grade_block.merge(grade)

    def test_a_new_p1_written_above_the_ranked_note_holds_the_score(self) -> None:
        out = self.merged(ADDED + RANKED)
        self.assertNotRegex(out, r'(?m)^Score: 5/5$', 'the P1 rank never saw is dropped:\n' + out[out.index('## Grade'):])
        self.assertIn('outside-input changed its report', out)

    def test_a_new_p1_written_in_place_of_the_ranked_note_holds_the_score(self) -> None:
        out = self.merged(ADDED)
        self.assertNotRegex(out, r'(?m)^Score: 5/5$', 'the P1 rank never saw is dropped:\n' + out[out.index('## Grade'):])
        self.assertNotIn('Blocking: nothing', out)


if __name__ == '__main__':
    unittest.main()
