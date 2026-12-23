"""A P2 finding whose lens tag is followed by punctuation must still count, not vanish from the merge."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402

SUSPECTS = 'P3 L11 a.py:2 - a nit\nx\n\n{}\n\nSuspects:\nS1 noted: P3 (cleanup), a.py:2\n'


class TaggedFindingDroppedTest(base.Repository):
    def test_a_provers_p2_is_counted_however_its_lens_tag_is_punctuated(self) -> None:
        # A second bug the prover's proof ran into, so no `Suspects:` line names it.
        for line in ('P2 L9: a.py:3 - the resize deletes the original',
                     'P2 L9 - a.py:3 - the resize deletes the original',
                     'P2 L9 (correctness) a.py:3 - the resize deletes the original',
                     '- **P1** L9 a.py:3 - the resize deletes the original', '2. p2 the resize deletes the original'):
            with self.subTest(line=line):
                root = self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))
                (root / 'prove' / 'grade.md').write_text(SUSPECTS.format(line + '\nIt deletes it.'))
                out = base.grade_block.merge(root)
                self.assertNotRegex(out, r'(?m)^Score: 5/5$', 'the P2 is dropped and the change scores 5/5')
                self.assertNotIn('Blocking: nothing', out)
                self.assertIn(f'prove: {line}', out)

    def test_a_rank_inside_a_sentence_or_a_fence_is_no_finding(self) -> None:
        for line in ('Not a P2, since nothing calls it.', 'P1s were looked for.', '```\nP2 printed by the run\n```'):
            with self.subTest(line=line):
                root = self.grade_root(self.run_step('rank', str(self.read(self.items(1)))))
                (root / 'prove' / 'grade.md').write_text(SUSPECTS.format(line))
                self.assertRegex(base.grade_block.merge(root), r'(?m)^Score: 5/5$')


if __name__ == '__main__':
    unittest.main()
