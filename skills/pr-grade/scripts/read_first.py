#!/usr/bin/env python3
"""The read-first grade: one reader reports every bug, one agent ranks them, and only a P1 or P2 is proven.

    python3 read_first.py read [--base origin/main] [--branch-base REF] [--settled TEXT] [--declined TEXT]
    python3 read_first.py rank <read root>
    python3 read_first.py split <read root>

Run each from inside the repository, in that order, and dispatch the agents each one prints. No lens is walked but one: a
change that touches code also gets a grader holding the outside-input lens, which works while the reader does. The grade block writes every other lens as
`(off)`, and that one too when no code changed.
`grade_block.py check` takes such a block only when `readFirst` is true in the base branch's config, and `read` warns when it
is not.

`read` prints the dispatch of one `pr-grade:scan` agent, with the first read's prompt word for word, for any change and
any round: on a re-grade `--base` is the last commit graded, so the reader sees the fix commits alone. The agents that rank
and prove are also told where the whole branch began, `--branch-base`, since a bug an earlier round added is not an old one.

`rank` turns the reader's report into suspects, with whatever it wrote outside its numbered items as one more, and each
defect the outside-input grader saw outside its lens as another. Up to SPLIT_ABOVE of them go to one `pr-grade:prove` agent, which ranks
each and proves the P1s and P2s. More go to one that only ranks, writing a line per defect to `ranks.md`.

`split` reads those lines, refuses a suspect left without one, lists each P3 as a finding with no proof, and hands the
P1s and P2s to provers, PER_PROVER at most to each, with the defects of one file kept together where they fit.

`rank` or `split`, whichever dispatched the provers, ends with the `merge:` line and the `remove:` line.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shlex
import shutil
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

# One agent both ranks and proves up to this many suspects: six bugs, and what the reader wrote around them.
SPLIT_ABOVE = 7
PER_PROVER = 6
STATE = 'read.json'
# Claude Code refuses a subagent's Write to report*.md, summary*.md, findings*.md and analysis*.md.
RANKS = 'ranks.md'
# The one lens this grade walks, on any change that touches code.
OUTSIDE_LENS, OUTSIDE_FILE, OUTSIDE_GROUP = 'L17', 'outside-input.md', 'outside-input'
# `S3 P2 L9 src/cache.ts:78 in Cache.evict - the log omits the key (rule: ...)`
RANK_LINE = re.compile(r'^[-*]?[ \t]*S(\d+)[ \t:.]+(P[123][ \t].+)$')
LENS_TITLE = re.compile(r'(?m)^###[ \t]+(L\d+)\.[ \t]*(.+?)[ \t]*$')
SUSPECT_LEAD = re.compile(r'^S\d+ ')
# agents/prove.md says how an agent answers it.
OUTSIDE_ITEMS = 'Written outside the numbered items:'
SIDE_NOTE = 'Seen by the outside-input grader, outside its lens, and not proven:'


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


def make_copies(state: dict, names: list[str], keeps_proofs: bool = True,
                into: Path | None = None) -> tuple[Path, dict[str, str], list[str]]:
    root = Path(state['repository'])
    try:
        made = proof_dir.make(root, state['head'], names, grade_mode.load_config(root), Path(tempfile.gettempdir()),
                              since=state['base'], keeps_proofs=keeps_proofs, into=into)
    except subprocess.CalledProcessError as failed:
        sys.exit(f"read_first: making the proof copies failed at `{' '.join(failed.cmd)}`: {(failed.stderr or '').strip()}")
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
             'declined': args.declined, 'change': f'git -C {shlex.quote(str(root))} diff {fork} {head} -- .{excludes}',
             'outsideLens': outside_lens(root, config)}
    base_config = git(root, 'show', f'{branch_base}:{grade_mode.CONFIG}', check=False)
    refusable = not grade_mode.load_config(root, base_config.stdout if base_config.returncode == 0 else '')['readFirst']
    copying = grade_mode.scan_proof_copy(config)
    where, fields, notes = make_copies(state, ['read'] if copying else [], keeps_proofs=False)
    roots = [where]
    try:
        # The grade's own root, which the provers join later. The reader's is apart, since it keeps no proofs.
        state['outside'] = bool(grade_mode.code_files(changed, config))
        made = make_copies(state, [OUTSIDE_GROUP] if state['outside'] else [])
        roots.append(made[0])
        state['gradeRoot'] = str(made[0])
        write_json(where / STATE, state)
        if refusable:
            # `check` reads the base branch's config, so the branch that turns the setting on cannot use it.
            print(f'warning: the base branch, {branch_base}, does not set `readFirst` to true in {grade_mode.CONFIG}, so '
                  '`grade_block.py check` refuses the block this grade prints. Dispatch nothing below and grade with the lenses, '
                  'unless no check reads the block. To drop what this made, remove: '
                  f"{fields['remove']}{''.join(' ' + shlex.quote(str(root)) for root in roots[1:])}", file=sys.stderr)
        print_reads(state, where, fields if copying else None, notes, made if state['outside'] else None)
    except BaseException:
        for root in roots:
            proof_dir.remove(root, drop_proofs=True)
        raise


def outside_lens(root: Path, config: dict) -> str:
    """The id the outside-input lens goes by. A repository may have a lens of its own under L17, which nobody walks here."""
    own = own_lenses(root, config)
    return OUTSIDE_LENS if OUTSIDE_LENS not in own else f'L{max(int(lens[1:]) for lens in own) + 1}'


def own_lenses(root: Path, config: dict) -> list[str]:
    lens_file = root / config['lenses']
    return grade_block.lens_ids(lens_file.read_text() if lens_file.is_file() else None)


def print_reads(state: dict, where: Path, copy: dict[str, str] | None, notes: list[str],
                outside: tuple[Path, dict[str, str], list[str]] | None) -> None:
    """Print the reader's dispatch, the outside-input grader's when `outside` holds its copy, and the `rank:` line. `copy` is
    the reader's own proof copy, or None when the config gives it none."""
    head = state['head']
    refused = [note for note in notes if note.startswith(('not linked', 'missing'))]
    print('Dispatch one pr-grade:scan agent now, with this line as its prompt, unchanged:\n')
    print(grade_mode.SCAN_PROMPT.format(base=state['base'], head=head)
          + f' Write the report to {where / grade_mode.SCAN_REPORT} with the Write tool.'
          + (f" Your proof copy: {copy['copy read']} (a clone of {head} outside the repository, yours alone)."
             f" Your scratch directory: {copy['scratch read']}." if copy else '')
          + (f" In your copy: {'; '.join(refused)}." if copy and refused else ''))
    lens = state['outsideLens']
    if outside:
        print('\nDispatch one pr-grade:grade agent beside it, in the same message, with this line as its prompt, unchanged. It '
              'holds the outside-input lens:\n')
        root, fields, copied = outside
        skill = HERE.parent
        text = (skill / OUTSIDE_FILE).read_text(encoding='utf-8')
        rules = grade_prep.skill_lens_text(grade_prep.skill_texts(skill)[0])
        if rules is None:
            sys.exit(f'read_first: {skill} does not hold sections 3 to 5, which the outside-input lens is graded by')
        dispatch(root / OUTSIDE_GROUP / 'prompt.md',
                 [f'Apply pr-grade lenses {lens} to the change below.', '',
                  *prover_block(OUTSIDE_GROUP, root, fields), *change_block(state, copied), '- Lens file: none', '',
                  'Another agent ranks each item under `Outside my lenses` and proves the serious ones, so prove none of them. '
                  'Write one item per defect, with its file and line and what breaks.', '',
                  '===== lens text =====', '', 'This is the whole of your lens and the rules you grade by, so read no '
                  'other file for them.', '', text[text.index('### '):].replace(OUTSIDE_LENS, lens), '', rules[1]],
                 state['change'])
    else:
        print(f'\nThe change touches no code, so the outside-input lens does not run, and the block says `{lens} '
              f'{grade_block.OFF}`.')
    print('\nWhen ' + ('both have' if outside else 'it has') + ' returned, run this. Never read a report:')
    print(f"rank: python3 {shlex.quote(str(HERE / 'read_first.py'))} rank {shlex.quote(str(where))}")


def load_state(where: Path) -> dict:
    try:
        state = json.loads((where / STATE).read_text())
    except (OSError, ValueError) as failed:
        sys.exit(f'read_first: {where} is not a root `read_first.py read` printed: {failed}')
    if 'gradeRoot' not in state:
        sys.exit(f'read_first: another version of this script made {where}. Run `read` again.')
    if (Path(state['gradeRoot']) / 'grade.json').is_file():
        sys.exit(f"read_first: this grade was handed out already. Each prover's prompt is in {state['gradeRoot']}/<prover>/prompt.md, "
                 f"and the merge line is: python3 {shlex.quote(str(HERE / 'grade_block.py'))} merge "
                 f"{shlex.quote(state['gradeRoot'])}. To start over, run `read` again.")
    try:
        # This step is activity, so the next grade's sweep leaves a grade picked up after a week alone.
        for root in (where, Path(state['gradeRoot'])):
            os.utime(root / proof_dir.MARKER)
    except OSError as failed:
        sys.exit(f'read_first: a root this grade needs is gone: {failed}. Run `read` again.')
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


def side_notes(state: dict) -> tuple[str | None, list[str]]:
    """The outside-input grader's report, and each defect it saw outside its lens, as it wrote it. No report stops the grade,
    since what it saw has to be ranked with the reader's bugs. So does one the merge would have to ask it about: the merge
    reads the text returned here, whatever becomes of the file."""
    if not state['outside']:
        return None, []
    report = Path(state['gradeRoot']) / OUTSIDE_GROUP / 'grade.md'
    try:
        text = report.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as failed:
        sys.exit(f'read_first: no report from the outside-input grader at {report}: {failed}. When it stopped at its turn limit, '
                 'send it: "Stop investigating and write your report now, from what you have." Otherwise dispatch it again.')
    read = grade_block.read_report(text)
    if wrong := grade_block.to_rewrite(read, state['outsideLens']):
        sys.exit('read_first: ask the outside-input grader, in one message, to write its report again, then run this again:\n  '
                 + '\n  '.join(wrong))
    return text, grade_block.outside_items(read['fields'])


def numbered(items: list[str]) -> str:
    return '\n\n'.join(f'S{n} {item}' for n, item in enumerate(items, 1))


def change_block(state: dict, notes: list[str]) -> list[str]:
    return [f"- Repository: {state['repository']}", f"- Base: {state['base']}",
            f"- Branch base: {state['branchBase']} (where the whole branch began)", f"- Head: {state['head']}",
            f"- Change: `{state['change']}`", *[f'- {note}' for note in notes], '',
            'Settled at the head, do not re-run: ' + (state['settled'] or 'nothing was given, so run only what a proof '
                                                      'needs, never the whole suite.'), '',
            'Declined review findings, with reasons: ' + (state['declined'] or 'none.'), '']


def shared(state: dict, notes: list[str]) -> list[str]:
    """What every agent after the reader is told: the change, what is settled, the ranks, and the tags."""
    skill, root = HERE.parent, Path(state['repository'])
    lens_file = root / grade_mode.load_config(root)['lenses']
    tags = lens_tags(skill, lens_file.read_text() if lens_file.is_file() else None)
    return [*change_block(state, notes),
            '===== how to rank =====', '', ranking_rules(skill), '',
            '===== kinds of defect, to tag each one with =====', '',
            *[f'- {lens}: {title}' for lens, title in tags]]


def prover_block(name: str, where: Path, fields: dict[str, str]) -> list[str]:
    return [f"- Your proof copy: {fields[f'copy {name}']} (a clone of the head commit, yours alone; not the repository)",
            f"- Your scratch directory: {fields[f'scratch {name}']}",
            f"- Your proofs directory: {fields[f'proofs {name}']}",
            f"- Your refuted directory: {Path(fields[f'proofs {name}']) / 'refuted'}",
            f"- Write your report to: {where / name / 'grade.md'}"]


def dispatch(prompt: Path, lines: list[str], change: str) -> None:
    prompt.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'Read your pr-grade dispatch from {prompt} and run `{change}` in your first turn, in parallel, then do '
          'exactly what it says.')


def hand_out(read_root: Path, state: dict, jobs: dict[str, tuple[str, list[str]]], listed: str = '',
             ranks: dict[str, list[str]] | None = None) -> None:
    """Add the proof copies to the grade's root, write each prover's prompt, record the grade for the merge, and print what to run.
    `jobs` maps a prover to its task and its suspects. `listed` is the report the ranker's
    P3s make, which the merge reads as one more group's. `ranks` holds the rank each prover's suspects were given, which the
    merge holds it to."""
    root = Path(state['gradeRoot'])
    # `grade.json` is written last and `load_state` found none, so these are what a killed run left.
    for left in [root / 'prove', *root.glob('prove-*'), root / 'ranked']:
        shutil.rmtree(left, ignore_errors=True)
    where, fields, notes = make_copies(state, list(jobs), into=root)
    try:
        repository, outside, lens = Path(state['repository']), state['outside'], state['outsideLens']
        own = own_lenses(repository, grade_mode.load_config(repository))
        meta = {'repository': state['repository'], 'mode': grade_mode.READ_FIRST, 'base': state['base'],
                'head': state['head'], 'lenses': [*own, lens], 'skipped': own if outside else [*own, lens],
                'groups': {**({'ranked': []} if listed else {}), **{name: [] for name in jobs},
                           **({OUTSIDE_GROUP: [lens]} if outside else {})},
                'suspects': {name: len(items) for name, (_, items) in jobs.items()}, 'ranks': ranks or {},
                'reports': {OUTSIDE_GROUP: state['outsideReport']} if outside else {}}
        if listed:
            (where / 'ranked').mkdir()
            (where / 'ranked' / 'grade.md').write_text(listed, encoding='utf-8')
        if jobs:
            print('Dispatch one pr-grade:prove agent per line, all at once, with the line as its prompt, unchanged:\n')
        for name, (task, items) in jobs.items():
            dispatch(where / name / 'prompt.md',
                     [f'Task: {task}', '', *prover_block(name, where, fields), *shared(state, notes), '',
                      '===== suspects =====', '', numbered(items)], state['change'])
        write_json(where / 'grade.json', meta)
        print(('\nWhen every one has returned, run' if jobs else 'Nothing ranks P1 or P2, so nothing needs a proof. Run')
              + ' this and paste the block it prints:')
        print(f"merge: python3 {shlex.quote(str(HERE / 'grade_block.py'))} merge {shlex.quote(str(where))}")
        print(f"remove: {fields['remove']} {shlex.quote(str(read_root))}")
    except BaseException:
        # What this call added, and nothing else: the outside-input grader's report and proof tests are here too.
        for name in [*jobs, 'ranked']:
            shutil.rmtree(where / name, ignore_errors=True)
        (where / 'grade.json').unlink(missing_ok=True)
        raise


def rank(where: Path) -> None:
    state = load_state(where)
    state['outsideReport'], seen = side_notes(state)
    items = state['suspects'] = suspects(where) + [f'{SIDE_NOTE}\n{note}' for note in seen]
    # What was ranked is what `split` hands on, whatever becomes of the reports.
    write_json(where / STATE, state)
    if len(items) <= SPLIT_ABOVE:
        hand_out(where, state, {'prove': ('rank every suspect, then prove each one you rank P1 or P2.', items)})
        return
    print('Dispatch one pr-grade:prove agent, with this line as its prompt, unchanged:\n')
    dispatch(where / 'prompt.md',
             ['Task: rank only. Prove nothing and run nothing but git.', '',
              f'- Write your ranks to: {where / RANKS}', *shared(state, []), '',
              '===== suspects =====', '', numbered(items)], state['change'])
    print('\nWhen it returns, run this. Never rank or re-rank a suspect yourself:')
    print(f"split: python3 {shlex.quote(str(HERE / 'read_first.py'))} split {shlex.quote(str(where))}")


def read_ranks(text: str, handed: int) -> list[dict]:
    """The ranker's lines, in order: which suspect each defect came from, its rank, and its line as a finding is
    written. Any suspect with no line, or line that is no finding, stops the split, so nothing is dropped unseen."""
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
        found.append({'suspect': int(match[1]), 'rank': finding[1], 'file': finding[3], 'line': match[2]})
    missing = [f'S{n}' for n in range(1, handed + 1) if n not in {defect['suspect'] for defect in found}]
    if missing:
        wrong.append(f"no rank for {', '.join(missing)}")
    if wrong:
        sys.exit('read_first: ask the ranker, in one message, to write its file again:\n  ' + '\n  '.join(wrong))
    return found


def batches(defects: list[dict]) -> list[list[dict]]:
    """The defects in groups of PER_PROVER at most. One file's stay together unless it holds more than a group does."""
    by_file: dict[str, list[dict]] = {}
    for defect in defects:
        by_file.setdefault(defect['file'], []).append(defect)
    groups: list[list[dict]] = []
    for held in sorted(by_file.values(), key=len, reverse=True):
        for start in range(0, len(held), PER_PROVER):
            part = held[start:start + PER_PROVER]
            home = next((group for group in groups if len(group) + len(part) <= PER_PROVER), None)
            if home is None:
                groups.append(part)
            else:
                home += part
    return groups


def split(where: Path) -> None:
    state = load_state(where)
    if 'suspects' not in state:
        sys.exit(f'read_first: nothing in {where} was ranked yet. Run the rank: line first.')
    items = state['suspects']
    try:
        text = (where / RANKS).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as failed:
        sys.exit(f'read_first: no ranks to split at {where / RANKS}: {failed}. Ask the ranker for the file.')
    defects = read_ranks(text, len(items))
    notes = [defect for defect in defects if defect['rank'] == 'P3']
    listed = '\n\n'.join(f"{defect['line']}\nReported by a first read. Not proven: a P3 gets no proof." for defect in notes)
    jobs, ranks = {}, {}
    for number, group in enumerate(batches([defect for defect in defects if defect['rank'] != 'P3']), 1):
        handed = [f"ranked {defect['line']}\nAs reported:\n{items[defect['suspect'] - 1]}" for defect in group]
        ranks[f'prove-{number}'] = [defect['rank'] for defect in group]
        jobs[f'prove-{number}'] = ('prove each suspect. Each one is ranked, and the merge holds you to a P1 or P2: refute '
                                   'it with a test, or it blocks. Settle the ranked defect alone when the report wrote '
                                   'of several.', handed)
    hand_out(where, state, jobs, listed + '\n' if listed else '', ranks)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='command', required=True)
    reading = sub.add_parser('read', help='print the reader\'s dispatch')
    reading.add_argument('--base', default='origin/main', help='where the branch left, or on a re-grade the last commit graded')
    reading.add_argument('--branch-base', help='the branch this one left; default origin/main, else a local main or master')
    reading.add_argument('--settled', default='')
    reading.add_argument('--declined', default='')
    for name, text in (('rank', "hand the reader's report to a ranker"), ('split', 'hand the P1s and P2s to provers')):
        sub.add_parser(name, help=text).add_argument('root', type=Path)
    args = ap.parse_args()
    if args.command == 'read':
        read(args)
    else:
        (rank if args.command == 'rank' else split)(args.root.resolve())


if __name__ == '__main__':
    main()
