#!/usr/bin/env python3
"""A remove: line that refuses must leave the grade able to merge: the refusal sends the reader back to the merge's mv lines."""
from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402
from test_read_first import grade_block  # noqa: E402


class RefusedRemoveTest(base.Repository):
    def test_a_refused_remove_leaves_the_merge_as_it_was(self) -> None:
        root = self.read(self.items(1))
        out = self.run_step('rank', str(root))
        grade = self.grade_root(out)
        kept = grade / 'prove' / 'proofs' / 'bug.py'
        kept.write_text('assert False\n')
        (grade / 'prove' / 'grade.md').write_text(
            f'P2 L9 a.py:3 - bug\nIt breaks.\nProof test: {kept}, ran at tests/test_bug.py\n\n'
            'Suspects:\nS1 proven: P2 (wrong value), a.py:3\n')
        before = grade_block.merge(grade)
        self.assertRegex(before, r'(?m)^Score: 4/5$')
        remove = re.search(r'(?m)^remove: (.+)$', out)[1]
        done = subprocess.run(remove, shell=True, capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        after = grade_block.merge(grade)
        self.assertRegex(after, r'(?m)^Score: 4/5$', 'the refused remove: line broke the merge:\n' + done.stdout
                         + done.stderr + after[after.index('## Grade'):])

    def test_a_kept_test_of_the_outside_grader_keeps_the_merge_that_prints_its_move(self) -> None:
        root = self.read(self.items(1))
        kept = self.outside / 'proofs' / 'forged.py'
        kept.write_text('assert False\n')
        (self.outside / 'grade.md').write_text(
            f'P2 L17 a.py:3 - a forged header passes\nIt passes.\nProof test: {kept}, ran at tests/test_forged.py\n'
            'Verified and clear:\nCould not verify: none\nOutside my lenses: none\n')
        out = self.run_step('rank', str(root))
        grade = self.grade_root(out)
        (grade / 'prove' / 'grade.md').write_text('P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n')
        self.assertIn('mv ', grade_block.merge(grade))
        remove = re.search(r'(?m)^remove: (.+)$', out)[1]
        done = subprocess.run(remove, shell=True, capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertTrue((grade / 'grade.json').is_file(), 'the refused remove: line deleted the grade root the merge '
                        'reads, with the kept test still unmoved:\n' + done.stdout + done.stderr)


if __name__ == '__main__':
    unittest.main()
