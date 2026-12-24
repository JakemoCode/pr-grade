#!/usr/bin/env python3
"""A grade whose provers were just handed their copies must not be swept as idle by the next make."""
from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class HandedOutSweepTest(base.Repository):
    def test_copies_just_made_keep_their_root(self) -> None:
        root = self.read(self.items(1))
        old = time.time() - 30 * 24 * 3600
        for path in [self.outside.parent, *self.outside.parent.rglob('*')]:
            os.utime(path, (old, old), follow_symlinks=False)
        grade = self.grade_root(self.run_step('rank', str(root)))
        self.assertTrue((grade / 'prove' / 'repo').is_dir())
        self.read(self.items(1))  # another grade of this repository starts while the prover runs
        self.assertTrue((grade / 'prove' / 'repo').is_dir(), 'the next make swept the running prover\'s copy')

    def test_a_grade_waiting_for_its_ranker_keeps_its_roots(self) -> None:
        root = self.read(self.items(9))
        old = time.time() - 30 * 24 * 3600
        for top in (root, self.outside.parent):
            for path in [top, *top.rglob('*')]:
                os.utime(path, (old, old), follow_symlinks=False)
        grade_root = self.outside.parent
        self.assertIn('split:', self.run_step('rank', str(root)))
        self.read(self.items(1))  # another grade of this repository starts while the ranker runs
        self.assertTrue((root / 'read.json').is_file() and (grade_root / 'outside-input' / 'grade.md').is_file())


if __name__ == '__main__':
    unittest.main()
