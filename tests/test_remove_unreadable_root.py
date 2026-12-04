#!/usr/bin/env python3
"""`proof_dir.py remove` refuses a root it cannot read and still removes the others on its line.

    python3 -m unittest tests.test_remove_unreadable_root
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / 'skills/pr-grade/scripts/proof_dir.py'


@unittest.skipIf(not hasattr(os, 'geteuid') or os.geteuid() == 0, 'mode 000 does not stop this user')
class UnreadableRootTest(unittest.TestCase):
    def test_a_root_under_an_unreadable_parent_is_refused_and_the_next_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as held:
            base = Path(held).resolve()
            locked, live = base / 'locked', base / 'pr-grade-proof-live1234'
            locked.mkdir()
            live.mkdir()
            (live / '.pr-grade-proof').write_text('repo\nsha\n')
            hidden = locked / 'pr-grade-proof-hide1234'
            locked.chmod(0)
            try:
                run = subprocess.run([sys.executable, str(SCRIPT), 'remove', str(hidden), str(live)],
                                     capture_output=True, text=True)
            finally:
                locked.chmod(0o700)
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertNotIn('Traceback', run.stderr)
            self.assertIn(str(hidden), run.stderr)
            self.assertEqual(run.stdout, f'removed: {live}\n')
            self.assertFalse(live.exists())


if __name__ == '__main__':
    unittest.main()
