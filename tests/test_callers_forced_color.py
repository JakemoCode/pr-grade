#!/usr/bin/env python3
"""A git config that forces color must not empty the callers list.

    python3 -m unittest discover -s tests -p test_callers_forced_color.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'
sys.path.insert(0, str(SCRIPTS))
import grade_mode  # noqa: E402
import grade_prep  # noqa: E402


class ForcedColorCallersTest(unittest.TestCase):
    def test_a_caller_is_listed_when_the_config_forces_color(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()

            def git(*args: str) -> str:
                return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args], cwd=root,
                                      check=True, capture_output=True, text=True).stdout.strip()

            git('init', '-q', '-b', 'main')
            (root / 'a.py').write_text('def total(x):\n    return x\n')
            (root / 'b.py').write_text('from a import total\n')
            git('add', '.')
            git('commit', '-qm', 'base')
            head = git('rev-parse', 'HEAD')
            config = grade_mode.load_config(root)
            for key in ('color.ui', 'color.grep'):
                with self.subTest(key=key):
                    git('config', key, 'always')
                    listed = grade_prep.callers(root, head, {'total': ['a.py:1']}, config)
                    git('config', '--unset', key)
                    self.assertEqual(listed, ['- `total`, defined a.py:1: b.py:1'],
                                     f'{key}=always: the caller b.py:1 is not listed')


if __name__ == '__main__':
    unittest.main()
