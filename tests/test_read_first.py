#!/usr/bin/env python3
"""The read-first grade: read_first.py's three steps, the merge of its reports, and the check that takes its block.

    python3 -m unittest tests.test_read_first -v
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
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
        self.addCleanup(lambda: [read_first.proof_dir.remove(root, drop_proofs=True) for root in self.roots])

    def run_step(self, *args: str, ok: bool = True) -> str:
        done = subprocess.run([sys.executable, str(SCRIPTS / 'read_first.py'), *args], cwd=self.root,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode == 0, ok, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def read(self, report: str | None) -> Path:
        out = self.run_step('read', '--base', 'main')
        root = Path(re.search(r'(?m)^rank: .* rank (\S+)$', out)[1])
        self.roots.append(root)
        self.reader_dispatch = out
        if report is not None:
            (root / grade_mode.SCAN_REPORT).write_text(report)
        return root

    def grade_root(self, out: str) -> Path:
        root = Path(re.search(r'(?m)^merge: .* merge (\S+)$', out)[1])
        self.roots.append(root)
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

    def test_a_short_report_goes_to_one_agent_that_ranks_and_proves(self) -> None:
        out = self.run_step('rank', str(self.read(self.items(read_first.SPLIT_ABOVE))))
        root = self.grade_root(out)
        meta = json.loads((root / 'grade.json').read_text())
        self.assertEqual(meta['suspects'], {'prove': read_first.SPLIT_ABOVE})
        prompt = (root / 'prove' / 'prompt.md').read_text()
        self.assertIn('rank every suspect, then prove', prompt)
        self.assertIn('S6 bug number 6', prompt)
        self.assertIn('Rank by what the defect does to a run', prompt)
        self.assertNotIn("Merge the graders' reports", prompt)
        self.assertIn('- L9: Correctness', prompt)

    def test_a_long_report_is_ranked_before_any_prover_runs(self) -> None:
        root = self.read(self.items(read_first.SPLIT_ABOVE + 1))
        out = self.run_step('rank', str(root))
        self.assertNotIn('merge:', out)
        self.assertIn('rank only', (root / 'prompt.md').read_text())

    def ranked(self, count: int, ranks: str, ok: bool = True) -> str:
        root = self.read(self.items(count))
        self.run_step('rank', str(root))
        (root / read_first.RANKS).write_text(ranks)
        return self.run_step('split', str(root), ok=ok)

    def test_a_suspect_with_no_rank_stops_the_split(self) -> None:
        ranks = ''.join(f'S{n} P2 L9 a.py:3 - bug {n}\n' for n in range(1, 7))
        self.assertIn('no rank for S7', self.ranked(7, ranks, ok=False))

    def test_a_line_that_is_no_finding_stops_the_split(self) -> None:
        ranks = ''.join(f'S{n} P2 L9 a.py:3 - bug {n}\n' for n in range(1, 8)) + 'S3 looks fine to me\n'
        self.assertIn('not a rank line: S3 looks fine', self.ranked(7, ranks, ok=False))

    def test_provers_get_six_at_most_with_each_files_defects_together(self) -> None:
        ranks = [f'S{n} P2 L9 {"a" if n <= 5 else "b"}.py:3 - bug {n}' for n in range(1, 10)]
        ranks += ['S9 P1 L3 b.py:4 - a second defect in one item', 'S10 P3 L11 c.py:2 in f - a nit']
        root = self.grade_root(self.ranked(10, '\n'.join(ranks) + '\n'))
        meta = json.loads((root / 'grade.json').read_text())
        self.assertEqual(meta['suspects'], {'prove-1': 5, 'prove-2': 5})
        self.assertNotIn('b.py:3', (root / 'prove-1' / 'prompt.md').read_text())
        self.assertIn('S5 ranked P1 L3 b.py:4 - a second defect in one item', (root / 'prove-2' / 'prompt.md').read_text())
        self.assertIn('P3 L11 c.py:2 in f - a nit', (root / 'ranked' / 'grade.md').read_text())

    def test_bugs_listed_after_the_numbered_ones_need_a_rank_too(self) -> None:
        tail = '\n## Minor\n\n- **`b.py:4`**: the comment is stale\n'
        out = self.run_step('rank', str(self.read(self.items(2) + tail)))
        root = self.grade_root(out)
        self.assertEqual(json.loads((root / 'grade.json').read_text())['suspects'], {'prove': 3})
        self.assertRegex((root / 'prove' / 'prompt.md').read_text(), r'S3 Written outside the numbered items')
        long = self.read(self.items(7) + tail)
        self.run_step('rank', str(long))
        (long / read_first.RANKS).write_text(''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 8)))
        self.assertIn('no rank for S8', self.run_step('split', str(long), ok=False))

    def test_a_remark_outside_the_items_is_answered_none_and_leaves_no_note(self) -> None:
        remark = 'I read the code only.\n\n{}\n## Note\n\nNothing was run.\n'
        root = self.grade_root(self.run_step('rank', str(self.read(remark.format(self.items(1))))))
        self.assertIn('Nothing was run.', (root / 'prove' / 'prompt.md').read_text())
        noted = 'P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n'
        (root / 'prove' / 'grade.md').write_text(noted)
        self.assertNotRegex(grade_block.merge(root), r'(?m)^Score: 5/5$')
        (root / 'prove' / 'grade.md').write_text(noted + 'S2 none: an opening line and a note on what was run\n')
        out = grade_block.merge(root)
        self.assertRegex(out, r'(?m)^Score: 5/5$')
        self.assertEqual(out.count('\nP3 '), 1)
        # Six items and a remark still go to one agent, and a ranker answers the remark the same way.
        self.assertIn('merge:', self.run_step('rank', str(self.read(remark.format(self.items(6))))))
        ranks = ''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 8))
        long = self.read(remark.format(self.items(7)))
        self.run_step('rank', str(long))
        (long / read_first.RANKS).write_text(ranks + 'S8 none - a remark\n')
        self.grade_root(self.run_step('split', str(long)))

    def test_a_numbered_suspect_cannot_be_answered_none(self) -> None:
        ranks = ''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 7))
        self.assertIn('no rank for S7', self.ranked(7, ranks + 'S7 none - nothing here\n', ok=False))
        root = self.grade_root(self.run_step('rank', str(self.read('Two items.\n\n' + self.items(1)))))
        (root / 'prove' / 'grade.md').write_text('Suspects:\nS1 none: nothing here\nS2 none: an opening line\n')
        self.assertNotRegex(grade_block.merge(root), r'(?m)^Score: 5/5$')

    def test_one_file_with_more_than_six_is_split(self) -> None:
        groups = read_first.batches([{'file': 'a.py', 'n': n} for n in range(14)])
        self.assertEqual([len(group) for group in groups], [6, 6, 2])

    def test_a_prover_cannot_lower_a_rank_it_was_handed(self) -> None:
        for verdict in ('noted: P3 (a note),', 'proven: P3 (a note),', 'noted:', 'predates:', 'proven: P2 (it breaks),'):
            with self.subTest(verdict=verdict):
                root = self.grade_root(self.ranked(7, 'S1 P2 L9 a.py:3 - it breaks\n' + ''.join(
                    f'S{n} P3 L11 a.py:{n} - nit\n' for n in range(2, 8))))
                (root / 'prove-1' / 'grade.md').write_text(
                    f'P3 L9 a.py:3 - it breaks\nHarmless.\n\nSuspects:\nS1 {verdict} a.py:3\n')
                out = grade_block.merge(root)
                self.assertIn('\nScore: 4/5\n', out)
                self.assertIn('S1 was ranked P2 and came back P3', out)

    def test_a_bug_the_base_has_too_is_a_note_only_with_the_test_that_shows_it(self) -> None:
        root = self.grade_root(self.ranked(7, 'S1 P2 L9 a.py:3 - it breaks\n' + ''.join(
            f'S{n} P3 L11 a.py:{n} - nit\n' for n in range(2, 8))))
        report = ('P3 L9 a.py:3 - it breaks\nThe base breaks the same way.\n\nSuspects:\n'
                  'S1 predates: P3 (the base has it), a.py:3\n  Proof test: proofs/refuted/base_test.py\n')
        (root / 'prove-1' / 'grade.md').write_text(report)
        self.assertIn('\nScore: 4/5\n', grade_block.merge(root))
        (root / 'prove-1' / 'proofs' / 'refuted' / 'base_test.py').write_text('assert False\n')
        out = grade_block.merge(root)
        self.assertIn('\nScore: 5/5\n', out)
        self.assertIn('S1 predates the change, P3 at a.py:3', out)

    def test_a_path_with_a_space_is_read_and_a_mistyped_tag_is_not_part_of_one(self) -> None:
        def file(line: str) -> str | None:
            found = grade_block.read_report(line + '\n')['findings']
            return found[0]['file'] if found else None
        self.assertEqual(file('P2 L9 my file.py:3 - x'), 'my file.py')
        self.assertEqual(file('P2 L9, L16 docs/my file.py:3 in f - x'), 'docs/my file.py')
        for line in ('P3 L9/L16 a.py:3 - x', 'P3 L16 (L9) a.py:3 - x', 'P2 L9 a.py:3, b.py:4 - x', 'P2 late write at a.py:3 - x'):
            with self.subTest(line=line):
                self.assertIsNone(file(line))

    def test_all_p3s_need_no_prover_and_score_five(self) -> None:
        out = self.ranked(7, ''.join(f'S{n} P3 L11 a.py:{n + 1} - nit {n}\n' for n in range(1, 8)))
        self.assertNotIn('pr-grade:prove agent per line', out)
        block = grade_block.merge(self.grade_root(out)).split('## Grade', 1)[1]
        self.assertIn('Score: 5/5\n', block)
        self.assertEqual(block.count('\nP3 L11 a.py:'), 7)


class MergeTest(Repository):
    def merged(self, report: str | None, handed: int = 2) -> str:
        self.graded = self.grade_root(self.run_step('rank', str(self.read(self.items(handed)))))
        if report is not None:
            (self.graded / 'prove' / 'grade.md').write_text(report)
        return grade_block.merge(self.graded)

    def test_a_p3_noted_without_a_proof_leaves_five(self) -> None:
        out = self.merged('P3 L11 a.py:2 - a nit\nIt repeats.\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n'
                          'S2 noted: P3 (cleanup), a.py:2\n')
        self.assertIn('\nScore: 5/5\n', out)
        self.assertIn(f'Verified and clear: {OFF}', out)
        self.assertIn('Mode: read-first', out)

    def test_a_p2_cannot_be_noted_away(self) -> None:
        out = self.merged('P2 L9 a.py:2 - wrong\nIt breaks.\n\nSuspects:\nS1 noted: P2 (x), a.py:2\nS2 noted: P3 (y), a.py:2\n')
        self.assertIn('S1 noted, names no P3 finding', out)
        self.assertNotIn('\nScore: 5/5\n', out)

    def test_an_unproven_p2_blocks_and_says_why_with_nothing_left_to_settle(self) -> None:
        out = self.merged('P3 L11 a.py:2 - a nit\nIt repeats.\n\nSuspects:\nS1 could not verify: P2 (wrong state), a.py:3, the '
                          'resize drops the file; the tool is not installed\nS2 noted: P3 (cleanup), a.py:2\n')
        self.assertIn('\nScore: 4/5\n', out)
        self.assertRegex(out, r'Blocking: .*the resize drops the file')

    def test_a_refutation_without_its_test_still_blocks(self) -> None:
        out = self.merged('Suspects:\nS1 refuted: P1 (x), reads fine\nS2 refuted: P2 (x), reads fine\n')
        self.assertIn('\nScore: 3/5\n', out)

    def test_a_refutation_with_its_test_clears(self) -> None:
        self.merged(None)
        (self.graded / 'prove' / 'proofs' / 'refuted' / 'ok_test.py').write_text('assert True\n')
        (self.graded / 'prove' / 'grade.md').write_text(
            'Suspects:\nS1 refuted: P1 (x), y stays 2\n  Proof test: proofs/refuted/ok_test.py\n'
            'S2 refuted: P2 (x), y stays 2\n  Proof test: proofs/refuted/ok_test.py\n')
        self.assertIn('\nScore: 5/5\n', grade_block.merge(self.graded))

    def test_a_prover_that_wrote_no_report_never_scores_five(self) -> None:
        out = self.merged(None)
        self.assertIn('prove S1, S2 (no report)', out)
        self.assertNotIn('\nScore: 5/5\n', out)


class OutsideInputTest(Repository):
    def change(self, line: str, name: str = 'web.py') -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(line + '\n')
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'more')
        return self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))

    def test_a_change_that_reads_outside_input_gets_the_lens(self) -> None:
        root = self.change("host = request.headers['Referer']")
        meta = json.loads((root / 'grade.json').read_text())
        self.assertEqual(meta['groups'], {'prove': [], 'outside-input': ['L17']})
        self.assertNotIn('L17', meta['skipped'])
        prompt = (root / 'outside-input' / 'prompt.md').read_text()
        self.assertIn('### L17. Outside input', prompt)
        self.assertIn('Apply pr-grade lenses L17', prompt)
        self.assertIn('Open each item under `Outside my lenses` with its rank', prompt)
        self.assertNotIn('### L9.', prompt)

    def test_a_change_that_reads_none_or_only_tests_it_does_not(self) -> None:
        for line, name in (('total = price * 2', 'web.py'), ("get('/', headers={})", 'tests/test_web.py'),
                           ('Send the request header.', 'GUIDE.md')):
            with self.subTest(name=name):
                root = self.change(line, name)
                self.assertEqual(json.loads((root / 'grade.json').read_text())['groups'], {'prove': []})
                self.assertIn('L17 (off)', grade_block.merge(root))

    def test_a_name_that_holds_the_word_counts(self) -> None:
        for line in ('<p dangerouslySetInnerHTML={{__html: x}} />', 'go(callbackUrl)', 'go(callback_url)',
                     'const q = searchParams', 'parse(request_body)', 'window.postMessage(x)'):
            with self.subTest(line=line):
                self.assertTrue(read_first.OUTSIDE_INPUT.search(read_first.words(line)))
        for line in ('curl = 1', 'original = 2', 'required = True', 'executor.shutdown()'):
            with self.subTest(line=line):
                self.assertFalse(read_first.OUTSIDE_INPUT.search(read_first.words(line)))

    def test_a_bug_the_lens_saw_outside_its_topic_is_never_dropped(self) -> None:
        root = self.change("host = request.headers['Referer']")
        (root / 'prove' / 'grade.md').write_text('P3 L11 a.py:2 - a nit\nIt repeats.\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n')
        (root / 'outside-input' / 'grade.md').write_text(
            'Score: 5/5\nVerified and clear:\nL17 (walked Referer)\nCould not verify: none\n'
            'Outside my lenses:\n- L9, P1, web.py:1: a missing header crashes the handler\n')
        out = grade_block.merge(root)
        self.assertRegex(out, r'(?m)^Score: 4/5$')
        self.assertRegex(out, r'(?m)^Could not verify: .*a missing header crashes the handler')

    def test_only_a_p3_the_lens_saw_outside_its_topic_leaves_the_score(self) -> None:
        root = self.change("host = request.headers['Referer']")
        (root / 'prove' / 'grade.md').write_text('P3 L11 a.py:2 - a nit\nIt repeats.\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n')
        lens = ('Score: 5/5\nVerified and clear:\nL17 (walked Referer)\nCould not verify: none\n'
                'Outside my lenses:\n- L11, {}a.py:2: it repeats\n')
        for rank, score in (('P3, ', '5/5'), ('P2, ', '4/5'), ('', '4/5')):
            with self.subTest(rank=rank):
                (root / 'outside-input' / 'grade.md').write_text(lens.format(rank))
                self.assertRegex(grade_block.merge(root), rf'(?m)^Score: {score}$')

    def test_the_lens_must_report_and_its_finding_blocks(self) -> None:
        root = self.change("host = request.headers['Referer']")
        (root / 'prove' / 'grade.md').write_text('P3 L11 a.py:2 - a nit\nIt repeats.\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n')
        self.assertNotRegex(grade_block.merge(root), r'(?m)^Score: 5/5$')
        lens = root / 'outside-input' / 'grade.md'
        lens.write_text('Score: 5/5\nBlocking: nothing\nVerified and clear:\nL17 (walked Referer to 1 sink)\nCould not verify: none\n')
        out = grade_block.merge(root)
        self.assertRegex(out, r'(?m)^Score: 5/5$')
        self.assertIn('L17 (walked Referer to 1 sink)', out)
        lens.write_text('Score: 4/5\nBlocking: x\nP2 L17 web.py:1 - a forged Referer passes\nIt passes.\nVerified and clear:\n'
                        'Could not verify: none\n')
        self.assertRegex(grade_block.merge(root), r'(?m)^Score: 4/5$')


class CheckTest(unittest.TestCase):
    def problems(self, mode: str, cleared: str, read_first_on: bool) -> list[str]:
        body = (f"## Grade\n\nMode: {mode}\nGraded: {'a' * 40}\nScore: 5/5\nBlocking: nothing\n"
                f'Verified and clear: {cleared}\nCould not verify: none\n')
        with tempfile.TemporaryDirectory() as tmp:
            git(Path(tmp), 'init', '-q')
            config = grade_mode.load_config(Path(tmp), json.dumps({'readFirst': read_first_on}))
            return grade_block.problems(grade_block.parse(body), pr_files=['src/x.py'], lenses=LENSES,
                                        compare={'status': 'identical', 'files': []}, root=Path(tmp), config=config)

    def test_the_base_branch_must_turn_it_on(self) -> None:
        self.assertEqual(self.problems('read-first', OFF, True), [])
        self.assertTrue(any('does not set `readFirst`' in p for p in self.problems('read-first', OFF, False)))

    def test_a_lens_grade_cannot_call_a_lens_off(self) -> None:
        for on in (True, False):
            self.assertTrue(any('calls L2 off' in p for p in self.problems('fan-out', OFF.replace(
                ' (off)', '').replace('L2', 'L2 (off)'), on)))

    def test_a_lens_grade_still_passes_where_read_first_is_on(self) -> None:
        self.assertEqual(self.problems('fan-out', ', '.join(LENSES), True), [])

    def test_read_first_must_be_a_boolean(self) -> None:
        with self.assertRaises(SystemExit):
            grade_mode.load_config(Path('.'), '{"readFirst": "false"}')


if __name__ == '__main__':
    unittest.main()
