"""`check` must refuse a read-first block when the base branch sets `readFirst` to false, whatever the base branch is named.

    python3 -m unittest tests.test_base_ref_unencoded -v

`GitHub` below answers the contents API as github.com does for an unencoded `?ref=`: the URL's `#` starts a fragment that is
never sent, `+` decodes to a space, and a ref that names nothing is a 404.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'))
import grade_block  # noqa: E402

HEAD = 'a' * 40
OFF = ', '.join(f'{lens} (off)' for lens in grade_block.DEFAULT_LENSES)
BODY = (f"## Grade\n\nMode: read-first\nGraded: {HEAD}\nScore: 5/5\nBlocking: nothing\n"
        f'Verified and clear: {OFF}\nCould not verify: none\n')


class GitHub:
    def __init__(self, base_branch: str) -> None:
        self.base_branch = base_branch

    def run(self, argv, **_):
        def answer(out: str = '', err: str = '', code: int = 0):
            return subprocess.CompletedProcess(argv, code, out, err)

        args = argv[1:]
        if args[:2] == ['pr', 'view']:
            return answer(json.dumps({'body': BODY, 'baseRefName': self.base_branch, 'headRefName': 'change',
                                      'headRefOid': HEAD, 'isDraft': False}))
        if args[:2] == ['api', '--paginate']:
            return answer('["src/x.py"]\n')
        if '/compare/' in args[1]:
            return answer(json.dumps({'status': 'identical', 'files': []}))
        url = urlsplit(args[1])
        ref = parse_qs(url.query)['ref'][0]
        if ref != self.base_branch:
            return answer(err=f'gh: No commit found for the ref {ref} (HTTP 404)', code=1)
        if url.path.endswith('/.claude/pr-grade.json'):
            return answer(json.dumps({'readFirst': False}))
        return answer(err='gh: Not Found (HTTP 404)', code=1)


class BaseRefTest(unittest.TestCase):
    def test_a_base_that_turns_read_first_off_refuses_the_block_under_any_branch_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('main', 'fix/#123-cache', 'release/1.0+hotfix'):
                with self.subTest(base=name), mock.patch.object(grade_block.subprocess, 'run', GitHub(name).run):
                    needed, problems = grade_block.check(1, 'o/r', Path(tmp))
                    self.assertTrue(needed)
                    self.assertTrue(any('readFirst' in p for p in problems),
                                    f'base {name!r} sets readFirst false, and check passes a read-first block: {problems}')


if __name__ == '__main__':
    unittest.main()
