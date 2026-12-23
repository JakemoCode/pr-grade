#!/usr/bin/env python3
"""A bug the reader writes after its numbered items, as a numbered list or a paragraph, never needs a rank.

    python3 -m unittest tests.test_bug_after_items_dropped -v
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_read_first import Repository  # noqa: E402
import read_first  # noqa: E402


class BugAfterItemsTest(Repository):
    def test_a_numbered_list_under_a_later_heading_needs_a_rank_too(self) -> None:
        tail = '\n## Also serious\n\n1. The resize deletes the original before the copy is written.\n'
        root = self.grade_root(self.run_step('rank', str(self.read(self.items(2) + tail))))
        self.assertEqual(json.loads((root / 'grade.json').read_text())['suspects'], {'prove': 3},
                         'the bug under "Also serious" is no suspect')

    def test_a_prose_bug_under_a_later_heading_needs_a_rank_too(self) -> None:
        tail = '\n## One more, the worst\n\n**The resize deletes the original** before the copy is written.\n'
        root = self.read(self.items(7) + tail)
        self.run_step('rank', str(root))
        (root / read_first.RANKS).write_text(''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 8)))
        self.assertIn('no rank for S8', self.run_step('split', str(root), ok=False))


if __name__ == '__main__':
    unittest.main()
