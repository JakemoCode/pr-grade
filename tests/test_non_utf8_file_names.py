#!/usr/bin/env python3
"""A changed file whose name is not UTF-8 stops the diff reader in words, and is never read as another.

    python3 -m unittest discover -s tests -p test_non_utf8_file_names.py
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


class NonUtf8NameTest(unittest.TestCase):
    def test_a_name_that_is_not_utf_8_stops_the_diff_reader_in_words(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()

            def git(*args: str) -> str:
                return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid',
                                       '-c', 'commit.gpgsign=false', *args], cwd=root, check=True,
                                      capture_output=True, encoding='utf-8').stdout.strip()

            git('init', '-q', '-b', 'main')
            (root / 'a.py').write_text('x = 1\n')
            git('add', '.')
            git('commit', '-qm', 'base')
            git('checkout', '-qb', 'change')
            blob = git('hash-object', '-w', 'a.py')
            # Through the index, so a filesystem that refuses such a name still runs this.
            for name in (b'caf\xe9.py', b'caf\xe8.py'):
                subprocess.run([b'git', b'update-index', b'--add', b'--cacheinfo',
                                b'100644,' + blob.encode() + b',' + name], cwd=root, check=True)
            git('commit', '-qm', 'change')
            with self.assertRaisesRegex(SystemExit, r"cannot grade: 'caf\\udce8\.py', 'caf\\udce9\.py'"):
                grade_mode.changed_lines('main', root, 'HEAD')


if __name__ == '__main__':
    unittest.main()
