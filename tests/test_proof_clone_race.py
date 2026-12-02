#!/usr/bin/env python3
"""`proof_dir.make` makes every copy while a repack runs in the graded repository. Git 2.54 starts
`git maintenance run --auto` detached after a commit, and its repack deletes loose objects and old
packs. A local clone that lists a file before the repack deletes it and copies it after failed with
`failed to copy file` or `hardlink different from source`, and `grade_prep` exited before any grader started.

    python3 -m unittest tests.test_proof_clone_race
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skills/pr-grade/scripts'
sys.path.insert(0, str(SCRIPTS))
import proof_dir  # noqa: E402

# Enough files that a clone spends long copying objects, and enough rounds that one of them lands
# inside a repack's delete: the local clone failed in 5 of 6 runs at three rounds.
FILES = 1000
ROUNDS = 5
NAMES = ['a', 'b', 'c']


def git(root: Path, *args: str, stdin: str | None = None) -> str:
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=root, check=True,
                          capture_output=True, text=True, input=stdin).stdout


class CloneRaceTest(unittest.TestCase):
    def setUp(self) -> None:
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        base = Path(held.name).resolve()
        self.repo, self.parent, self.blobs = base / 'repo', base / 'proofs', base / 'blobs'
        for path in (self.repo, self.parent, self.blobs):
            path.mkdir()
        git(self.repo, 'init', '-q', '-b', 'main')
        git(self.repo, 'config', 'maintenance.auto', 'false')
        git(self.repo, 'config', 'gc.auto', '0')
        for half in range(2):
            for i in range(FILES // 2):
                (self.repo / f'f{half}_{i}.txt').write_text(f'{half} {i}\n' * 4)
            git(self.repo, 'add', '.')
            git(self.repo, 'commit', '-q', '-m', f'half {half}')
        self.sha = git(self.repo, 'rev-parse', 'HEAD').strip()

    def churn(self, stop: threading.Event) -> None:
        """What maintenance does to the object store, as fast as it can: new loose objects, then a
        repack that packs them and deletes every loose object and the old pack. The new objects hang
        from a ref, since `repack -a` leaves unreachable loose objects where they are, and the ref
        moves each time, so the store stays the same size."""
        try:
            while not stop.is_set():
                paths = [self.blobs / str(i) for i in range(FILES)]
                for i, blob in enumerate(paths):
                    blob.write_text(f'churn {self.repacks} {i}\n')
                shas = git(self.repo, 'hash-object', '-w', '--stdin-paths',
                           stdin=''.join(f'{p}\n' for p in paths)).split()
                tree = git(self.repo, 'mktree', stdin=''.join(f'100644 blob {s}\t{i}\n' for i, s in enumerate(shas)))
                commit = git(self.repo, 'commit-tree', '-m', f'churn {self.repacks}', tree.strip()).strip()
                git(self.repo, 'update-ref', 'refs/churn', commit)
                git(self.repo, 'repack', '-a', '-d', '-q')
                self.repacks += 1
        except BaseException as error:  # an exception in a thread fails no test, so the test reads it from here
            self.churn_error = error

    def test_every_copy_is_made_at_the_graded_commit_while_a_repack_runs(self) -> None:
        stop, self.repacks, self.churn_error = threading.Event(), 0, None
        churner = threading.Thread(target=self.churn, args=(stop,), daemon=True)
        churner.start()
        try:
            for round_ in range(ROUNDS):
                try:
                    lines = proof_dir.make(self.repo, self.sha, NAMES, {}, self.parent)
                except subprocess.CalledProcessError as failed:
                    self.fail(f'round {round_}: {" ".join(failed.cmd)} failed: {failed.stderr.strip()}')
                made = dict(line.split(': ', 1) for line in lines if ': ' in line)
                for name in NAMES:
                    copy = Path(made[f'copy {name}'])
                    self.assertEqual(git(copy, 'rev-parse', 'HEAD').strip(), self.sha, f'round {round_} {name}')
                    self.assertEqual(git(copy, 'status', '--porcelain').strip(), '', f'round {round_} {name}')
                    self.assertTrue((copy / f'f1_{FILES // 2 - 1}.txt').is_file(), f'round {round_} {name}')
                proof_dir.remove(Path(made['root']))
        finally:
            stop.set()
            churner.join()
        # A churner that died, or never got one repack done, leaves this test passing without any race to survive.
        self.assertIsNone(self.churn_error)
        self.assertGreater(self.repacks, 0)


if __name__ == '__main__':
    unittest.main()
