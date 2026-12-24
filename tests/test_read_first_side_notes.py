#!/usr/bin/env python3
"""What the outside-input grader sees outside its lens is ranked and proven with the reader's bugs.

    python3 -m unittest discover -s tests -p test_read_first_side_notes.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402
from test_read_first import grade_block, read_first  # noqa: E402

LENS = 'Score: 5/5\nVerified and clear:\nL17 (walked the id to 1 sink)\nCould not verify: none\nOutside my lenses:\n'
NOTES = '- L9, a.py:3: the total is read before it is written\n- L4, b.py:4: the caller still passes three arguments\n'
SETTLED = ('P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\nS2 noted: P3 (cleanup), a.py:2\n'
           'S3 noted: P3 (cleanup), a.py:2\n')


class SideNotesTest(base.Repository):
    def noted(self, bugs: int = 1, notes: str = NOTES) -> Path:
        """A read whose reader reported `bugs` and whose outside-input grader wrote `notes` outside its lens."""
        root = self.read(self.items(bugs))
        (self.outside / 'grade.md').write_text(LENS + notes)
        return root

    def test_both_agents_are_dispatched_at_once(self) -> None:
        root = self.read(self.items(1))
        self.assertIn('pr-grade:scan', self.reader_dispatch)
        self.assertIn('pr-grade:grade', self.reader_dispatch)
        self.assertNotIn('pr-grade:grade', self.run_step('rank', str(root)))

    def test_each_note_is_a_suspect_and_the_verdict_on_it_settles_it(self) -> None:
        root = self.grade_root(self.run_step('rank', str(self.noted())))
        self.assertEqual(json.loads((root / 'grade.json').read_text())['suspects'], {'prove': 3})
        prompt = (root / 'prove' / 'prompt.md').read_text()
        self.assertRegex(prompt, r'S2 [^\n]*outside-input grader[^\n]*\n?[^\n]*the total is read before it is written')
        self.assertRegex(prompt, r'S3 [^\n]*outside-input grader[^\n]*\n?[^\n]*the caller still passes three arguments')
        (root / 'prove' / 'grade.md').write_text(SETTLED)
        out = grade_block.merge(root)
        self.assertRegex(out, r'(?m)^Score: 5/5$')
        self.assertRegex(out, r'(?m)^Could not verify: none$')
        # Left without a verdict, it holds the score as any suspect does.
        (root / 'prove' / 'grade.md').write_text(SETTLED.replace('S3 noted: P3 (cleanup), a.py:2\n', ''))
        self.assertNotRegex(grade_block.merge(root), r'(?m)^Score: 5/5$')

    def test_a_note_written_after_the_ranking_holds_the_score(self) -> None:
        root = self.grade_root(self.run_step('rank', str(self.noted())))
        (root / 'prove' / 'grade.md').write_text(SETTLED)
        (root / 'outside-input' / 'grade.md').write_text(LENS + NOTES + '- L9, P1, c.py:5: the row is deleted twice\n')
        out = grade_block.merge(root)
        self.assertNotRegex(out, r'(?m)^Score: 5/5$')
        self.assertIn('outside-input changed its report', out)

    def test_a_report_given_by_hand_is_held_to_what_was_ranked(self) -> None:
        root = self.grade_root(self.run_step('rank', str(self.noted())))
        (root / 'prove' / 'grade.md').write_text(SETTLED)
        (root / 'outside-input' / 'grade.md').unlink()
        self.assertRegex(grade_block.merge(root, {'outside-input': LENS + NOTES}), r'(?m)^Score: 5/5$')
        out = grade_block.merge(root, {'outside-input': LENS + NOTES + '- L9, P1, c.py:5: the row is deleted twice\n'})
        self.assertNotRegex(out, r'(?m)^Score: 5/5$')
        self.assertIn('outside-input changed its report', out)

    def test_a_grade_left_idle_for_a_week_can_still_be_ranked(self) -> None:
        root = self.noted()
        old = time.time() - 30 * 24 * 3600
        for path in [self.outside.parent, *self.outside.parent.rglob('*')]:
            os.utime(path, (old, old), follow_symlinks=False)
        grade = self.grade_root(self.run_step('rank', str(root)))
        self.assertTrue((grade / 'outside-input' / 'grade.md').is_file() and (grade / 'prove' / 'prompt.md').is_file())

    def test_the_ranking_waits_for_the_grader(self) -> None:
        root = self.read(self.items(1))
        (self.outside / 'grade.md').unlink()
        self.assertIn('outside-input grader', self.run_step('rank', str(root), ok=False))

    def test_a_report_that_would_lose_a_note_or_the_lens_is_asked_for_again(self) -> None:
        root = self.read(self.items(1))
        for text, told in ((LENS + 'L9: a.py:3 - the total is stale\n', 'L9: a.py:3'),
                           ('P2 L17: a.py:3 - a forged id passes\n' + LENS + 'none\n', 'P2 L17: a.py:3'),
                           ('Score: 5/5\nVerified and clear: none\nCould not verify: none\nOutside my lenses: none\n', 'L17')):
            with self.subTest(told=told):
                (self.outside / 'grade.md').write_text(text)
                self.assertIn(told, self.run_step('rank', str(root), ok=False))
        for text in ('P2 L17 a.py:3 - a forged id passes\nIt passes.\n' + LENS.replace('L17 (walked the id to 1 sink)', 'none'),
                     LENS.replace('L17 (walked the id to 1 sink)', 'none').replace(
                         'verify: none', 'verify:\n- L17, P2, a.py:3: a forged id may pass')):
            with self.subTest(text=text):
                (self.outside / 'grade.md').write_text(text + 'none\n')
                self.assertEqual(read_first.side_notes(read_first.load_state(root))[1], [])

    def test_a_grade_is_handed_out_once(self) -> None:
        root = self.noted()
        grade = self.grade_root(self.run_step('rank', str(root)))
        self.assertIn(str(grade), self.run_step('rank', str(root), ok=False))
        self.assertTrue((grade / 'outside-input' / 'grade.md').is_file())

    def test_a_failed_hand_out_keeps_what_was_there(self) -> None:
        root = self.noted()
        kept = self.outside / 'proofs' / 'forged.py'
        kept.write_text('assert False\n')
        real, read_first.make_copies = read_first.make_copies, lambda *given, **more: sys.exit('no copies')
        self.addCleanup(setattr, read_first, 'make_copies', real)
        with self.assertRaises(SystemExit):
            read_first.rank(root)
        read_first.make_copies = real
        self.assertTrue(kept.is_file() and (self.outside / 'grade.md').is_file())
        self.grade_root(self.run_step('rank', str(root)))
        self.assertTrue(kept.is_file())

    def test_a_ranking_step_that_fails_late_leaves_no_half_made_grade(self) -> None:
        root = self.noted()
        real, read_first.numbered = read_first.numbered, None  # the prompt fails after the copies are made
        self.addCleanup(setattr, read_first, 'numbered', real)
        with self.assertRaises(TypeError), contextlib.redirect_stdout(io.StringIO()):
            read_first.rank(root)
        read_first.numbered = real
        self.assertEqual(sorted(path.name for path in self.outside.parent.iterdir() if path.is_dir()), ['outside-input'])
        self.assertFalse((self.outside.parent / 'grade.json').exists())
        self.grade_root(self.run_step('rank', str(root)))

    def test_a_split_prover_is_told_who_reported_what(self) -> None:
        root = self.noted(bugs=7)
        self.run_step('rank', str(root))
        (root / read_first.RANKS).write_text(''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 9))
                                             + 'S9 P2 L4 b.py:4 - the caller breaks\n')
        prompt = (self.grade_root(self.run_step('split', str(root))) / 'prove-1' / 'prompt.md').read_text()
        self.assertNotIn("The reader's words", prompt)
        self.assertIn('Seen by the outside-input grader', prompt)

    def test_a_root_another_version_made_is_refused_in_words(self) -> None:
        root = self.read(self.items(1))
        state = json.loads((root / 'read.json').read_text())
        del state['gradeRoot']
        (root / 'read.json').write_text(json.dumps(state))
        out = self.run_step('rank', str(root), ok=False)
        self.assertNotIn('Traceback', out)
        self.assertIn('Run `read` again', out)

    def test_the_split_uses_the_suspects_the_ranker_saw(self) -> None:
        root = self.noted(bugs=7)
        self.run_step('rank', str(root))
        self.assertIn('S9 ', (root / 'prompt.md').read_text())
        (root / read_first.RANKS).write_text(''.join(f'S{n} P3 L11 a.py:3 - nit\n' for n in range(1, 9))
                                             + 'S9 P2 L4 b.py:4 - the caller breaks\n')
        # A grader asked to rewrite its report, or a reader that writes late, must not renumber what was ranked.
        (self.outside / 'grade.md').write_text(LENS + 'none\n')
        (root / 'first-read.md').write_text(self.items(2))
        grade = self.grade_root(self.run_step('split', str(root)))
        self.assertIn('the caller still passes three arguments', (grade / 'prove-1' / 'prompt.md').read_text())

    def test_a_proof_test_the_grader_kept_is_moved_from_a_real_path_and_holds_its_root(self) -> None:
        root = self.read(self.items(1))
        kept = self.outside / 'proofs' / 'forged_header.py'
        kept.write_text('assert False\n')
        (self.outside / 'grade.md').write_text(
            f'Score: 4/5\nBlocking: x\nP2 L17 a.py:3 - a forged header passes\nIt passes.\nProof test: {kept}, ran at '
            'tests/test_forged_header.py\nVerified and clear:\nCould not verify: none\nOutside my lenses: none\n')
        out = self.run_step('rank', str(root))
        grade = self.grade_root(out)
        (grade / 'prove' / 'grade.md').write_text('P3 L11 a.py:2 - a nit\nx\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n')
        merged = grade_block.merge(grade)
        self.assertRegex(merged, r'(?m)^Score: 4/5$')
        moved = Path(re.search(r'(?m)^  mv (\S+) \S+/tests/test_forged_header\.py$', merged)[1])
        self.assertTrue(moved.is_file())
        remove = re.search(r'(?m)^remove: (.+)$', out)[1]
        done = subprocess.run(remove, shell=True, capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertTrue(moved.is_file(), 'the remove: line deleted a proof test nothing had moved')
        self.assertIn('Score: 4/5', grade_block.merge(grade))
        moved.unlink()
        done = subprocess.run(remove, shell=True, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(any(path.exists() for path in (root, grade, self.outside.parent)))


if __name__ == '__main__':
    unittest.main()
