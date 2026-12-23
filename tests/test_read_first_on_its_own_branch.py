"""A branch that turns `readFirst` on must not be sent to a grade `check` is bound to refuse."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class OwnBranchTest(base.Repository):
    def test_read_stops_or_warns_when_the_base_does_not_set_read_first(self) -> None:
        (self.root / '.claude').mkdir()
        (self.root / '.claude/pr-grade.json').write_text(json.dumps({'readFirst': True}))
        base.git(self.root, 'add', '.')
        base.git(self.root, 'commit', '-qm', 'turn it on')
        base_config = base.grade_mode.load_config(self.root, '{}')  # what `check` reads: the base branch's
        body = (f"## Grade\n\nMode: read-first\nGraded: {'a' * 40}\nScore: 5/5\nBlocking: nothing\n"
                f'Verified and clear: {base.OFF}\nCould not verify: none\n')
        refused = base.grade_block.problems(base.grade_block.parse(body), pr_files=['a.py'], lenses=base.LENSES,
                                            compare={'status': 'identical', 'files': []}, root=self.root,
                                            config=base_config)
        self.assertTrue(any('does not set `readFirst`' in p for p in refused), refused)
        done = subprocess.run([sys.executable, str(base.SCRIPTS / 'read_first.py'), 'read', '--base', 'main'],
                              cwd=self.root, capture_output=True, text=True)
        found = re.search(r'(?m)^rank: .* rank (\S+)$', done.stdout)
        if found:
            self.roots.append(Path(found[1]))
        self.assertTrue(done.returncode != 0 or 'base' in done.stderr.lower(),
                        'read dispatches the whole read-first grade, whose block `check` refuses')

    def test_no_warning_once_the_base_sets_it_even_on_a_regrade(self) -> None:
        base.git(self.root, 'checkout', '-q', 'main')
        (self.root / '.claude').mkdir()
        (self.root / '.claude/pr-grade.json').write_text(json.dumps({'readFirst': True}))
        base.git(self.root, 'add', '.')
        base.git(self.root, 'commit', '-qm', 'turn it on')
        base.git(self.root, 'checkout', '-q', 'change')
        base.git(self.root, 'rebase', '-q', 'main')
        graded = base.git(self.root, 'rev-parse', 'HEAD')
        (self.root / 'a.py').write_text('x = 2\n')
        base.git(self.root, 'commit', '-qam', 'fix')
        for start in ('main', graded):
            with self.subTest(start=start):
                out = self.run_step('read', '--base', start)
                self.roots.append(Path(re.search(r'(?m)^rank: .* rank (\S+)$', out)[1]))
                self.assertNotIn('warning', out)


if __name__ == '__main__':
    unittest.main()
