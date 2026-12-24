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
import history_replay  # noqa: E402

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

    def test_the_replay_reads_such_a_file_at_a_commit(self) -> None:
        self.finish(latin=True)
        self.assertIn('return total(2)  # caf', history_replay.git(self.root, 'show', 'HEAD:old.py', errors='replace').stdout)
        fmt = {'records': r'(?P<kind>return) total', 'values': r'total\((?P<value>\d)\)', 'check': [sys.executable, '-c', 'print([[]])']}
        found, _ = history_replay.instances(self.root, 'main', {**fmt, 'instances': [{'files': 'old.py'}]}, None)
        self.assertEqual([path for path, _ in found], ['old.py'])
        self.assertIn('return total(1)  # caf', found[0][1])
        # The base file already writes this kind of record, which only reading it can show.
        self.assertIn('adds no kind of record', history_replay.transplant(
            self.root, git(self.root, 'rev-parse', 'main'), 'HEAD', fmt, [], [], self.temp)[0])

    def test_a_pattern_holding_a_surrogate_reaches_the_graders_prompt_escaped(self) -> None:
        (self.root / 'a.py').write_text("import re\n\n\ndef total(x):\n    return re.search('[\\ud83d]z', x)\n")
        self.finish(latin=False)
        self.assertIn('regex `[\\ud83d]z`', self.run_script('near_miss.py', '--base', 'main'))
        out = self.run_script('grade_prep.py', '--base', 'main')
        prompt = Path(re.search(r'dispatch from (\S+/prompt\.md)', out)[1]).read_text(encoding='utf-8')
        self.assertIn('regex `[\\ud83d]z`', prompt)

    def test_what_a_repositorys_own_commands_print_need_not_be_utf_8(self) -> None:
        self.finish(latin=False)
        for command, told in (("printf 'caf\\351.py\\n'", r"caf\\xe9\.py"),
                              # The first line decodes, and holds the byte the second fails on.
                              ("printf '\\303\\251.py\\nx\\251.py\\n'", r": x\\xa9\.py\. No changed"), ("printf 'no list caf\\351' >&2; exit 3", r'exit 3\): no list caf')):
            config = {**grade_mode.DEFAULTS, 'ordinary': ['*.py'], 'silentCommand': command}
            with self.subTest(command=command), self.assertRaisesRegex(SystemExit, told):
                grade_mode.silent_reasons(['a.py'], self.root, config)
        reader = {'check': [sys.executable, '-c', "import sys; sys.stderr.buffer.write(b'caf\\xe9 is no record'); sys.exit(1)"]}
        with self.assertRaisesRegex(RuntimeError, 'is no record'):
            history_replay.check(self.root, reader, self.root, ['x'], self.temp)


if __name__ == '__main__':
    unittest.main()
