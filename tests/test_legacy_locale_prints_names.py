#!/usr/bin/env python3
"""Under a Latin-1 locale the mode selector and the prep still run when a file name is outside Latin-1.

    python3 -m unittest discover -s tests -p test_legacy_locale_prints_names.py
"""
from __future__ import annotations

import locale
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LATIN_1 = 'en_US.ISO8859-1'


def installed(name: str) -> bool:
    """Whether this machine has the locale. Without it a child falls back to C, which is another case."""
    now = locale.setlocale(locale.LC_CTYPE)
    try:
        locale.setlocale(locale.LC_CTYPE, name)
    except locale.Error:
        return False
    locale.setlocale(locale.LC_CTYPE, now)
    return True


SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'


@unittest.skipUnless(installed(LATIN_1), f'needs the {LATIN_1} locale')
class LegacyLocaleNamesTest(unittest.TestCase):
    def test_the_mode_selector_and_prep_print_a_name_outside_latin_1(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root, temp = Path(tmp.name).resolve() / 'project', Path(tmp.name).resolve() / 'temp'
        root.mkdir()
        temp.mkdir()

        def git(*args: str) -> None:
            subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args], cwd=root,
                           check=True, capture_output=True)

        def commit(name: str, text: str) -> None:
            (root / name).write_text(text, encoding='utf-8')
            git('add', '.')
            git('commit', '-qm', 'x')

        git('init', '-q', '-b', 'main')
        commit('a.py', 'def total(x):\n    return x\n')
        commit('\u0444.py', 'from a import total\n\n\ndef show():\n    return total(1)\n')
        git('checkout', '-qb', 'change')
        commit('a.py', 'def total(x):\n    return x + 1\n')
        env = {**os.environ, 'LC_ALL': LATIN_1, 'PYTHONUTF8': '0', 'TMPDIR': str(temp)}
        env.pop('PYTHONIOENCODING', None)
        for script, base in (('grade_prep.py', 'main'), ('grade_mode.py', 'HEAD~2')):
            with self.subTest(script=script):
                done = subprocess.run([sys.executable, str(SCRIPTS / script), '--base', base], cwd=root, env=env,
                                      capture_output=True)
                self.assertEqual(done.returncode, 0, done.stderr.decode('utf-8', 'replace')[-600:])


if __name__ == '__main__':
    unittest.main()
