#!/usr/bin/env python3
"""A proof test the outside-input grader named through a link, such as /var for /private/var, must still get its mv line."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402
from test_read_first import grade_block  # noqa: E402


class SpelledProofTest(base.Repository):
    def test_a_proof_test_named_through_a_link_is_found_after_the_move(self) -> None:
        root = self.read(self.items(1))
        kept = self.outside / 'proofs' / 'forged.py'
        kept.write_text('assert False\n')
        # The same file by another spelling: macOS's /var, or a link made here where the temp directory has none.
        if str(kept).startswith('/private/var/'):
            spelled = str(kept)[len('/private'):]
        else:
            alias = Path(self.tmp.name) / 'alias'
            alias.symlink_to(self.outside.parent.parent)
            spelled = str(alias / kept.relative_to(self.outside.parent.parent))
        self.assertTrue(os.path.samefile(spelled, kept))
        (self.outside / 'grade.md').write_text(
            f'P2 L17 a.py:3 - a forged header passes\nIt passes.\nProof test: {spelled}, ran at tests/test_forged.py\n'
            'Verified and clear:\nCould not verify: none\nOutside my lenses: none\n')
        grade = self.grade_root(self.run_step('rank', str(root)))
        (grade / 'prove' / 'grade.md').write_text('P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n')
        out = grade_block.merge(grade)
        self.assertRegex(out, r'(?m)^  mv \S*forged\.py ', 'the merge printed no mv line for the kept proof test:\n'
                         + out[:out.index('## Grade')])


if __name__ == '__main__':
    unittest.main()
