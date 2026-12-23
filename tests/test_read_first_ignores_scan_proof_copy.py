"""`scanProofCopy: false` must keep the reader git-only in a read-first grade too."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class ScanProofCopyTest(base.Repository):
    def test_false_gives_the_reader_no_copy(self) -> None:
        (self.root / '.claude').mkdir()
        (self.root / '.claude/pr-grade.json').write_text(json.dumps({'readFirst': True, 'scanProofCopy': False}))
        base.git(self.root, 'add', '.')
        base.git(self.root, 'commit', '-qm', 'config')
        self.read(None)
        self.assertNotIn('Your proof copy', self.reader_dispatch,
                         'the repository set scanProofCopy false, and the reader was given a copy to run code in')


if __name__ == '__main__':
    unittest.main()
