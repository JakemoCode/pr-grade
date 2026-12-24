"""A P2 in a file whose path holds a space must get through `split`."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class SpacePathTest(base.Repository):
    def test_a_rank_line_naming_a_path_with_a_space(self) -> None:
        (self.root / 'my file.py').write_text('x = 1\ny = 2\nz = 3\n')
        base.git(self.root, 'add', '.')
        base.git(self.root, 'commit', '-qm', 'space')
        root = self.read(self.items(8))
        self.run_step('rank', str(root))
        (root / base.read_first.RANKS).write_text('S1 P2 L9 my file.py:3 - it breaks\n' + ''.join(
            f'S{n} P3 L11 a.py:{n} - nit\n' for n in range(2, 9)))
        out = self.run_step('split', str(root))  # fails: `not a rank line`, `no rank for S1`
        self.grade_root(out)


if __name__ == '__main__':
    unittest.main()
