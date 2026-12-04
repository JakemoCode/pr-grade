#!/usr/bin/env python3
"""A copy of the scripts made file by file, without lens_slices.py, stops with a message saying to copy it.

    python3 -m unittest tests.test_vendored_without_lens_slices
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'


class PartialCopyTest(unittest.TestCase):
    def test_grade_block_says_which_file_the_copy_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as held:
            copy = Path(held).resolve()
            for name in ('grade_block.py', 'grade_mode.py'):
                shutil.copy(SCRIPTS / name, copy / name)
            run = subprocess.run([sys.executable, str(copy / 'grade_block.py'), 'check', '--help'],
                                 capture_output=True, text=True)
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertEqual(run.stderr, f'grade_block.py needs lens_slices.py beside it, and {copy} has none: '
                                     'copy it there with the other scripts\n')


if __name__ == '__main__':
    unittest.main()
