#!/usr/bin/env python3
"""A prep whose cleanup cannot read its own proof root still shows the fault that stopped the prep."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PREP = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts/grade_prep.py'
spec = importlib.util.spec_from_file_location('_proof_grade_prep', PREP)
grade_prep = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = grade_prep
spec.loader.exec_module(grade_prep)


@unittest.skipIf(not hasattr(os, 'geteuid') or os.geteuid() == 0, 'mode 000 does not stop this user')
class PrepCleanupUnreadableRootTest(unittest.TestCase):
    def test_the_interrupt_survives_a_cleanup_that_cannot_read_the_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, temp = Path(tmp).resolve() / 'r', Path(tmp).resolve() / 'tmp'
            repo.mkdir()
            temp.mkdir()

            def git(*args: str) -> None:
                subprocess.run(['git', '-C', str(repo), '-c', 'user.email=a@b', '-c', 'user.name=a', *args],
                               check=True, capture_output=True)

            git('init', '-q', '-b', 'main')
            (repo / 'app.py').write_text('x = 1\n')
            git('add', '-A')
            git('commit', '-qm', 'base')
            (repo / 'app.py').write_text('x = 2\n')
            git('add', '-A')
            git('commit', '-qm', 'head')
            shut: list[Path] = []

            def interrupted(*_args, **_kwargs):
                marker = next(temp.glob('pr-grade-proof-*')) / '.pr-grade-proof'
                marker.chmod(0)
                shut.append(marker)
                raise KeyboardInterrupt

            old = os.getcwd()
            os.chdir(repo)
            raised: BaseException | None = None
            try:
                with mock.patch.object(grade_prep.ambient, 'report', interrupted), \
                        mock.patch.object(tempfile, 'tempdir', str(temp)), \
                        mock.patch.object(sys, 'argv', ['grade_prep.py', '--base', 'HEAD~1']), \
                        contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    try:
                        grade_prep.main()
                    except BaseException as error:  # noqa: BLE001
                        raised = error
            finally:
                os.chdir(old)
                for marker in shut:
                    marker.chmod(0o600)
            self.assertTrue(shut, f'the prep never reached the injected interrupt: {raised!r}')
            self.assertIsInstance(raised, KeyboardInterrupt,
                                  f'the cleanup replaced the interrupt with {type(raised).__name__}: {raised}')


if __name__ == '__main__':
    unittest.main()
