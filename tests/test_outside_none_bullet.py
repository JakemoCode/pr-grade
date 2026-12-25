"""A lens grader that lists `- none` under `Outside my lenses` raised nothing, so the merge must not hold the score for it."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'))
import grade_block  # noqa: E402

REPORT = 'Score: 5/5\nBlocking: nothing\nVerified and clear:\nL9 (walked it)\nCould not verify: none\nOutside my lenses:\n- none\n'


class OutsideNoneBulletTest(unittest.TestCase):
    def test_a_bulleted_none_raises_no_outside_defect(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'g').mkdir()
            (root / 'g' / 'grade.md').write_text(REPORT)
            (root / 'grade.json').write_text(json.dumps({'mode': 'fan-out', 'base': 'a' * 40, 'head': 'b' * 40,
                                                         'lenses': ['L9'], 'skipped': [], 'groups': {'g': ['L9']}}))
            out = grade_block.merge(root)
        self.assertNotIn('raised outside its lens', out, 'a `- none` line counts as a defect raised outside the lenses')
        self.assertIn('\nScore: 5/5\n', out)


if __name__ == '__main__':
    unittest.main()
