"""A bug the reader lists after its numbered items must become a suspect."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'))
import read_first  # noqa: E402

TAILS = ('## Minor\n\n`Makefile:12` deletes the wrong directory.\n',
         '## Also\n\n`Dockerfile:3` runs as root.\n',
         '### Lost write\n\nb.py line 4 drops the last row.\n')


class ListedOutsideTest(unittest.TestCase):
    def test_a_bug_after_the_items_is_a_suspect(self) -> None:
        for tail in TAILS:
            with self.subTest(tail=tail), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / 'first-read.md').write_text('1. bug one in a.py\n\n' + tail)
                items, rest = read_first.suspects(Path(tmp))
                self.assertEqual(len(items), 2, f'left unranked in rest: {rest!r}')


if __name__ == '__main__':
    unittest.main()
