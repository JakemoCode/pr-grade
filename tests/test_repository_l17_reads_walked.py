#!/usr/bin/env python3
"""A repository lens file's own L17 is recorded as walked by the outside-input grader, which never saw it.

    python3 -m unittest tests.test_repository_l17_reads_walked -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_read_first import Repository, git  # noqa: E402
import grade_block  # noqa: E402


class RepositoryL17Test(Repository):
    def test_the_repository_l17_is_not_cleared_by_the_outside_lens(self) -> None:
        (self.root / '.claude').mkdir()
        (self.root / '.claude/pr-grade-lenses.md').write_text(
            '### L1. One\n\nx\n\n### L17. Tenant isolation\n\nEvery query filters by tenant.\n')
        (self.root / 'web.py').write_text("host = request.headers['Referer']\n")
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'more')
        root = self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))
        (root / 'prove' / 'grade.md').write_text('P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n')
        (root / 'outside-input' / 'grade.md').write_text(
            'Score: 5/5\nVerified and clear:\nL17 (walked Referer to 1 sink)\nCould not verify: none\n')
        line = next(x for x in grade_block.merge(root).splitlines() if x.startswith('Verified and clear:'))
        self.assertIn('L17 (off)', line, 'the repository L17, Tenant isolation, reads as walked: ' + line)


if __name__ == '__main__':
    unittest.main()
