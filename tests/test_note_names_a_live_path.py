#!/usr/bin/env python3
"""A side note handed to a prover must not name a file under the root the hand-out deletes."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class NotePathTest(base.Repository):
    def test_a_path_in_a_note_still_exists_for_its_prover(self) -> None:
        root = self.read(self.items(1))
        (self.outside / 'grade.md').write_text(
            'Score: 5/5\nVerified and clear:\nL17 (walked the id to 1 sink)\nCould not verify: none\nOutside my lenses:\n'
            f'- L9, {self.outside}/repo/a.py:3: the total is read before it is written\n')
        grade = self.grade_root(self.run_step('rank', str(root)))
        named = re.search(r'(\S+/repo/a\.py):3: the total', (grade / 'prove' / 'prompt.md').read_text())[1]
        self.assertTrue(Path(named).is_file(), f'the prover is handed a file that is gone: {named}')


if __name__ == '__main__':
    unittest.main()
