"""A report that numbers nothing is one suspect, whole. The block must still fit a pull request body."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402

# GitHub refuses a pull request body longer than this.
BODY_LIMIT = 65536


class BlockSizeTest(base.Repository):
    def test_eight_defects_in_an_unnumbered_report_print_its_text_once(self) -> None:
        report = ''.join(f'### Bug {n}\n' + ('The write in a.py happens before the check. ' * 25) + '\n\n' for n in range(8))
        root = self.read(report)
        self.run_step('rank', str(root))
        (root / base.read_first.RANKS).write_text(''.join(f'S1 P2 L9 a.py:{n + 2} - bug {n}\n' for n in range(8)))
        out = self.run_step('block', str(root))
        block = out[out.index('\n## Grade\n'):]
        self.assertLess(len(block), BODY_LIMIT, f'a {len(report)}-character report makes a {len(block)}-character block')


if __name__ == '__main__':
    unittest.main()
