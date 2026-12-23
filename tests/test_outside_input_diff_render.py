#!/usr/bin/env python3
"""The outside-input lens is chosen from `git diff` output, so how git renders a diff must not change the choice."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_read_first import Repository, git  # noqa: E402

LINE = "host = request.headers['Referer']\n"


class OutsideInputDiffRenderTest(Repository):
    def groups(self, body: bytes = LINE.encode()) -> list[str]:
        (self.root / 'web.py').write_bytes(body)
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'more')
        root = self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))
        return sorted(json.loads((root / 'grade.json').read_text())['groups'])

    def test_color_diff_always(self) -> None:
        git(self.root, 'config', 'color.diff', 'always')
        self.assertIn('outside-input', self.groups(), 'color.diff=always: L17 silently skipped')

    def test_diff_external_in_config(self) -> None:
        git(self.root, 'config', 'diff.external', 'true')
        self.assertIn('outside-input', self.groups(), 'diff.external set: L17 silently skipped')

    def test_git_external_diff_in_env(self) -> None:
        with mock.patch.dict(os.environ, {'GIT_EXTERNAL_DIFF': 'true'}):
            self.assertIn('outside-input', self.groups(), 'GIT_EXTERNAL_DIFF set: L17 silently skipped')

    def test_a_source_file_holding_a_nul_byte(self) -> None:
        self.assertIn('outside-input', self.groups(LINE.encode() + b"SEP = '\x00'\n"),
                      'NUL byte in the file: L17 silently skipped')


if __name__ == '__main__':
    unittest.main()
