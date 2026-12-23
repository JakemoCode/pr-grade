"""Lines that name a source or a sink of outside input, as outside-input.md lists them, must call for L17."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'))
import read_first  # noqa: E402


def seen(line: str) -> bool:
    return bool(read_first.OUTSIDE_INPUT.search(read_first.words(line)))


class SinkAndSourceTest(unittest.TestCase):
    def test_sinks_and_sources(self) -> None:
        lines = ("db.query('select ' + name)", 'os.system(cmd)', 'child_process.exec(cmd)', 'eval(x)', 'open(path)',
                 'fetch(target)', 'mark_safe(name)', '{{ name | safe }}', '<div v-html="name">',
                 'el.insertAdjacentHTML("beforeend", s)', 'el.outerHTML = x', 'document.write(x)',
                 'const h = window.location.hash', "window.addEventListener('message', f)", 'ctx.query.id', "$_GET['q']",
                 'name = input()', 'data = sys.stdin.read()', 'form.cleaned_data')
        missed = [line for line in lines if not seen(line)]
        self.assertEqual(missed, [], f'{len(missed)} of {len(lines)} lines get no outside-input grader')

    def test_the_lists_own_words_in_their_usual_capitals(self) -> None:
        lines = ('const t = OAuthToken', 'client = OAuth2Session(x)', 'const allowedURLs = x', 'targetURIs = x')
        missed = [(line, read_first.words(line)) for line in lines if not seen(line)]
        self.assertEqual(missed, [], 'words() cuts OAuth and URLs apart, so the list no longer matches them')


if __name__ == '__main__':
    unittest.main()
