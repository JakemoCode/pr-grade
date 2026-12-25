"""`read` warns only when the base branch turns `readFirst` off, since `check` reads that branch's config."""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class OwnBranchTest(base.Repository):
    def configure(self, value: bool) -> None:
        (self.root / '.claude').mkdir(exist_ok=True)
        (self.root / '.claude/pr-grade.json').write_text(json.dumps({'readFirst': value}))
        base.git(self.root, 'add', '.')
        base.git(self.root, 'commit', '-qm', f'readFirst {value}')

    def read_from(self, start: str) -> str:
        out = self.run_step('read', '--base', start)
        self.roots.append(Path(re.search(r'(?m)^rank: .* rank (\S+)$', out)[1]))
        return out

    def test_a_branch_that_turns_it_on_is_warned_while_the_base_has_it_off(self) -> None:
        base.git(self.root, 'checkout', '-q', 'main')
        self.configure(False)
        base.git(self.root, 'checkout', '-q', 'change')
        base.git(self.root, 'rebase', '-q', 'main')
        self.configure(True)
        self.assertIn('warning: the base branch, main, sets `readFirst` to false', self.read_from('main'))

    def test_no_warning_when_the_base_sets_nothing_even_on_a_regrade(self) -> None:
        graded = base.git(self.root, 'rev-parse', 'HEAD')
        (self.root / 'a.py').write_text('x = 2\n')
        base.git(self.root, 'commit', '-qam', 'fix')
        for start in ('main', graded):
            with self.subTest(start=start):
                self.assertNotIn('warning', self.read_from(start))


if __name__ == '__main__':
    unittest.main()
