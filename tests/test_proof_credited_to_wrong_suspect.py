#!/usr/bin/env python3
"""A `Proof test:` line is credited to the suspect it was written under, not to the one before it.

    python3 -m unittest tests.test_proof_credited_to_wrong_suspect
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'skills/pr-grade/scripts'))
import grade_block  # noqa: E402


class ProofCredit(unittest.TestCase):
    def test_a_deeper_indented_suspect_keeps_its_own_proof_test(self) -> None:
        read = grade_block.read_report('Score: 4/5\nSuspects:\n  S1 refuted: P2, a.\n    S2 refuted: P2, b.\n'
                                       '      Proof test: s2.py\n')
        by_id = {s['id']: s['proofs'] for s in read['suspects']}
        self.assertEqual(by_id.get('S1'), [])


if __name__ == '__main__':
    unittest.main()
