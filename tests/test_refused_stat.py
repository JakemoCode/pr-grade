#!/usr/bin/env python3
"""A stat the system refuses keeps what it guards: no probe reads the refusal as a missing path and deletes.

From Python 3.14 `Path.exists`, `is_file`, `is_dir` and `is_symlink` answer False for a refused stat. The
`refusing` cases patch the system's answer, `os.stat` and `os.lstat`, and give `Path`'s probes 3.14's reading
of it, so they run on every version. The ACL cases make macOS refuse the stat for real.

    python3 -m unittest tests.test_refused_stat
"""
from __future__ import annotations

import contextlib
import errno
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'skills/pr-grade/scripts'
SCRIPT = SCRIPTS / 'proof_dir.py'
sys.path.insert(0, str(SCRIPTS))
import ambient  # noqa: E402
import proof_dir  # noqa: E402

DARWIN = unittest.skipUnless(sys.platform == 'darwin', 'the ACL that denies a stat is macOS')
NOT_ROOT = unittest.skipIf(not hasattr(os, 'geteuid') or os.geteuid() == 0, 'file modes do not stop this user')


@contextlib.contextmanager
def refusing(*paths: Path):
    """The system refuses to stat each of `paths`, and `Path`'s probes answer False for that, as from 3.14."""
    denied = {str(p) for p in paths}
    real_stat, real_lstat = os.stat, os.lstat

    def gate(real):
        def call(path, *args, **kwargs):
            if isinstance(path, (str, os.PathLike)) and os.fspath(path) in denied:
                raise PermissionError(errno.EACCES, 'Permission denied', os.fspath(path))
            return real(path, *args, **kwargs)
        return call

    def false_on_refusal(real):
        def probe(self, *args, **kwargs):
            try:
                return real(self, *args, **kwargs)
            except OSError:
                return False
        return probe

    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(os, 'stat', gate(real_stat)))
        stack.enter_context(mock.patch.object(os, 'lstat', gate(real_lstat)))
        if hasattr(pathlib, '_NormalAccessor'):  # Python 3.9 and 3.10 bind os.stat here at import.
            for name, real in (('stat', real_stat), ('lstat', real_lstat)):
                stack.enter_context(mock.patch.object(pathlib._NormalAccessor, name, staticmethod(gate(real))))
        for name in ('exists', 'is_file', 'is_dir', 'is_symlink'):
            stack.enter_context(mock.patch.object(pathlib.Path, name, false_on_refusal(getattr(pathlib.Path, name))))
        yield


@contextlib.contextmanager
def denied_readattr(path: Path):
    subprocess.run(['chmod', '+a', 'everyone deny readattr', str(path)], check=True)
    try:
        yield
    finally:
        # Gone when the code under test deleted it, which the assertion after this reports.
        subprocess.run(['chmod', '-N', str(path)], capture_output=True)


def listed(path: Path) -> bool:
    """Whether `path`'s directory lists it: a stat, `os.path.lexists` included, is refused under the ACL."""
    try:
        return path.name in os.listdir(path.parent)
    except FileNotFoundError:
        return False


class Case(unittest.TestCase):
    def setUp(self) -> None:
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.base = Path(held.name).resolve()

    def root(self, name: str, owner: Path) -> Path:
        root = self.base / name
        root.mkdir()
        (root / '.pr-grade-proof').write_text(f'{owner}\nsha\n')
        return root

    def remove(self, *args: str | Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), 'remove', *map(str, args)],
                              env={**os.environ, 'TMPDIR': str(self.base)}, capture_output=True, text=True)


class SweepTest(Case):
    """Another repository's live root, idle past STALE_AFTER: the sweep leaves it while that repository exists."""

    def idle_root(self) -> tuple[Path, Path]:
        other = self.base / 'other-repo'
        other.mkdir()
        root = self.root('pr-grade-proof-othr1234', other)
        for path in (root / '.pr-grade-proof', root):
            os.utime(path, (0, 0))
        return root, other

    def test_a_marker_that_refuses_a_stat_keeps_its_root(self) -> None:
        root, _ = self.idle_root()
        with refusing(root / '.pr-grade-proof'):
            proof_dir.sweep(self.base, self.base / 'repo', time.time())
        self.assertTrue(root.is_dir())

    def test_an_owner_that_refuses_a_stat_keeps_its_root(self) -> None:
        root, other = self.idle_root()
        with refusing(other):
            proof_dir.sweep(self.base, self.base / 'repo', time.time())
        self.assertTrue(root.is_dir())

    def test_a_report_that_refuses_a_stat_keeps_its_root(self) -> None:
        # The root's own repository, idle by its marker, with a report written now that refuses a
        # stat: the report's time is unknown, so the root is not known to be idle.
        repo = self.base / 'repo'
        repo.mkdir()
        root = self.root('pr-grade-proof-mine1234', repo)
        (root / 'grade').mkdir()
        (root / 'grade/grade.md').write_text('report\n')
        os.utime(root / '.pr-grade-proof', (0, 0))
        with refusing(root / 'grade/grade.md'):
            proof_dir.sweep(self.base, repo, time.time())
        self.assertTrue(root.is_dir())

    def test_an_idle_root_of_a_repository_that_is_gone_is_still_swept(self) -> None:
        root, other = self.idle_root()
        other.rmdir()
        proof_dir.sweep(self.base, self.base / 'repo', time.time())
        self.assertFalse(os.path.lexists(root))

    @DARWIN
    def test_a_marker_macos_will_not_stat_keeps_its_root(self) -> None:
        root, _ = self.idle_root()
        with denied_readattr(root / '.pr-grade-proof'):
            proof_dir.sweep(self.base, self.base / 'repo', time.time())
            self.assertTrue(listed(root / '.pr-grade-proof'))


class RemoveTest(Case):
    """A proof a grader kept holds its root; one whose stat is refused holds it too, with nothing removed."""

    def kept(self) -> tuple[Path, Path]:
        root = self.root('pr-grade-proof-kept1234', self.base / 'repo')
        proof = root / 'grade/proofs/test_kept.py'
        proof.parent.mkdir(parents=True)
        proof.write_text('assert False\n')
        return root, proof

    def test_a_kept_proof_that_refuses_a_stat_holds_its_root(self) -> None:
        root, proof = self.kept()
        with refusing(proof), mock.patch.object(tempfile, 'tempdir', str(self.base)):
            with self.assertRaises(SystemExit) as refused:
                proof_dir.remove(root)
        self.assertIn('cannot be read, so nothing was removed', str(refused.exception.code))
        self.assertEqual(proof.read_text(), 'assert False\n')

    def test_a_kept_proof_still_holds_its_root_and_a_refuted_one_does_not(self) -> None:
        root, proof = self.kept()
        (root / 'grade/proofs/refuted').mkdir()
        (root / 'grade/proofs/refuted/test_gone.py').write_text('assert True\n')
        with self.assertRaises(SystemExit) as refused:
            proof_dir.remove(root)
        self.assertIn(str(proof), str(refused.exception.code))
        self.assertNotIn('test_gone.py', str(refused.exception.code))
        proof.unlink()
        self.assertEqual(proof_dir.remove(root), f'removed: {root}')

    @DARWIN
    def test_a_kept_proof_macos_will_not_stat_holds_its_root(self) -> None:
        root, proof = self.kept()
        with denied_readattr(proof):
            run = self.remove(root)
            self.assertTrue(listed(proof))
        self.assertEqual((run.returncode, run.stdout), (1, ''), run.stderr)
        self.assertTrue(run.stderr.startswith(f'{root} cannot be read, so nothing was removed: '), run.stderr)

    @NOT_ROOT
    def test_a_root_that_cannot_be_listed_says_nothing_was_removed(self) -> None:
        # --drop-proofs walks no proof, so only the root's own listing stands between it and rmtree's failure.
        for flags in ([], ['--drop-proofs']):
            with self.subTest(flags=flags):
                root, proof = self.kept()
                root.chmod(0o300)
                try:
                    run = self.remove(*flags, root)
                finally:
                    root.chmod(0o700)
                self.assertEqual((run.returncode, run.stdout), (1, ''), run.stderr)
                self.assertTrue(run.stderr.startswith(f'{root} cannot be read, so nothing was removed: '), run.stderr)
                self.assertTrue(proof.is_file())
                proof.unlink()
                proof_dir.remove(root)


class StrayTest(Case):
    """The ambient sweep writes a stray only where nothing is, since it deletes each stray it wrote."""

    def test_a_file_that_refuses_a_stat_is_neither_written_nor_listed(self) -> None:
        target = self.base / '.DS_Store'
        target.write_bytes(b'committed\n')
        made: list[Path] = []
        with refusing(target), self.assertRaises(PermissionError):
            ambient._write_strays(self.base, ['.'], '.DS_Store', b'stray', made)
        self.assertEqual((made, target.read_bytes()), ([], b'committed\n'))

    def test_a_dangling_link_is_neither_written_through_nor_listed(self) -> None:
        link = self.base / '.DS_Store'
        link.symlink_to(self.base / 'elsewhere')
        made: list[Path] = []
        ambient._write_strays(self.base, ['.'], '.DS_Store', b'stray', made)
        self.assertEqual(made, [])
        self.assertFalse(os.path.lexists(self.base / 'elsewhere'))


if __name__ == '__main__':
    unittest.main()
