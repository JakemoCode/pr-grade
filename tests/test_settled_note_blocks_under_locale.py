#!/usr/bin/env python3
"""A settled side note with a character outside ASCII must stay settled whatever the locale's encoding is."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402

REPORT = ('Score: 5/5\nVerified and clear:\nL17 (walked the id to 1 sink)\nCould not verify: none\nOutside my lenses:\n'
          '- L9, a.py:3: the total is read before it is written \u2014 it stays stale\n')
SETTLED = 'P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\nS2 noted: P3 (cleanup), a.py:2\n'


class LocaleNoteTest(base.Repository):
    def test_a_settled_note_stays_settled_under_a_latin_1_locale(self) -> None:
        env = {**os.environ, 'LC_ALL': 'en_US.ISO8859-1', 'PYTHONUTF8': '0'}
        root = self.read(self.items(1))
        (self.outside / 'grade.md').write_text(REPORT, encoding='utf-8')
        done = subprocess.run([sys.executable, str(base.SCRIPTS / 'read_first.py'), 'rank', str(root)], cwd=self.root,
                              capture_output=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        grade = self.grade_root(done.stdout.decode('utf-8', 'replace'))
        (grade / 'prove' / 'grade.md').write_text(SETTLED)
        merged = subprocess.run([sys.executable, str(base.SCRIPTS / 'grade_block.py'), 'merge', str(grade)],
                                cwd=self.root, capture_output=True, env=env)
        out = merged.stdout.decode('latin-1')
        self.assertEqual(merged.returncode, 0, merged.stderr)
        self.assertRegex(out, r'(?m)^Score: 5/5$', 'a note settled as P3 blocks under this locale:\n'
                         + out[out.index('## Grade'):])


if __name__ == '__main__':
    unittest.main()
