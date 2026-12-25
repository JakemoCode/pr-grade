#!/usr/bin/env python3
"""The read-first grade: one reader reports every bug, one agent ranks them, and a P1 or P2 blocks.

    python3 read_first.py read [--base origin/main] [--branch-base REF] [--settled TEXT] [--declined TEXT]
    python3 read_first.py rank <read root>
    python3 read_first.py block <read root>

Run each from inside the repository, in that order, and dispatch the agent each of the first two prints. No lens is walked and
nothing is proven: the grade block writes every lens as `(off)`. `grade_block.py check` takes such a block only when `readFirst`
is true in the base branch's config, and `read` warns when it is not.

`read` prints the dispatch of one `pr-grade:scan` agent, with the first read's prompt word for word, for any change and
any round: on a re-grade `--base` is the last commit graded, so the reader sees the fix commits alone. The ranker is also told
where the whole branch began, `--branch-base`, since a bug an earlier round added is not an old one.

`rank` turns the reader's report into suspects, with whatever it wrote outside its numbered items as one more, and hands them
to one `pr-grade:rank` agent, which writes a line per defect to `ranks.md`.

`block` reads those lines, refuses a suspect left without one, and prints the grade: each defect a finding at its rank, a P1 or P2
with the reader's own words under the first finding they gave. The `remove:` line comes before it.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f'_pr_grade_{name}', HERE / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


grade_prep = _load('grade_prep')
grade_block, grade_mode, proof_dir = grade_prep.grade_block, grade_prep.grade_mode, grade_prep.proof_dir

STATE = 'read.json'
# Claude Code refuses a subagent's Write to report*.md, summary*.md, findings*.md and analysis*.md.
RANKS = 'ranks.md'
# `S3 P2 L9 src/cache.ts:78 in Cache.evict - the log omits the key (rule: ...)`
RANK_LINE = re.compile(r'^[-*]?[ \t]*S(\d+)[ \t:.]+(P[123][ \t].+)$')
LENS_TITLE = re.compile(r'(?m)^###[ \t]+(L\d+)\.[ \t]*(.+?)[ \t]*$')
SUSPECT_LEAD = re.compile(r'^S\d+ ')
# agents/rank.md says how an agent answers it.
OUTSIDE_ITEMS = 'Written outside the numbered items:'


def ranking_rules(skill: Path) -> str:
    """Section 5's ranks and how to choose one, without what it tells a coordinator about merging lens reports."""
    text = (skill / 'scoring.md').read_text(encoding='utf-8')
    start, end = text.find('Rank findings `P1`'), text.find("Merge the graders' reports")
    if not 0 <= start < end:
        sys.exit(f'read_first: {skill / "scoring.md"} no longer opens its ranking rules where this script reads them')
    return text[start:end].strip()


def lens_tags(skill: Path, lens_text: str | None) -> list[tuple[str, str]]:
    """Each lens id with its title: the repository's lens file's when it defines any, else the skill's."""
    own = LENS_TITLE.findall(lens_text or '')
    return own or LENS_TITLE.findall((skill / 'lenses.md').read_text(encoding='utf-8'))


def write_json(path: Path, data: dict) -> None:
    """Written beside `path` and renamed into place, so a kill leaves the old file or the new one, never half of it."""
    part = path.with_name(f'{path.name}.part')
    part.write_text(json.dumps(data, indent=1) + '\n')
    os.replace(part, path)


def fields_of(made: list[str]) -> dict[str, str]:
    return dict(line.split(': ', 1) for line in made if ': ' in line)


def copy_notes(made: list[str]) -> list[str]:
    return [line for line in made if line.startswith(('not linked', 'missing', 'warning', 'note', 'linked'))]


def make_copies(state: dict, names: list[str]) -> tuple[Path, dict[str, str], list[str]]:
    root = Path(state['repository'])
    try:
        made = proof_dir.make(root, state['head'], names, grade_mode.load_config(root), Path(tempfile.gettempdir()),
                              since=state['base'], keeps_proofs=False)
    except subprocess.CalledProcessError as failed:
        sys.exit(f"read_first: making the proof copy failed at `{' '.join(failed.cmd)}`: {(failed.stderr or '').strip()}")
    fields = fields_of(made)
    return Path(fields['root']), fields, copy_notes(made)


def read(args: argparse.Namespace) -> None:
    root = grade_mode.repo_root()
    git = grade_prep.git
    if git(root, 'status', '--porcelain', '--untracked-files=no').stdout.strip():
        sys.exit('read_first: the change has uncommitted edits. The agents see commits only; commit, then run this again.')
    try:
        fork = git(root, 'merge-base', args.base, 'HEAD').stdout.strip()
    except subprocess.CalledProcessError as failed:
        sys.exit(f'read_first: cannot find where HEAD left {args.base}: {failed.stderr.strip()}')
    head = git(root, 'rev-parse', 'HEAD').stdout.strip()
    branch_base = args.branch_base or grade_mode.default_branch_base(root, args.base)
    try:
        branch_fork = git(root, 'merge-base', branch_base, 'HEAD').stdout.strip()
    except subprocess.CalledProcessError as failed:
        sys.exit(f'read_first: cannot find where the branch left {branch_base}: {failed.stderr.strip()}. Pass --branch-base.')
    # NUL-separated, since git quotes a name that holds a quote or a control character.
    changed = [path for path in git(root, 'diff', '--name-only', '-z', '--no-renames', fork, head).stdout.split('\0') if path]
    if not changed:
        sys.exit(f'read_first: no committed changes since {args.base}; nothing to grade')
    excludes = ''.join(' ' + shlex.quote(f':!{path}') for path in sorted(changed)
                       if path.rsplit('/', 1)[-1] in grade_prep.LOCKS)
    config = grade_mode.load_config(root)
    state = {'repository': str(root), 'base': fork, 'branchBase': branch_fork, 'head': head, 'settled': args.settled,
             'declined': args.declined, 'change': f'git -C {shlex.quote(str(root))} diff {fork} {head} -- .{excludes}'}
    base_config = git(root, 'show', f'{branch_base}:{grade_mode.CONFIG}', check=False)
    refusable = not grade_mode.load_config(root, base_config.stdout if base_config.returncode == 0 else '')['readFirst']
    copying = grade_mode.scan_proof_copy(config)
    where, fields, notes = make_copies(state, ['read'] if copying else [])
    try:
        state['remove'] = fields['remove']
        write_json(where / STATE, state)
        if refusable:
            # `check` reads the base branch's config, so the branch that turns the setting on cannot use it.
            print(f'warning: the base branch, {branch_base}, does not set `readFirst` to true in {grade_mode.CONFIG}, so '
                  '`grade_block.py check` refuses the block this grade prints. Dispatch nothing below and grade with the lenses, '
                  f"unless no check reads the block. To drop what this made, remove: {fields['remove']}", file=sys.stderr)
        print_read(state, where, fields if copying else None, notes)
    except BaseException:
        proof_dir.remove(where, drop_proofs=True)
        raise


def print_read(state: dict, where: Path, copy: dict[str, str] | None, notes: list[str]) -> None:
    """Print the reader's dispatch and the `rank:` line. `copy` is its proof copy, or None when the config gives it none."""
    head = state['head']
    refused = [note for note in notes if note.startswith(('not linked', 'missing'))]
    print('Dispatch one pr-grade:scan agent now, with this line as its prompt, unchanged:\n')
    print(grade_mode.SCAN_PROMPT.format(base=state['base'], head=head)
          + f' Write the report to {where / grade_mode.SCAN_REPORT} with the Write tool.'
          + (f" Your proof copy: {copy['copy read']} (a clone of {head} outside the repository, yours alone)."
             f" Your scratch directory: {copy['scratch read']}." if copy else '')
          + (f" In your copy: {'; '.join(refused)}." if copy and refused else ''))
    print('\nWhen it has returned, run this. Never read the report:')
    print(f"rank: python3 {shlex.quote(str(HERE / 'read_first.py'))} rank {shlex.quote(str(where))}")


def load_state(where: Path) -> dict:
    try:
        state = json.loads((where / STATE).read_text())
    except (OSError, ValueError) as failed:
        sys.exit(f'read_first: {where} is not a root `read_first.py read` printed: {failed}')
    try:
        # This step is activity, so the next grade's sweep leaves a grade picked up after a week alone.
        os.utime(where / proof_dir.MARKER)
    except OSError as failed:
        sys.exit(f'read_first: the root this grade needs is gone: {failed}. Run `read` again.')
    return state


def suspects(where: Path) -> list[str]:
    """The reader's report as suspects without their numbers. What it wrote outside its numbered items is the last of them,
    whatever it says, since a reader often puts more bugs there. A missing or empty report stops the grade: nothing else
    would have looked for every kind of bug."""
    report = where / grade_mode.SCAN_REPORT
    try:
        items, rest = grade_prep.suspect_items(report.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError) as failed:
        sys.exit(f'read_first: no report to rank at {report}: {failed}. Dispatch the reader again.')
    if not items:
        sys.exit(f'read_first: the report at {report} is empty. Dispatch the reader again.')
    return [SUSPECT_LEAD.sub('', item, count=1) for item in items] + ([f'{OUTSIDE_ITEMS}\n{rest}'] if rest else [])


def numbered(items: list[str]) -> str:
    return '\n\n'.join(f'S{n} {item}' for n, item in enumerate(items, 1))


def rank_prompt(where: Path, state: dict) -> list[str]:
    """What the ranker is told: the change, what is settled, the ranks, the tags, and the suspects."""
    skill, root = HERE.parent, Path(state['repository'])
    tags = lens_tags(skill, own_lenses(root))
    return [f'- Write your ranks to: {where / RANKS}', f"- Repository: {state['repository']}", f"- Base: {state['base']}",
            f"- Branch base: {state['branchBase']} (where the whole branch began)", f"- Head: {state['head']}",
            f"- Change: `{state['change']}`", '',
            'Settled at the head: ' + (state['settled'] or 'nothing was given.'), '',
            'Declined review findings, with reasons: ' + (state['declined'] or 'none.'), '',
            '===== how to rank =====', '', ranking_rules(skill), '',
            '===== kinds of defect, to tag each one with =====', '', *[f'- {lens}: {title}' for lens, title in tags], '',
            '===== suspects =====', '', numbered(state['suspects'])]


def own_lenses(root: Path) -> str | None:
    lens_file = root / grade_mode.load_config(root)['lenses']
    return lens_file.read_text() if lens_file.is_file() else None


def rank(where: Path) -> None:
    state = load_state(where)
    # What was ranked is what `block` prints, whatever becomes of the report.
    state['suspects'] = suspects(where)
    write_json(where / STATE, state)
    # Ranks from an earlier run of this step are of another report.
    (where / RANKS).unlink(missing_ok=True)
    prompt = where / 'prompt.md'
    prompt.write_text('\n'.join(rank_prompt(where, state)) + '\n', encoding='utf-8')
    print('Dispatch one pr-grade:rank agent, with this line as its prompt, unchanged:\n')
    print(f"Read your pr-grade dispatch from {prompt} and run `{state['change']}` in your first turn, in parallel, then do "
          'exactly what it says.')
    print('\nWhen it returns, run this. Never rank or re-rank a suspect yourself:')
    print(f"block: python3 {shlex.quote(str(HERE / 'read_first.py'))} block {shlex.quote(str(where))}")


def read_ranks(text: str, handed: int) -> list[dict]:
    """The ranker's lines, in order: which suspect each defect came from, its rank, and its line as a finding is
    written. Any suspect with no line, or line that is no finding, stops the block, so nothing is dropped unseen."""
    found, wrong = [], []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(('#', '```')):
            continue
        match = RANK_LINE.match(line)
        finding = grade_block.FINDING.match(match[2]) if match else None
        if not finding or not 1 <= int(match[1]) <= handed:
            wrong.append(f'not a rank line: {line[:160]}')
            continue
        found.append({'suspect': int(match[1]), 'rank': finding[1], 'line': match[2]})
    missing = [f'S{n}' for n in range(1, handed + 1) if n not in {defect['suspect'] for defect in found}]
    if missing:
        wrong.append(f"no rank for {', '.join(missing)}")
    if wrong:
        sys.exit('read_first: ask the ranker, in one message, to write its file again:\n  ' + '\n  '.join(wrong))
    return found


def block(where: Path) -> None:
    state = load_state(where)
    if 'suspects' not in state:
        sys.exit(f'read_first: nothing in {where} was ranked yet. Run the rank: line first.')
    items, root = state['suspects'], Path(state['repository'])
    try:
        text = (where / RANKS).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as failed:
        sys.exit(f'read_first: no ranks to read at {where / RANKS}: {failed}. Ask the ranker for the file.')
    def as_read(item: str) -> str:
        """The reader's words behind a margin, so none reads as a field of the block, or as a finding when it opens with a rank."""
        return ''.join('\n' + ('| Reader: ' if grade_block.OPENS_WITH_RANK.match(line) else '| ') + line for line in item.splitlines())

    report, printed = [], set()
    for defect in read_ranks(text, len(items)):
        finding, suspect = defect['line'], defect['suspect']
        if defect['rank'] != 'P3':
            # Once per suspect, since one can yield many findings and a pull request body has a limit.
            finding += f'\n| Reported with S{suspect}, above.' if suspect in printed else f'\n| S{suspect}:' + as_read(items[suspect - 1])
            printed.add(suspect)
        report.append(finding)
    (where / 'ranked').mkdir(exist_ok=True)
    (where / 'ranked' / 'grade.md').write_text('\n\n'.join(report) + '\n', encoding='utf-8')
    lenses = grade_block.lens_ids(own_lenses(root))
    write_json(where / 'grade.json', {'repository': state['repository'], 'mode': grade_mode.READ_FIRST, 'base': state['base'],
                                      'head': state['head'], 'lenses': lenses, 'skipped': lenses, 'groups': {'ranked': []}})
    print(f"remove: {state['remove']}\n")
    print(grade_block.merge(where))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='command', required=True)
    reading = sub.add_parser('read', help='print the reader\'s dispatch')
    reading.add_argument('--base', default='origin/main', help='where the branch left, or on a re-grade the last commit graded')
    reading.add_argument('--branch-base', help='the branch this one left; default origin/main, else a local main or master')
    reading.add_argument('--settled', default='')
    reading.add_argument('--declined', default='')
    for name, text in (('rank', "hand the reader's report to a ranker"), ('block', 'print the grade its ranks make')):
        sub.add_parser(name, help=text).add_argument('root', type=Path)
    args = ap.parse_args()
    if args.command == 'read':
        read(args)
    else:
        (rank if args.command == 'rank' else block)(args.root.resolve())


if __name__ == '__main__':
    main()
