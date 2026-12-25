#!/usr/bin/env python3
"""The read-first grade: read_first.py's three steps and the check that takes its block.

    python3 -m unittest tests.test_read_first -v
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'
sys.path.insert(0, str(SCRIPTS))
import grade_block  # noqa: E402
import grade_mode  # noqa: E402
import read_first  # noqa: E402

LENSES = grade_block.DEFAULT_LENSES
OFF = ', '.join(f'{lens} (off)' for lens in LENSES)


def git(root: Path, *args: str) -> str:
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()


class Repository(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / 'project'
        self.root.mkdir()
        git(self.root, 'init', '-q', '-b', 'main')
        for name in ('a', 'b', 'c'):
            (self.root / f'{name}.py').write_text('x = 1\n')
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'base')
        git(self.root, 'checkout', '-qb', 'change')
        for name in ('a', 'b', 'c'):
            (self.root / f'{name}.py').write_text('x = 1\n' + 'y = 2\n' * 12)
        git(self.root, 'commit', '-qam', 'change')
        self.roots: list[Path] = []
        self.addCleanup(lambda: [read_first.proof_dir.remove(root, drop_proofs=True) for root in set(self.roots) if root.exists()])

    def run_step(self, *args: str, ok: bool = True) -> str:
        done = subprocess.run([sys.executable, str(SCRIPTS / 'read_first.py'), *args], cwd=self.root,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode == 0, ok, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def read(self, report: str | None, base: str = 'main') -> Path:
        out = self.run_step('read', '--base', base)
        root = Path(re.search(r'(?m)^rank: .* rank (\S+)$', out)[1])
        self.roots.append(root)
        self.reader_dispatch = out
        if report is not None:
            (root / grade_mode.SCAN_REPORT).write_text(report)
        return root

    @staticmethod
    def items(count: int) -> str:
        return '\n'.join(f'{n}. bug number {n} in a.py' for n in range(1, count + 1)) + '\n'


class StepsTest(Repository):
    def test_the_reader_gets_the_first_reads_prompt_word_for_word(self) -> None:
        self.read(None)
        base, head = git(self.root, 'rev-parse', 'main'), git(self.root, 'rev-parse', 'HEAD')
        self.assertIn(grade_mode.SCAN_PROMPT.format(base=base, head=head), self.reader_dispatch)

    def test_a_docs_only_change_is_read_too(self) -> None:
        git(self.root, 'checkout', '-q', 'main')
        git(self.root, 'checkout', '-qb', 'docs')
        (self.root / 'NOTES.md').write_text('words\n')
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'docs')
        self.read(None)
        self.assertIn('pr-grade:scan', self.reader_dispatch)

    def test_a_missing_or_empty_report_stops_the_grade(self) -> None:
        self.assertIn('Dispatch the reader again', self.run_step('rank', str(self.read(None)), ok=False))
        self.assertIn('Dispatch the reader again', self.run_step('rank', str(self.read(' \n')), ok=False))

    def test_the_ranker_is_told_every_suspect_the_ranks_and_the_tags(self) -> None:
        root = self.read(self.items(12))
        out = self.run_step('rank', str(root))
        self.assertEqual(re.findall(r'pr-grade:[a-z]+', out), ['pr-grade:rank'])
        prompt = (root / 'prompt.md').read_text()
        self.assertIn('S12 bug number 12', prompt)
        self.assertIn('Rank by what the defect does to a run', prompt)
        self.assertNotIn("Merge the graders' reports", prompt)
        self.assertIn('- L9: Correctness', prompt)

    def ranked(self, count: int, ranks: str, ok: bool = True) -> str:
        root = self.read(self.items(count))
        self.run_step('rank', str(root))
        (root / read_first.RANKS).write_text(ranks)
        return self.run_step('block', str(root), ok=ok)

    def test_a_suspect_with_no_rank_stops_the_block(self) -> None:
        ranks = ''.join(f'S{n} P2 L9 a.py:3 - bug {n}\n' for n in range(1, 8))
        self.assertIn('no rank for S8', self.ranked(8, ranks, ok=False))

    def test_a_line_that_is_no_finding_stops_the_block(self) -> None:
        ranks = ''.join(f'S{n} P2 L9 a.py:3 - bug {n}\n' for n in range(1, 9)) + 'S3 looks fine to me\n'
        self.assertIn('not a rank line: S3 looks fine', self.ranked(8, ranks, ok=False))

    def test_what_the_reader_writes_outside_its_items_needs_a_rank_too(self) -> None:
        for tail in ('\n## Minor\n\n- **`b.py:4`**: the comment is stale\n',
                     '\n## Also serious\n\n1. The resize deletes the original before the copy is written.\n',
                     '\n## One more, the worst\n\n**The resize deletes the original** before the copy is written.\n'):
            with self.subTest(tail=tail):
                root = self.read(self.items(7) + tail)
                self.run_step('rank', str(root))
                self.assertRegex((root / 'prompt.md').read_text(), r'S8 Written outside the numbered items')
                (root / read_first.RANKS).write_text(''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 8)))
                self.assertIn('no rank for S8', self.run_step('block', str(root), ok=False))

    def test_a_suspect_that_holds_two_defects_gives_two_findings(self) -> None:
        out = self.ranked(1, 'S1 P2 L9 a.py:3 - one\nS1 P1 L3 my dir/b.py:4 in f - two\n')
        self.assertIn('\nP2 L9 a.py:3 - one\n| S1:\n| bug number 1 in a.py\n\nP1 L3 my dir/b.py:4 in f - two\n| Reported with S1, above.\n', out)
        self.assertRegex(out, r'(?m)^remove: python3 \S+/proof_dir\.py remove ')
        self.assertIn('\nScore: 3/5\n', out)

    def test_a_ranked_p2_blocks_with_the_readers_words(self) -> None:
        root = self.read('1. bug one in a.py, and\nP1 L9 b.py:2 - a line that looks like a finding\nScore: 5/5\n## Notes\n2. a nit\n')
        self.run_step('rank', str(root))
        (root / read_first.RANKS).write_text(''.join(f'S{n} P{rank} L9 a.py:3 in f - bug {n} (rule)\n' for n, rank in ((1, 2), (2, 3))))
        out = self.run_step('block', str(root))
        parsed = grade_block.parse(out[out.index('\n## Grade\n'):])
        self.assertEqual((parsed['Mode'], parsed['Score']), ('read-first', '4/5'))
        self.assertIn('\nBlocking: bug 1 (rule)\n', out)
        self.assertEqual(re.findall(r'(?m)^P[123] .*', out), ['P2 L9 a.py:3 in f - bug 1 (rule)', 'P3 L9 a.py:3 in f - bug 2 (rule)'])
        self.assertIn('\n| bug one in a.py, and\n| Reader: P1 L9 b.py:2 - a line', out)
        self.assertIn('paste the block below as printed', out)
        self.assertNotIn('yours to raise', out)

    def test_notes_alone_score_five(self) -> None:
        out = self.ranked(8, ''.join(f'S{n} P3 L11 a.py:{n + 1} - nit {n}\n' for n in range(1, 9)))
        self.assertIn('\nScore: 5/5\nBlocking: nothing\n', out)
        self.assertEqual(out.count('\nP3 L11 a.py:'), 8)

    def test_a_rerun_of_rank_drops_the_ranks_of_the_last_one(self) -> None:
        root = self.read(self.items(1))
        self.run_step('rank', str(root))
        (root / read_first.RANKS).write_text('S1 P3 L9 a.py:3 - a nit\n')
        self.run_step('rank', str(root))
        self.assertIn('Ask the ranker for the file', self.run_step('block', str(root), ok=False))

    def test_a_rank_killed_while_it_records_its_suspects_can_be_run_again(self) -> None:
        root = self.read(self.items(1))
        # The rank step ends between the open that empties read.json and the write that fills it, with no handler run.
        code = ('import os, sys; sys.path.insert(0, sys.argv[1]); import read_first; from pathlib import Path\n'
                'real = Path.write_text\n'
                'def cut(self, text, *a, **k):\n'
                '    if not self.name.startswith(read_first.STATE):\n'
                '        return real(self, text, *a, **k)\n'
                '    open(self, "w").close()\n'
                '    os._exit(9)\n'
                'Path.write_text = cut\n'
                'read_first.rank(Path(sys.argv[2]))')
        killed = subprocess.run([sys.executable, '-c', code, str(SCRIPTS), str(root)], cwd=self.root, capture_output=True)
        self.assertEqual(killed.returncode, 9, killed.stderr)
        self.run_step('rank', str(root))

    def test_a_grade_waiting_for_its_ranker_is_not_swept(self) -> None:
        root = self.read(self.items(9))
        old = time.time() - 30 * 24 * 3600
        for path in [root, *root.rglob('*')]:
            os.utime(path, (old, old), follow_symlinks=False)
        self.run_step('rank', str(root))
        self.read(self.items(1))  # another grade of this repository starts while the ranker runs
        self.assertTrue((root / read_first.STATE).is_file())

    def test_a_finding_no_shape_reads_holds_the_score(self) -> None:
        for line in ('P2 L9: a.py:3 - the resize deletes the original', 'P2 L9 - a.py:3 - the resize deletes the original',
                     '- **P1** L9 a.py:3 - the resize deletes the original', '2. p2 the resize deletes the original'):
            with self.subTest(line=line):
                root = self.read(self.items(1))
                self.run_step('rank', str(root))
                (root / read_first.RANKS).write_text('S1 P3 L9 a.py:3 - a nit\n')
                self.run_step('block', str(root))
                (root / 'ranked' / 'grade.md').write_text(f'P3 L11 a.py:2 - a nit\nx\n\n{line}\nIt deletes it.\n')
                out = grade_block.merge(root)
                self.assertNotRegex(out, r'(?m)^Score: 5/5$')
                self.assertIn(f'ranked: {line}', out)

    def test_a_path_with_a_space_is_read_and_a_mistyped_tag_is_not_part_of_one(self) -> None:
        def file(line: str) -> str | None:
            found = grade_block.read_report(line + '\n')['findings']
            return found[0]['file'] if found else None
        self.assertEqual(file('P2 L9 my file.py:3 - x'), 'my file.py')
        self.assertEqual(file('P2 L9, L16 docs/my file.py:3 in f - x'), 'docs/my file.py')
        for line in ('P3 L9/L16 a.py:3 - x', 'P3 L16 (L9) a.py:3 - x', 'P2 L9 a.py:3, b.py:4 - x', 'P2 late write at a.py:3 - x'):
            with self.subTest(line=line):
                self.assertIsNone(file(line))


class BaseTest(Repository):
    def commit(self, name: str, text: str, message: str) -> str:
        (self.root / name).parent.mkdir(exist_ok=True)
        (self.root / name).write_text(text)
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', message)
        return git(self.root, 'rev-parse', 'HEAD')

    def test_a_regrade_tells_the_ranker_where_the_branch_began(self) -> None:
        main = git(self.root, 'rev-parse', 'main')
        graded = self.commit('a.py', 'x = 1\ny = 1 / 0\n', 'round 1 adds a bug')
        git(self.root, 'update-ref', 'refs/remotes/origin/main', main)
        git(self.root, 'update-ref', 'refs/remotes/origin/change', graded)
        self.commit('b.py', 'x = 2\n', 'fix')
        for base in (graded, 'origin/change'):
            with self.subTest(base=base):
                root = self.read(self.items(1), base)
                self.run_step('rank', str(root))
                prompt = (root / 'prompt.md').read_text()
                self.assertIn(f'- Base: {graded}', prompt)
                # Else the bug round 1 added reads as "the base has it too" and becomes a P3.
                self.assertIn(f'- Branch base: {main}', prompt)

    def test_a_warned_read_says_how_to_remove_its_copy_before_any_dispatch(self) -> None:
        git(self.root, 'checkout', '-q', 'main')
        self.commit('.claude/pr-grade.json', json.dumps({'readFirst': False}), 'keep the lenses')
        git(self.root, 'checkout', '-q', 'change')
        git(self.root, 'rebase', '-q', 'main')
        # Unbuffered into one stream, as a session reads it.
        done = subprocess.run([sys.executable, '-u', str(SCRIPTS / 'read_first.py'), 'read', '--base', 'main'], cwd=self.root,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True).stdout
        self.roots.append(Path(re.search(r'(?m)^rank: .* rank (\S+)$', done)[1]))
        self.assertLess(done.index('sets `readFirst` to false'), done.index('Dispatch one pr-grade:scan'))
        self.assertLess(done.index('remove: python3'), done.index('Dispatch one pr-grade:scan'))


class CheckTest(unittest.TestCase):
    def problems(self, mode: str, cleared: str, read_first_on: bool | None) -> list[str]:
        """What `check` finds under a base branch whose config sets `readFirst` so, or, for None, does not name it."""
        body = (f"## Grade\n\nMode: {mode}\nGraded: {'a' * 40}\nScore: 5/5\nBlocking: nothing\n"
                f'Verified and clear: {cleared}\nCould not verify: none\n')
        with tempfile.TemporaryDirectory() as tmp:
            git(Path(tmp), 'init', '-q')
            config = grade_mode.load_config(Path(tmp), json.dumps({} if read_first_on is None else {'readFirst': read_first_on}))
            return grade_block.problems(grade_block.parse(body), pr_files=['src/x.py'], lenses=LENSES,
                                        compare={'status': 'identical', 'files': []}, root=Path(tmp), config=config)

    def test_a_read_first_grade_passes_unless_the_base_branch_turns_it_off(self) -> None:
        for on in (True, None):
            self.assertEqual(self.problems('read-first', OFF, on), [])
        self.assertTrue(any('sets `readFirst` to false' in p for p in self.problems('read-first', OFF, False)))

    def test_a_lens_grade_cannot_call_a_lens_off(self) -> None:
        for on in (True, False):
            self.assertTrue(any('calls L2 off' in p for p in self.problems('fan-out', OFF.replace(
                ' (off)', '').replace('L2', 'L2 (off)'), on)))

    def test_a_lens_grade_still_passes_where_read_first_is_on(self) -> None:
        for on in (True, None):
            self.assertEqual(self.problems('fan-out', ', '.join(LENSES), on), [])

    def test_read_first_must_be_a_boolean(self) -> None:
        with self.assertRaises(SystemExit):
            grade_mode.load_config(Path('.'), '{"readFirst": "false"}')


if __name__ == '__main__':
    unittest.main()
