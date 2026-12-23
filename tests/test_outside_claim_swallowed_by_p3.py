"""A blocking claim from the outside-input grader must not be absorbed by a nearby P3 finding."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class OutsideClaimNearP3Test(base.Repository):
    def test_a_p1_beside_a_p3_still_blocks(self) -> None:
        path = self.root / 'web.py'
        path.write_text("host = request.headers['Referer']\n")
        base.git(self.root, 'add', '.')
        base.git(self.root, 'commit', '-qm', 'more')
        root = self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))
        (root / 'prove' / 'grade.md').write_text(
            'P3 L11 a.py:2 - a nit\nIt repeats.\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n')
        for claim in ('- L9, P1, a.py:4: divides by zero and drops the order',
                      '- L9, P1, b.py:9: loses the write, unlike a.py:2'):
            with self.subTest(claim=claim):
                (root / 'outside-input' / 'grade.md').write_text(
                    'Score: 5/5\nVerified and clear:\nL17 (walked Referer)\nCould not verify: none\n'
                    f'Outside my lenses:\n{claim}\n')
                out = base.grade_block.merge(root)
                self.assertNotRegex(out, r'(?m)^Score: 5/5$', 'a P1 claim was swallowed by a P3 finding')


if __name__ == '__main__':
    unittest.main()
