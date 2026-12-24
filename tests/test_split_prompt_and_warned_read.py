"""What a split prover is told, and what a warned `read` leaves behind."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class SplitPromptAndWarnedReadTest(base.Repository):
    def test_split_prover_is_not_told_to_answer_none(self) -> None:
        root = self.read('Also the resize deletes the original.\n\n' + self.items(7))
        self.run_step('rank', str(root))
        (root / base.read_first.RANKS).write_text(''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 8))
                                                  + 'S8 P1 L9 a.py:3 - the resize deletes the original\n')
        grade = self.grade_root(self.run_step('split', str(root)))
        self.assertNotIn('answer `none`', (grade / 'prove-1' / 'prompt.md').read_text(),
                         'a split prover, which may not answer none, is told to')

    def test_a_warned_read_says_how_to_remove_its_copy(self) -> None:
        (self.root / '.claude').mkdir()
        (self.root / '.claude/pr-grade.json').write_text(json.dumps({'readFirst': True}))
        base.git(self.root, 'add', '.')
        base.git(self.root, 'commit', '-qm', 'turn it on')
        done = subprocess.run([sys.executable, str(base.SCRIPTS / 'read_first.py'), 'read', '--base', 'main'],
                              cwd=self.root, capture_output=True, text=True, check=True)
        where = Path(re.search(r'(?m)^rank: .* rank (\S+)$', done.stdout)[1])
        self.roots.append(where)
        self.assertIn('warning', done.stderr)
        joined = subprocess.run([sys.executable, '-u', str(base.SCRIPTS / 'read_first.py'), 'read', '--base', 'main'],
                                cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True).stdout
        self.roots.append(Path(re.search(r'(?m)^rank: .* rank (\S+)$', joined)[1]))
        self.answer_outside(joined)
        self.assertLess(joined.index('Dispatch nothing below'), joined.index('Dispatch one pr-grade:scan'))
        self.assertIn('remove:', done.stdout + done.stderr,
                      f'told to dispatch nothing, with a clone left at {where / "read" / "repo"} and no remove line')


if __name__ == '__main__':
    unittest.main()
