#!/usr/bin/env python3
"""A repository may hold files that are not UTF-8, and a change may touch one. Every script still runs and reads the rest.

    python3 -m unittest discover -s tests -p test_non_utf8_files.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'
sys.path.insert(0, str(SCRIPTS))
import grade_block  # noqa: E402
import grade_mode  # noqa: E402

LATIN = '# -*- coding: latin-1 -*-\nfrom a import total\n\n\ndef show():\n    return total({})  # caf\xe9\n'


def git(root: Path, *args: str) -> str:
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()


class NonUtf8Test(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.temp = Path(tmp.name).resolve() / 'project', Path(tmp.name).resolve() / 'temp'
        self.root.mkdir()
        self.temp.mkdir()
        git(self.root, 'init', '-q', '-b', 'main')
        (self.root / 'a.py').write_text('def total(x):\n    return x\n')
        (self.root / 'old.py').write_bytes(LATIN.format(1).encode('latin-1'))
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'base')
        git(self.root, 'checkout', '-qb', 'change')
        (self.root / 'a.py').write_text('def total(x):\n    return x + 1\n')

    def finish(self, latin: bool) -> None:
        if latin:
            (self.root / 'old.py').write_bytes(LATIN.format(2).encode('latin-1'))
        git(self.root, 'commit', '-qam', 'change')

    def run_script(self, name: str, *args: str) -> str:
        done = subprocess.run([sys.executable, str(SCRIPTS / name), *args], cwd=self.root, capture_output=True,
                              env={**os.environ, 'TMPDIR': str(self.temp)})
        self.assertEqual(done.returncode, 0, done.stderr.decode('utf-8', 'replace'))
        return done.stdout.decode('utf-8', 'replace')

    def test_the_prep_lists_a_caller_in_a_file_that_is_not_utf_8(self) -> None:
        self.finish(latin=False)
        out = self.run_script('grade_prep.py', '--base', 'main')
        prompt = Path(re.search(r'dispatch from (\S+/prompt\.md)', out)[1]).read_text(encoding='utf-8')
        self.assertRegex(prompt, r'`total`, defined a\.py:1: .*old\.py:6')

    def test_a_match_in_a_binary_file_is_no_blank_caller(self) -> None:
        # One line to git, which `str.splitlines` would cut at each of these bytes.
        (self.root / 'img.png').write_bytes(b'\x89PNG total ' + b'\x0b\x0c\x1c\xc2\x85x' * 12 + b'\n')
        git(self.root, 'add', '.')
        self.finish(latin=False)
        out = self.run_script('grade_prep.py', '--base', 'main')
        prompt = Path(re.search(r'dispatch from (\S+/prompt\.md)', out)[1]).read_text(encoding='utf-8')
        self.assertRegex(prompt, r'(?m)^- `total`, defined a\.py:1: img\.png:1, old\.py:2, old\.py:6$')

    def test_a_change_to_such_a_file_runs_through_every_script(self) -> None:
        self.finish(latin=True)
        for name in ('grade_mode.py', 'grade_prep.py', 'check_then_act.py', 'near_miss.py', 'ambient.py'):
            with self.subTest(name=name):
                self.run_script(name, '--base', 'main')
        self.assertEqual(grade_mode.changed_lines('main', self.root)['old.py'], [(6, 6)])

    def test_the_merge_still_checks_a_findings_line_against_such_a_change(self) -> None:
        self.finish(latin=True)
        grade = self.temp / 'grade'
        (grade / 'all').mkdir(parents=True)
        (grade / 'grade.json').write_text(json.dumps({
            'repository': str(self.root), 'mode': 'subagent', 'base': git(self.root, 'rev-parse', 'main'),
            'head': git(self.root, 'rev-parse', 'HEAD'), 'lenses': ['L9'], 'groups': {'all': ['L9']}}))
        for line, flagged in ((6, False), (2, True)):
            with self.subTest(line=line):
                (grade / 'all' / 'grade.md').write_text(
                    f'Score: 4/5\nP2 L9 old.py:{line} in show - wrong total\nIt is wrong.\nVerified and clear: none\nCould not verify: none\n')
                self.assertEqual('(anchor: ' in grade_block.merge(grade), flagged)

    def test_a_replay_such_a_change_stops_is_said_and_the_prep_goes_on(self) -> None:
        (self.root / '.claude').mkdir()
        (self.root / '.claude/pr-grade.json').write_text(json.dumps({'formats': [{
            'readers': ['a.py'], 'check': [sys.executable, '-c', 'print([[]])'], 'instances': [{'files': 'old.py'}],
            'records': '(?P<kind>return) total', 'values': r'total\((?P<value>\d)\)'}]}))
        git(self.root, 'add', '.')
        self.finish(latin=True)
        out = self.run_script('grade_prep.py', '--base', 'main')
        prompt = Path(re.search(r'dispatch from (\S+/prompt\.md)', out)[1]).read_text(encoding='utf-8')
        self.assertIn('The replay stopped, so this format is not replayed: UnicodeDecodeError', prompt)

    def test_a_pattern_holding_a_surrogate_reaches_the_graders_prompt_escaped(self) -> None:
        (self.root / 'a.py').write_text("import re\n\n\ndef total(x):\n    return re.search('[\\ud83d]z', x)\n")
        self.finish(latin=False)
        self.assertIn('regex `[\\ud83d]z`', self.run_script('near_miss.py', '--base', 'main'))
        out = self.run_script('grade_prep.py', '--base', 'main')
        prompt = Path(re.search(r'dispatch from (\S+/prompt\.md)', out)[1]).read_text(encoding='utf-8')
        self.assertIn('regex `[\\ud83d]z`', prompt)

    def test_a_silent_command_that_prints_other_bytes_stops_the_run_in_words(self) -> None:
        self.finish(latin=False)
        for command, told in (("printf 'caf\\351.py\\n'", r"caf\\xe9\.py"),
                              # The first line decodes, and holds the byte the second fails on.
                              ("printf '\\303\\251.py\\nx\\251.py\\n'", r": x\\xa9\.py\. No changed"),
                              ("printf 'no list caf\\351' >&2; exit 3", r'exit 3\): no list caf')):
            config = {**grade_mode.DEFAULTS, 'ordinary': ['*.py'], 'silentCommand': command}
            with self.subTest(command=command), self.assertRaisesRegex(SystemExit, told):
                grade_mode.silent_reasons(['a.py'], self.root, config)


if __name__ == '__main__':
    unittest.main()
