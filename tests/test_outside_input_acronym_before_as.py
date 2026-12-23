"""A listed word held in a name whose next part is `As` or `Is` must still call for the outside-input lens."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'))
import read_first  # noqa: E402


class AcronymBeforeAsTest(unittest.TestCase):
    def test_a_listed_word_before_as_or_is_still_counts(self) -> None:
        lines = ('const u = loadURLAsData(x)', 's3.getURIAsString()', 'el = renderHTMLAsString(x)')
        missed = [(line, read_first.words(line)) for line in lines
                  if not read_first.OUTSIDE_INPUT.search(read_first.words(line))]
        self.assertEqual(missed, [], 'the plural lookahead keeps `As` on the acronym, so the listed word is gone')


if __name__ == '__main__':
    unittest.main()
