"""On a re-grade, a prover must be able to tell a bug the pull request added from one the branch's base has."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class RegradeBaseTest(base.Repository):
    def test_the_prover_is_told_the_branch_base_on_a_regrade(self) -> None:
        branch_base = base.git(self.root, 'rev-parse', 'main')
        (self.root / 'a.py').write_text('x = 1\ny = 1 / 0\n')  # the pull request's own bug, round 1
        base.git(self.root, 'commit', '-qam', 'round 1 adds a bug')
        graded = base.git(self.root, 'rev-parse', 'HEAD')
        (self.root / 'b.py').write_text('x = 2\n')  # a fix for something else
        base.git(self.root, 'commit', '-qam', 'fix')
        out = self.run_step('read', '--base', graded)
        where = Path(re.search(r'(?m)^rank: .* rank (\S+)$', out)[1])
        self.roots.append(where)
        (where / 'first-read.md').write_text('1. a.py:2 divides by zero\n')
        root = self.grade_root(self.run_step('rank', str(where)))
        prompt = (root / 'prove' / 'prompt.md').read_text()
        self.assertIn(f'- Base: {graded}', prompt)
        self.assertIn(branch_base, prompt, "the prover's only base is the pull request's own round 1 commit, so the "
                      'bug the pull request added reads as "the base has it too" and becomes a P3')


if __name__ == '__main__':
    unittest.main()
