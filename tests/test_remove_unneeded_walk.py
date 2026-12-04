#!/usr/bin/env python3
"""remove walks kept proofs even for a root that will never keep them (--drop-proofs, scratch)."""
from __future__ import annotations

import unittest
from unittest import mock

from tests.test_refused_stat import Case, proof_dir, refusing


class UnneededWalkTest(Case):
    def kept(self, scratch: bool = False):
        root = self.base / 'pr-grade-proof-kept1234'
        root.mkdir()
        (root / '.pr-grade-proof').write_text(f'{self.base / "repo"}\nsha\n' + ('scratch\n' if scratch else ''))
        proof = root / 'grade/proofs/test_kept.py'
        proof.parent.mkdir(parents=True)
        proof.write_text('assert False\n')
        return root, proof

    def test_drop_proofs_removes_a_root_whose_proof_refuses_a_stat(self) -> None:
        root, proof = self.kept()
        with refusing(proof), mock.patch.object(proof_dir.shutil, 'rmtree') as rmtree:
            self.assertEqual(proof_dir.remove(root, drop_proofs=True), f'removed: {root}')
        rmtree.assert_called_once_with(root)

    def test_a_scratch_root_whose_proof_refuses_a_stat_is_removed(self) -> None:
        root, proof = self.kept(scratch=True)
        with refusing(proof), mock.patch.object(proof_dir.shutil, 'rmtree') as rmtree:
            self.assertEqual(proof_dir.remove(root), f'removed: {root}')
        rmtree.assert_called_once_with(root)


if __name__ == '__main__':
    unittest.main()
