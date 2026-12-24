#!/usr/bin/env python3
"""A rank step killed while it records what it ranked must still be runnable again."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class KilledStateWriteTest(base.Repository):
    def test_a_rank_killed_while_it_records_what_it_ranked_can_be_run_again(self) -> None:
        root = self.read(self.items(1))
        # The rank step ends between the open that empties read.json and the write that fills it, with no handler run.
        code = ('import os, sys; sys.path.insert(0, sys.argv[1]); import read_first; from pathlib import Path\n'
                'real = Path.write_text\n'
                'def cut(self, text, *a, **k):\n'
                '    if not self.name.startswith(read_first.STATE):\n'
                '        return real(self, text, *a, **k)\n'
                '    open(self, "w").close()\n'
                '    os._exit(9)\n'
                'Path.write_text = cut\n'
                'read_first.rank(Path(sys.argv[2]))')
        killed = subprocess.run([sys.executable, '-c', code, str(base.SCRIPTS), str(root)], cwd=self.root, capture_output=True)
        self.assertEqual(killed.returncode, 9, killed.stderr)
        self.grade_root(self.run_step('rank', str(root)))


if __name__ == '__main__':
    unittest.main()
