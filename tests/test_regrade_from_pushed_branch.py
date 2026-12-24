"""A re-grade whose `--base` is the pushed branch must not take the branch's own last graded commit for its base."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class RegradeFromPushedBranchTest(base.Repository):
    def pushed_regrade(self) -> tuple[str, str, Path, str]:
        """A branch that turns `readFirst` on and adds a bug in round 1, pushed, then a fix re-graded from the pushed ref."""
        main = base.git(self.root, 'rev-parse', 'main')
        (self.root / '.claude').mkdir()
        (self.root / '.claude/pr-grade.json').write_text(json.dumps({'readFirst': True}))
        (self.root / 'a.py').write_text('x = 1\ny = 1 / 0\n')
        base.git(self.root, 'add', '.')
        base.git(self.root, 'commit', '-qm', 'round 1 adds a bug')
        graded = base.git(self.root, 'rev-parse', 'HEAD')
        base.git(self.root, 'update-ref', 'refs/remotes/origin/main', main)
        base.git(self.root, 'update-ref', 'refs/remotes/origin/change', graded)
        (self.root / 'b.py').write_text('x = 2\n')
        base.git(self.root, 'commit', '-qam', 'fix')
        done = subprocess.run([sys.executable, str(base.SCRIPTS / 'read_first.py'), 'read', '--base', 'origin/change'],
                              cwd=self.root, capture_output=True, text=True, check=True)
        where = Path(re.search(r'(?m)^rank: .* rank (\S+)$', done.stdout)[1])
        self.roots.append(where)
        self.answer_outside(done.stdout)
        return main, graded, where, done.stderr

    def test_the_prover_is_told_where_the_branch_began(self) -> None:
        main, graded, where, _ = self.pushed_regrade()
        (where / 'first-read.md').write_text('1. a.py:2 divides by zero\n')
        root = self.grade_root(self.run_step('rank', str(where)))
        told = re.search(r'(?m)^- Branch base: (\w+)', (root / 'prove' / 'prompt.md').read_text())[1]
        self.assertEqual(told, main, f'the prover is told the branch began at {told[:8]}, the round 1 commit {graded[:8]}, so '
                                     'the bug round 1 added reads as "the base has it too" and becomes a P3')

    def test_the_branch_that_turns_read_first_on_is_still_warned(self) -> None:
        *_, stderr = self.pushed_regrade()
        self.assertIn('does not set `readFirst`', stderr, 'origin/main does not set readFirst, so `check` refuses the block, '
                                                          'and no warning was printed')


if __name__ == '__main__':
    unittest.main()
