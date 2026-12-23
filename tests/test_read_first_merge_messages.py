#!/usr/bin/env python3
"""The read-first merge invites a raise that read-first.md forbids, and asks a grader handed no suspects for their lines.

    python3 -m unittest tests.test_read_first_merge_messages -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_read_first import Repository, git  # noqa: E402
import grade_block  # noqa: E402


class MergeMessagesTest(Repository):
    def merged(self, line: str) -> str:
        (self.root / 'web.py').write_text(line + '\n')
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'more')
        root = self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))
        (root / 'outside-input' / 'grade.md').unlink(missing_ok=True)
        (root / 'prove' / 'grade.md').write_text('P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (c), a.py:2\n')
        return grade_block.merge(root)

    def test_the_merge_does_not_invite_a_raise(self) -> None:
        self.assertNotIn('yours to raise', self.merged('total = 1'))

    def test_a_missing_outside_report_asks_for_no_suspect_lines(self) -> None:
        out = self.merged("host = request.headers['Referer']")
        self.assertNotIn('suspects handed with no line', out)


if __name__ == '__main__':
    unittest.main()
