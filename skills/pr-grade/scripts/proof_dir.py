#!/usr/bin/env python3
"""Proof copies for /pr-grade: one checkout of the graded commit per grader, outside the repository,
with the repository's installed dependencies linked in, so a grader writes a failing test and runs it
without building anything first.

    python3 proof_dir.py make [--sha HEAD] [--since <ref>] [name ...]
    python3 proof_dir.py remove [--drop-proofs] <root> [<root> ...]

Run `make` from inside the repository being graded, once per grade, with one name per grader, for
example its fan-out group; with no name it makes one copy called `grade`. It prints each path absolute
and resolved, for the dispatch to carry as printed, and ends with the `remove` command to run once
every grader has reported. Copies go under the temp directory, or under TMPDIR when it is set. Beside
each copy is a `proofs` directory for the tests that proved the grader's findings; `remove` refuses
while one is still there, since the repair starts from it, unless `--drop-proofs` says to delete them.
A test under `proofs/refuted/` refuted a suspect and lives only for the grade, so `remove` deletes it.
The first read's root is the exception: nothing keeps a proof the scan writes, so `remove` drops it whatever
its `proofs` directory holds. Given several roots, as the prep's `remove:` line gives the graders' and the first read's, it removes each one it
can and exits non-zero naming the ones it refused.

Each copy is a clone of the repository, checked out detached at the graded commit. The clone goes through
`git upload-pack` (`--no-local`) and writes the copy a pack of its own rather than borrowing objects, so a reset
and `gc` in the author's checkout while graders run cannot pull objects out from under a copy. A local clone
hardlinks instead and is faster, but it copies object files one at a time, and a repack in the repository, such
as the `git maintenance` a commit starts, deletes a file between git listing it and copying it, which kills the
clone. upload-pack carries what branches and tags reach, so `make` then fetches the graded commit and the
`--since` commit by SHA, for one that only a detached worktree's HEAD reaches. It is not a git worktree, so nothing is registered in the repository:
a copy left behind is a directory in the temp directory and nothing more, and code that finds its
repository through git finds the copy, never the author's checkout. A copy holds committed files
only. No hook runs, submodules are not checked out, and Git LFS files stay pointers.

A dependency directory is linked from the author's checkout only when every file that pins it reads
the same there as at the graded commit, and, with `--since` naming where the branch began, the same
there as at that commit. A branch that edits a manifest or lock file gets no link even when the author
committed the edit, since what is installed may predate it; `make` names the files that differ and the
install to run in each copy instead. The defaults
link `node_modules` and `.venv`. `proofDir` in `.claude/pr-grade.json` replaces them. A `pinnedBy`
pattern is an fnmatch glob matched against the whole path from the repository root, and an entry
without `pinnedBy` is always linked:

    "proofDir": [
      {"path": "node_modules", "pinnedBy": ["package.json", "package-lock.json"], "install": "npm ci"},
      {"path": ".env.test"}
    ]

A linked directory is still the author's: installing into it from a copy changes the author's
checkout. `remove` deletes the link, never what it points to, and refuses a directory `make` did not
make. `make` first removes this repository's roots that saw no activity for a week, no copy made,
no grader's report written, and no read-first step run, so a grade that died before `remove` leaves nothing behind for long.
"""
from __future__ import annotations

import argparse
import fnmatch
import importlib.util
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_spec = importlib.util.spec_from_file_location('_pr_grade_mode', Path(__file__).resolve().parent / 'grade_mode.py')
grade_mode = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = grade_mode
_spec.loader.exec_module(grade_mode)
load_config, repo_root, stat_or_none = grade_mode.load_config, grade_mode.repo_root, grade_mode.stat_or_none

PREFIX = 'pr-grade-proof-'
MARKER = '.pr-grade-proof'
# A root's name as `tempfile.mkdtemp` makes it: PREFIX and eight characters from its alphabet.
ROOT_NAME = re.compile(re.escape(PREFIX) + r'[a-z0-9_]{8}')
# The marker's third line on a root whose proofs nothing keeps, the first read's: its runs are scratch.
SCRATCH = 'scratch'
STALE_AFTER = 7 * 24 * 60 * 60
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]*')
DEFAULTS = [
    {'path': 'node_modules', 'pinnedBy': ['package.json', 'package-lock.json', 'npm-shrinkwrap.json',
                                          'pnpm-lock.yaml', 'yarn.lock', 'bun.lock', 'bun.lockb', '.npmrc']},
    {'path': '.venv', 'pinnedBy': ['uv.lock', 'poetry.lock', 'Pipfile.lock', 'requirements*.txt', 'pyproject.toml',
                                   'setup.py', 'setup.cfg']},
]
# The install an entry without its own suggests: the first of its pins present at the graded commit.
INSTALLS = {'package-lock.json': 'npm ci', 'npm-shrinkwrap.json': 'npm ci',
            'pnpm-lock.yaml': 'pnpm install --frozen-lockfile', 'yarn.lock': 'yarn install --frozen-lockfile',
            'bun.lock': 'bun install --frozen-lockfile', 'bun.lockb': 'bun install --frozen-lockfile',
            'uv.lock': 'uv sync --frozen', 'poetry.lock': 'poetry install'}


def git(cwd: Path, *args: str, env: dict | None = None) -> str:
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, check=True, env=env).stdout


def entries(config: dict) -> list[dict]:
    """`proofDir` from the config, or the defaults. A malformed entry stops the run before anything is
    made: a copy missing a dependency fails its proof for a reason unrelated to the finding."""
    given = config.get('proofDir')
    if given is None:
        return DEFAULTS
    if not isinstance(given, list):
        sys.exit('proofDir in .claude/pr-grade.json must be a list')
    for entry in given:
        if not isinstance(entry, dict) or not isinstance(entry.get('path'), str) or not entry['path']:
            sys.exit('proofDir: each entry must be an object with a "path"')
        unknown = sorted(set(entry) - {'path', 'pinnedBy', 'install'})
        if unknown:
            sys.exit(f"proofDir: unknown key {', '.join(unknown)}; the keys are path, pinnedBy, install")
        if Path(entry['path']).is_absolute() or '..' in Path(entry['path']).parts:
            sys.exit(f"proofDir: {entry['path']} must be a path inside the repository")
        pins = entry.get('pinnedBy', [])
        if not isinstance(pins, list) or not all(isinstance(p, str) for p in pins):
            sys.exit(f"proofDir: pinnedBy for {entry['path']} must be a list of strings")
        if not isinstance(entry.get('install', ''), str):
            sys.exit(f"proofDir: install for {entry['path']} must be a string")
    return given


def _at(repo: Path, sha: str, path: str) -> bytes | None:
    run = subprocess.run(['git', 'show', f'{sha}:{path}'], cwd=repo, capture_output=True)
    return run.stdout if run.returncode == 0 else None


def _here(repo: Path, path: str) -> bytes | None:
    file = repo / path
    return file.read_bytes() if file.is_file() else None


def drifted(repo: Path, sha: str, pins: list[str], since: str | None = None) -> list[str]:
    """The files matching `pins` that read differently in the author's checkout and at `sha`, or at
    `since` and at `sha`, a file on one side only included. The second catches a branch that changed
    its pins without the author installing again: the checkout matches the commit, the install does not."""
    if not pins:
        return []
    listed = git(repo, '-c', 'core.quotePath=false', 'ls-tree', '-r', '--name-only', sha).splitlines()
    listed += git(repo, '-c', 'core.quotePath=false', 'ls-files', '--cached', '--others',
                  '--exclude-standard').splitlines()
    paths = sorted({p for p in listed if any(fnmatch.fnmatchcase(p, pin) for pin in pins)})
    return [p for p in paths if _at(repo, sha, p) != _here(repo, p)
            or (since is not None and _at(repo, since, p) != _at(repo, sha, p))]


def install_for(entry: dict, top: list[str]) -> str | None:
    if 'install' in entry:
        return entry['install']
    return next((INSTALLS[pin] for pin in entry.get('pinnedBy', []) if pin in INSTALLS and pin in top), None)


def link(repo: Path, sha: str, wanted: list[dict], configured: bool, copies: list[Path],
         since: str | None = None) -> list[str]:
    top = git(repo, '-c', 'core.quotePath=false', 'ls-tree', '--name-only', sha).splitlines()
    lines = []
    for entry in wanted:
        path, source = entry['path'], repo / entry['path']
        if not source.exists():
            if configured:
                lines.append(f"missing {path}: not in the author's checkout, so not linked")
            continue
        drift = drifted(repo, sha, entry.get('pinnedBy', []), since)
        if drift:
            install = install_for(entry, top)
            then = f'in each copy run: {install}' if install else 'install it in each copy that needs it'
            lines.append(f"not linked {path}: pins differ from the graded commit ({', '.join(drift)}); {then}")
            continue
        try:
            for copy in copies:
                target = copy / path
                if not (target.exists() or target.is_symlink()):  # a commit that carries it keeps its own
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(source, target, target_is_directory=source.is_dir())
        except OSError as error:
            lines.append(f'not linked {path}: {error.strerror}')
            continue
        lines.append(f'linked {path}: {source}')
    return lines


def sweep(parent: Path, repo: Path, now: float) -> None:
    """Removes this repository's roots that saw no activity for STALE_AFTER: nothing made, no report
    written, and no read-first step run on it. Age from the root's creation alone deleted a round whose graders had reported but whose
    coordinator had not merged yet. A root another repository made is that repository's to sweep while
    it exists. One whose repository is gone, such as a removed worktree, or one with no marker, which a
    grader's late report makes after the root was removed, no other make would ever reach, so it is
    swept here once idle. Every probe goes through `stat_or_none`, so a stat the system refuses keeps the root
    rather than reading as a missing marker, a missing repository, or no report."""
    for old in parent.glob(PREFIX + '*'):
        marker = old / MARKER
        try:
            own = stat_or_none(old, follow=False)
            if own is None or not stat.S_ISDIR(own.st_mode):
                continue
            found = stat_or_none(marker)
            owner = marker.read_text().split('\n', 1)[0] if found and stat.S_ISREG(found.st_mode) else None
            if owner is not None and owner != str(repo):
                home = stat_or_none(Path(owner))
                if home is not None and stat.S_ISDIR(home.st_mode):
                    continue
            reports = [stat_or_none(name / 'grade.md') for name in _entries(old)]
            # A markerless root's own time also covers one a make is creating right now.
            last = max([(found if owner is not None else own).st_mtime, *(r.st_mtime for r in reports if r)])
        except (OSError, UnicodeDecodeError):
            # Gone under a concurrent sweep, unreadable, or holding a marker that does not decode: either way not
            # this call's to remove.
            continue
        if now - last > STALE_AFTER:
            shutil.rmtree(old, ignore_errors=True)


def make(repo: Path, sha: str, names: list[str], config: dict, parent: Path, since: str | None = None,
         keeps_proofs: bool = True, into: Path | None = None) -> list[str]:
    """One copy, one scratch directory, and one `proofs` directory holding an empty `refuted` directory per name
    under a new root in `parent`; returns the lines to print. A failure removes the root before it propagates. With `keeps_proofs`
    false, as for the first read's root, the marker's third line says SCRATCH, and `remove` keeps nothing. With `into`, a
    root an earlier call made, the names are added there, which counts as activity, and a failure removes those names alone."""
    if not all(NAME.fullmatch(n) for n in names) or len(set(names)) != len(names):
        sys.exit(f"copy names must be distinct, made of letters, digits, '-' and '_': {' '.join(names)}")
    if into is not None:
        if not _marked(into):
            sys.exit(f'{into} holds no {MARKER}, so it is not a proof root; nothing was added')
        if there := [name for name in names if stat_or_none(into / name, follow=False) is not None]:
            sys.exit(f"{into} already holds {', '.join(there)}; nothing was added")
        os.utime(into / MARKER)
    wanted = entries(config)
    if into is None:  # A sweep could take `into` itself, when its grade was left idle.
        sweep(parent, repo, time.time())
    common = (repo / git(repo, 'rev-parse', '--git-common-dir').strip()).resolve()
    root = into or Path(tempfile.mkdtemp(prefix=PREFIX, dir=parent)).resolve()
    try:
        if into is None:
            (root / MARKER).write_text(f'{repo}\n{sha}\n' + ('' if keeps_proofs else f'{SCRATCH}\n'))
        lines, copies = [f'root: {root}', f'commit: {sha}'], []
        # LFS content would be fetched from a remote; a pointer is enough to read, and no hook of the
        # author's, global or local, runs in a copy.
        env, hooks = {**os.environ, 'GIT_LFS_SKIP_SMUDGE': '1'}, f'core.hooksPath={os.devnull}'
        # A transfer.fsckObjects the author set globally would refuse an old commit with a malformed header that
        # the repository already holds, and fetch.fsckObjects overrides it for the clone and the fetch.
        no_fsck = 'fetch.fsckObjects=false'
        for name in names:
            copy, scratch, proofs = root / name / 'repo', root / name / 'scratch', root / name / 'proofs'
            scratch.mkdir(parents=True)
            (proofs / 'refuted').mkdir(parents=True)
            git(root, '-c', hooks, '-c', no_fsck, 'clone', '--quiet', '--no-checkout', '--no-local', str(common),
                str(copy))
            # Protocol v2 serves a want for any object, so this holds under a protocol.version the author set.
            git(copy, '-c', hooks, '-c', no_fsck, '-c', 'protocol.version=2', 'fetch', '--quiet', str(common), sha,
                *([since] if since else []))
            git(copy, '-c', hooks, '-c', 'advice.detachedHead=false', 'checkout', '--quiet', '--detach', sha, env=env)
            lines += [f'copy {name}: {copy}', f'scratch {name}: {scratch}', f'proofs {name}: {proofs}']
            copies.append(copy)
        lines += link(repo, sha, wanted, 'proofDir' in config, copies, since)
    except BaseException:
        for made in [root] if into is None else [root / name for name in names]:
            shutil.rmtree(made, ignore_errors=True)
        raise
    if git(repo, 'rev-parse', 'HEAD').strip() != sha or git(repo, 'status', '--porcelain',
                                                            '--untracked-files=no').strip():
        lines.append("warning: the author's checkout is not at the graded commit, so an editable install or "
                     "workspace package a linked directory loads from it is not the copy's code")
    if _at(repo, sha, '.gitmodules') is not None:
        lines.append('note: submodules are not checked out; name them under proofDir to link them')
    lines.append(f'remove: python3 {shlex.quote(str(Path(__file__).resolve()))} remove {shlex.quote(str(root))}')
    return lines


def _entries(path: Path) -> list[Path]:
    """The paths in the directory `path`. Raises OSError when it cannot be listed, where `Path.glob` yields nothing."""
    with os.scandir(path) as found:
        return sorted(Path(entry.path) for entry in found)


def _is_dir(path: Path) -> bool:
    """Whether `path` is a directory and not a link. Raises OSError when its stat is refused."""
    found = stat_or_none(path, follow=False)
    return found is not None and stat.S_ISDIR(found.st_mode)


def kept_proofs(root: Path) -> list[Path]:
    """The proof tests graders kept in `root`: each file under a `<name>/proofs/` and outside its `refuted/`, with a
    link neither counted nor followed. Raises OSError when a directory on the way cannot be listed or a stat is
    refused, since a test that cannot be seen cannot be shown not to be there."""
    kept, todo = [], []
    for name in _entries(root):
        if _is_dir(name) and _is_dir(name / 'proofs'):
            todo += [path for path in _entries(name / 'proofs') if path.name != 'refuted']
    while todo:
        path = todo.pop()
        found = stat_or_none(path, follow=False)
        if found is not None and stat.S_ISDIR(found.st_mode):
            todo += _entries(path)
        elif found is not None and stat.S_ISREG(found.st_mode):
            kept.append(path)
    return sorted(kept)


def _marked(root: Path) -> bool:
    """Whether `root` is a proof root: not a link, and holding a marker file. Raises OSError when that cannot be
    read."""
    own = stat_or_none(root, follow=False)
    if own is None or stat.S_ISLNK(own.st_mode):
        return False
    marker = stat_or_none(root / MARKER)
    return marker is not None and stat.S_ISREG(marker.st_mode)


def proof_roots(roots: list[Path]) -> tuple[Path, ...]:
    """Those of `roots` that are proof roots now, read before a remove deletes any of them. One that cannot be
    read is left out, and its own remove refuses it."""
    found = []
    for root in roots:
        try:
            if _marked(root):
                found.append(root)
        except OSError:
            continue
    return tuple(found)


def _made_here(root: Path, line: tuple[Path, ...]) -> bool:
    """Whether a missing `root` is shaped like one `make` printed: PREFIX and mkdtemp's eight-character suffix, in the
    temp directory, or in the directory of a root in `line`, the proof roots its remove: line held when the run
    began, for a line run where TMPDIR is not what it was for make. A truncated name refuses. A suffix with one
    character changed, or a line run twice where TMPDIR differs, cannot be told from a root removed already
    without a record of what make printed, which nothing keeps."""
    if not ROOT_NAME.fullmatch(root.name):
        return False
    parent = os.path.realpath(root.parent)
    return parent == os.path.realpath(tempfile.gettempdir()) or any(
        os.path.realpath(other.parent) == parent for other in line if other != root)


def remove(root: Path, drop_proofs: bool = False, line: tuple[Path, ...] = ()) -> str:
    """Deletes a root `make` printed. A link inside it is unlinked, never followed. A proof test a grader
    kept under `<name>/proofs/` is the repair's starting point, so the root stays until each one is moved
    out, unless `drop_proofs` says to delete them. One under `<name>/proofs/refuted/` refuted a suspect, and nothing
    moves it, so it never holds the root. A root marked scratch keeps none, so it goes whatever
    is under its `proofs/`. A root that no longer exists was removed already when
    `_made_here` says `make` printed it, given the other roots on its `line`: a second run of a remove: line that
    refused one root finds the others gone. Any other missing path is refused, so a typo never reads as cleaned up.
    When the system refuses to stat the root, to read its marker, or to list the root, nothing under it is deleted, and
    the same holds for a directory `kept_proofs` walks, or an entry in one, while a kept proof would hold the root."""
    try:
        missing = stat_or_none(root, follow=False) is None
        marked = not missing and _marked(root)
        # Bytes: the first line is a path, and one that does not decode must not end the run.
        written = (root / MARKER).read_bytes().splitlines() if marked else []
        # Nothing in the grade flow moves a test out of a scratch root, so refusing it would only strand it.
        scratch = written[2:3] == [SCRATCH.encode()]
        if marked:
            _entries(root)  # A root rmtree cannot list is refused here, before anything under it goes.
        kept = kept_proofs(root) if marked and not drop_proofs and not scratch else []
    except OSError as error:
        sys.exit(f'{root} cannot be read, so nothing was removed: {error}')
    if missing and _made_here(root, line):
        return f'already removed: {root}'
    if not marked:
        sys.exit(f'{root} holds no {MARKER}, so it is not a proof root; nothing was removed')
    if kept:
        sys.exit('not removed: a grader kept a proof test here that nothing has moved out yet:\n'
                 + '\n'.join(f'  {path}' for path in kept)
                 + '\nMove each to the repository path the merge printed and commit it alone, then run this '
                 'again; or add --drop-proofs to delete them.')
    shutil.rmtree(root)
    return f'removed: {root}'


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = ap.add_subparsers(dest='command', required=True)
    make_ap = commands.add_parser('make', help='make one proof copy per name')
    make_ap.add_argument('--sha', default='HEAD', help='the graded commit (default HEAD)')
    make_ap.add_argument('--since', help='where the branch began; pins changed after it are not linked')
    make_ap.add_argument('names', nargs='*', help='one per grader, for example its fan-out group')
    remove_ap = commands.add_parser('remove', help='remove the roots make printed')
    remove_ap.add_argument('roots', type=Path, nargs='+', metavar='root')
    remove_ap.add_argument('--drop-proofs', action='store_true',
                           help='delete the proof tests graders kept instead of refusing while they are there')
    args = ap.parse_args()
    try:
        if args.command == 'remove':
            refused, line = [], proof_roots(args.roots)
            for root in args.roots:
                try:
                    print(remove(root, args.drop_proofs, line))
                except SystemExit as refusal:
                    refused.append(str(refusal.code))
                except OSError as failed:
                    refused.append(f'{root}: not fully removed: {failed}')
            if refused:
                sys.exit('\n'.join(refused))
            return
        repo = repo_root()
        sha = git(repo, 'rev-parse', '--verify', f'{args.sha}^{{commit}}').strip()
        since = git(repo, 'rev-parse', '--verify', f'{args.since}^{{commit}}').strip() if args.since else None
        print('\n'.join(make(repo, sha, args.names or ['grade'], load_config(repo), Path(tempfile.gettempdir()), since)))
    except subprocess.CalledProcessError as failed:
        sys.exit(f"{' '.join(failed.cmd)} failed: "
                 f"{(failed.stderr or '').strip() or f'exit {failed.returncode}'}")


if __name__ == '__main__':
    main()