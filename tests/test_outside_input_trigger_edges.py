"""The outside-input trigger must see every added line of code, whatever git config, countAsCode, or the line's text."""
import sys
from typing import Optional
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class TriggerTest(base.Repository):
    def takes(self, name: str, text: str, config: Optional[dict] = None, git_config: Optional[tuple] = None) -> bool:
        fork = base.git(self.root, 'rev-parse', 'HEAD')
        (self.root / name).write_text(text)
        base.git(self.root, 'add', name)
        base.git(self.root, 'commit', '-qm', name)
        if git_config:
            base.git(self.root, 'config', *git_config)
        loaded = base.grade_mode.load_config(self.root)
        loaded.update(config or {})
        return base.read_first.takes_outside_input(self.root, fork, 'HEAD', [name], loaded)

    def test_colour_forced_in_git_config(self) -> None:
        self.assertTrue(self.takes('web.py', 'host = request.host\n', git_config=('color.ui', 'always')),
                        'color.ui=always turns the lens off for every change')

    def test_external_diff_in_git_config(self) -> None:
        self.assertTrue(self.takes('web.py', 'host = request.host\n', git_config=('diff.external', 'true')),
                        'diff.external turns the lens off for every change')

    def test_count_as_code_wins_over_not_code(self) -> None:
        self.assertTrue(self.takes('prompt.md', 'Read the request header.\n', config={'countAsCode': ['*.md']}),
                        'a countAsCode file is code, and its added line was never read')

    def test_an_added_line_that_starts_with_two_pluses(self) -> None:
        self.assertTrue(self.takes('count.c', '++req.count;\n'), 'the added line `++req.count;` was read as a header')


if __name__ == '__main__':
    unittest.main()
