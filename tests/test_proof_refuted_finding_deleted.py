#!/usr/bin/env python3
"""A finding's proof test named under `proofs/refuted/` is one `remove` deletes, so the merge must not list it with
the tests whose remove refuses, and must say the remove deletes it.

    python3 -m unittest tests.test_proof_refuted_finding_deleted
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'skills/pr-grade/scripts'))
import grade_block  # noqa: E402
import proof_dir  # noqa: E402

REPORT = ('Score: 4/5\nP2 L1 src/a.py:9 in f - late write lands\ntwo writers race\n'
          'Proof test: proofs/refuted/red.py, ran at tests/test_red.py\n'
          'Verified and clear: none\nCould not verify: none\n')


class FindingProofUnderRefuted(unittest.TestCase):
    def test_the_merge_says_remove_deletes_a_finding_test_kept_under_refuted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            kept = root / 'grade' / 'proofs' / 'refuted' / 'red.py'
            kept.parent.mkdir(parents=True)
            kept.write_text('assert False\n')
            (root / proof_dir.MARKER).write_text(f'{ROOT}\n{"b" * 40}\n')
            (root / 'grade.json').write_text(json.dumps(
                {'mode': 'subagent', 'head': 'b' * 40, 'lenses': ['L1'], 'groups': {'grade': ['L1']}}))
            (root / 'grade' / 'grade.md').write_text(REPORT)
            lines = grade_block.merge(root).splitlines()
            moves = [line for line in lines if line.startswith(f'  mv {kept.resolve()}')]
            self.assertEqual(len(moves), 1)
            heading = lines[lines.index(moves[0]) - 1]
            self.assertIn('the remove: line deletes', heading)
            self.assertNotIn('refuses while one is still here', heading)


if __name__ == '__main__':
    unittest.main()
