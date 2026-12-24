#!/usr/bin/env python3
"""A rank step killed while it makes the provers' copies must still be runnable again."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_read_first as base  # noqa: E402


class KilledHandOutTest(base.Repository):
    def test_a_rank_killed_during_the_clone_can_be_run_again(self) -> None:
        root = self.read(self.items(1))
        shim = Path(self.tmp.name) / 'shim'
        shim.mkdir()
        # A git that ends the rank step, as a tool timeout does, while it clones the prover's copy.
        (shim / 'git').write_text('#!/bin/sh\ncase "$*" in *clone*/prove/repo*) kill -TERM $PPID; exit 1;; esac\n'
                                  f'exec {shutil.which("git")} "$@"\n')
        (shim / 'git').chmod(0o755)
        killed = subprocess.run([sys.executable, str(base.SCRIPTS / 'read_first.py'), 'rank', str(root)], cwd=self.root,
                                capture_output=True, text=True,
                                env={**os.environ, 'PATH': f"{shim}{os.pathsep}{os.environ['PATH']}"})
        self.assertNotEqual(killed.returncode, 0)
        self.assertTrue((self.outside.parent / 'prove').is_dir(), 'the kill left nothing to clear, so this proves nothing')
        self.grade_root(self.run_step('rank', str(root)))

    def test_a_grade_says_it_was_handed_out_only_once_its_prompts_are_written(self) -> None:
        root = self.read(self.items(1))
        # The rank step ends the moment it writes a prompt, with no handler run.
        code = ('import os, sys; sys.path.insert(0, sys.argv[1]); import read_first; from pathlib import Path; '
                'read_first.dispatch = lambda *given: os._exit(9); read_first.rank(Path(sys.argv[2]))')
        killed = subprocess.run([sys.executable, '-c', code, str(base.SCRIPTS), str(root)], cwd=self.root, capture_output=True)
        self.assertEqual(killed.returncode, 9, killed.stderr)
        grade = self.grade_root(self.run_step('rank', str(root)))
        self.assertTrue((grade / 'prove' / 'prompt.md').is_file())
        self.assertTrue((grade / 'outside-input' / 'grade.md').is_file(), 'clearing up took the outside-input report')


if __name__ == '__main__':
    unittest.main()
