#!/usr/bin/env python3
"""A file git C-quotes in `--name-only` output is still read for outside input."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_read_first import Repository, git  # noqa: E402


class OutsideInputQuotedPathTest(Repository):
    def test_a_file_name_git_quotes(self) -> None:
        (self.root / 'we"b.py').write_text("host = request.headers['Referer']\n")
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'more')
        root = self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))
        groups = json.loads((root / 'grade.json').read_text())['groups']
        self.assertIn('outside-input', groups, 'quoted path: L17 silently skipped')


if __name__ == '__main__':
    unittest.main()
