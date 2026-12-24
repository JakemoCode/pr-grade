"""The P3 cases: predates without a test, a repository's own L17, a silent outside grader, and the
`noted` verdict in a lens grade."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402

SETTLED = 'P3 L11 a.py:2 - a nit\nIt repeats.\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n'


class NotesTest(base.Repository):
    def outside(self) -> Path:
        (self.root / 'web.py').write_text("host = request.headers['Referer']\n")
        base.git(self.root, 'add', '.')
        base.git(self.root, 'commit', '-qm', 'more')
        return self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))

    def test_predates_with_no_test_is_said_to_have_none(self) -> None:
        root = self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))
        (root / 'prove' / 'grade.md').write_text(
            'P3 L9 a.py:3 - it breaks\nThe base has it.\n\nSuspects:\nS1 predates: P3 (the base has it), a.py:3\n')
        out = base.grade_block.merge(root)
        self.assertNotIn('S1 noted, P3 at a.py:3', out, 'a predates line with no kept test was relabelled noted')

    def test_a_repository_l17_is_not_cleared_by_the_skills_lens(self) -> None:
        (self.root / '.claude').mkdir()
        (self.root / '.claude/pr-grade-lenses.md').write_text('### L1. One\n\n### L17. Money\n\nRounding.\n')
        root = self.outside()
        meta = json.loads((root / 'grade.json').read_text())
        self.assertIn('L17', meta['skipped'], "the repository's L17, which nobody walks, is not written (off)")

    def test_a_silent_outside_grader_is_not_asked_for_suspects(self) -> None:
        root = self.outside()
        (root / 'prove' / 'grade.md').write_text(SETTLED)
        (root / 'outside-input' / 'grade.md').unlink()
        self.assertNotIn('outside-input  (no report)', base.grade_block.merge(root))

    def test_a_lens_grade_still_asks_about_a_noted_line(self) -> None:
        root = self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))
        meta = json.loads((root / 'grade.json').read_text())
        meta.update(mode='subagent', lenses=[], skipped=[], ranks={})
        (root / 'grade.json').write_text(json.dumps(meta))
        (root / 'prove' / 'grade.md').write_text(
            'P3 L9 a.py:3 - it breaks\nNo caller writes it today.\n\nSuspects:\nS1 noted: P2 (x), a.py:3\n')
        out = base.grade_block.merge(root)
        self.assertNotIn('S1 noted, P3 at a.py:3', out,
                         'a lens grade takes a `noted: P2` line as closed; agents/grade.md names three words')

    def test_a_missing_prover_report_names_the_blocking_suspects(self) -> None:
        root = self.read(self.items(8))
        self.run_step('rank', str(root))
        (root / base.read_first.RANKS).write_text(''.join(f'S{n} P1 L9 a.py:{n} - breaks {n}\n' for n in range(1, 9)))
        out = base.grade_block.merge(self.grade_root(self.run_step('split', str(root))))
        self.assertNotIn('Blocking: nothing', out, 'seven P1s with no report read as blocking nothing')


if __name__ == '__main__':
    unittest.main()
