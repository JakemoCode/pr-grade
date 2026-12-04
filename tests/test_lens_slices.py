#!/usr/bin/env python3
"""lens_slices.py imports from an outside script that has modules of its own under the plugin's names.

    python3 -m unittest tests.test_lens_slices
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'
CALLER = '''
import sys
sys.path[:0] = sys.argv[1:]
import grade_mode
before = set(sys.modules)
import lens_slices
text = '## Lenses\\n\\n### L1. One\\n\\n```sh\\n# no heading\\n```\\n\\n### L2. Two\\n'
pieces = lens_slices.lens_pieces(text)
assert [lens for lens, _ in pieces] == [None, 'L1', 'L2'], pieces
assert lens_slices.every_lens_found(text, pieces)
assert [level for _, level, _ in lens_slices.headings(text)] == [2, 3, 3]
loaded = [name for name in set(sys.modules) - before
          if str(getattr(sys.modules[name], '__file__', None)).startswith(sys.argv[2])]
assert loaded == ['lens_slices'], loaded
assert grade_mode.MINE
'''


class OutsideImportTest(unittest.TestCase):
    def test_the_slicer_loads_nothing_else_of_the_plugin(self) -> None:
        with tempfile.TemporaryDirectory() as theirs:
            (Path(theirs) / 'grade_mode.py').write_text('MINE = True\n')
            run = subprocess.run([sys.executable, '-c', CALLER, theirs, str(SCRIPTS)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == '__main__':
    unittest.main()
