#!/usr/bin/env python3
"""`proof_dir.py remove` refuses a root it cannot read, says nothing was removed, and removes the others on its line.

    python3 -m unittest tests.test_remove_unreadable_root
"""
from __future__ import annotations

import codecs
import locale
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'skills/pr-grade/scripts'
SCRIPT = SCRIPTS / 'proof_dir.py'
sys.path.insert(0, str(SCRIPTS))
import proof_dir  # noqa: E402


class RemoveCase(unittest.TestCase):
    def setUp(self) -> None:
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.base = Path(held.name).resolve()

    def live(self, name: str = 'pr-grade-proof-live1234', marker: bytes = b'repo\nsha\n') -> Path:
        root = self.base / name
        root.mkdir()
        (root / '.pr-grade-proof').write_bytes(marker)
        return root

    def remove(self, *roots: Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), 'remove', *map(str, roots)],
                              env={**os.environ, 'TMPDIR': str(self.base)}, capture_output=True, text=True)


@unittest.skipIf(not hasattr(os, 'geteuid') or os.geteuid() == 0, 'mode 000 does not stop this user')
class UnreadableRootTest(RemoveCase):
    def test_a_root_under_an_unreadable_parent_is_refused_and_the_next_is_removed(self) -> None:
        locked, live = self.base / 'locked', self.live()
        locked.mkdir()
        hidden = locked / 'pr-grade-proof-hide1234'
        locked.chmod(0)
        try:
            run = self.remove(hidden, live)
        finally:
            locked.chmod(0o700)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertTrue(run.stderr.startswith(f'{hidden} cannot be read, so nothing was removed: '), run.stderr)
        self.assertEqual(run.stdout, f'removed: {live}\n')
        self.assertFalse(live.exists())


@unittest.skipIf(not hasattr(os, 'geteuid') or os.geteuid() == 0, 'mode 000 does not stop this user')
class UnreadableMarkerTest(RemoveCase):
    def test_a_marker_that_cannot_be_opened_refuses_its_root_with_nothing_removed(self) -> None:
        shut, live = self.live('pr-grade-proof-shut1234'), self.live()
        (shut / '.pr-grade-proof').chmod(0)
        run = self.remove(shut, live)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertTrue(run.stderr.startswith(f'{shut} cannot be read, so nothing was removed: '), run.stderr)
        self.assertEqual(run.stdout, f'removed: {live}\n')
        self.assertTrue(shut.exists())


@unittest.skipUnless(sys.platform == 'darwin','the ACL that denies a stat is macOS')
class DeniedStatTest(RemoveCase):
    def test_a_root_the_system_will_not_stat_is_not_reported_removed(self) -> None:
        root = self.live('pr-grade-proof-deny1234')
        subprocess.run(['chmod', '+a', 'everyone deny readattr', str(root)], check=True)
        try:
            run = self.remove(root)
        finally:
            subprocess.run(['chmod', '-N', str(root)], check=True)
        self.assertEqual((run.returncode, run.stdout), (1, ''), run.stderr)
        self.assertIn('cannot be read, so nothing was removed', run.stderr)
        self.assertTrue(root.exists())


class RefusedStatTest(RemoveCase):
    def test_a_refused_stat_is_never_read_as_a_missing_root(self) -> None:
        # The system refusing the call, on any platform: from Python 3.14 `Path.exists` answers False for it.
        root = self.base / 'pr-grade-proof-deny1234'
        real = os.lstat

        def refusing(path, *args, **kwargs):
            if os.fspath(path) == str(root):
                raise PermissionError(1, 'Operation not permitted', str(root))
            return real(path, *args, **kwargs)

        with mock.patch.object(os, 'lstat', refusing), mock.patch.object(tempfile, 'tempdir', str(self.base)):
            with self.assertRaises(SystemExit) as refused:
                proof_dir.remove(root)
        self.assertIn('cannot be read, so nothing was removed', str(refused.exception.code))


class UndecodableMarkerTest(RemoveCase):
    def test_a_marker_that_is_not_utf_8_ends_nothing(self) -> None:
        damaged, live = self.live('pr-grade-proof-byte1234', b'repo\xe9\nsha\n'), self.live()
        run = self.remove(damaged, live)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, f'removed: {damaged}\nremoved: {live}\n')

    def test_a_kept_proof_still_holds_a_root_with_such_a_marker(self) -> None:
        damaged = self.live('pr-grade-proof-byte1234', b'repo\xe9\nsha\n')
        (damaged / 'grade/proofs').mkdir(parents=True)
        (damaged / 'grade/proofs/test_kept.py').write_text('assert False\n')
        run = self.remove(damaged)
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn('a grader kept a proof test here', run.stderr)

    @unittest.skipUnless(codecs.lookup(locale.getpreferredencoding(False)).name == 'utf-8',
                         'every byte decodes in this locale')
    def test_the_sweep_leaves_a_root_whose_marker_it_cannot_decode(self) -> None:
        damaged = self.live('pr-grade-proof-byte1234', b'repo\xe9\nsha\n')
        proof_dir.sweep(self.base, self.base / 'repo', 10 ** 12)
        self.assertTrue(damaged.exists())


if __name__ == '__main__':
    unittest.main()
