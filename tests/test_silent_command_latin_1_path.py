#!/usr/bin/env python3
"""A path a `silentCommand` prints in bytes that are not UTF-8 must not leave the file it means graded cheaply.

    python3 -m unittest discover -s tests -p test_silent_command_latin_1_path.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'
sys.path.insert(0, str(SCRIPTS))
import grade_mode  # noqa: E402


class SilentCommandPathTest(unittest.TestCase):
    def test_a_listed_path_in_latin_1_does_not_drop_the_file_in_silence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # The repository's own list, saved in Latin-1: it names the one silent file of the change.
            config = {**grade_mode.DEFAULTS, 'ordinary': ['*.py'], 'silentCommand': "printf 'caf\\351.py\\n'"}
            try:
                mode, reasons, _ = grade_mode.assess(['caf\xe9.py'], Path(tmp), config)
            except (UnicodeDecodeError, SystemExit):
                return  # A run that stops grades nothing too cheaply.
        self.assertEqual(reasons, {'caf\xe9.py': 'named by silentCommand'}, f'mode {mode}: the listed file was dropped')


if __name__ == '__main__':
    unittest.main()
