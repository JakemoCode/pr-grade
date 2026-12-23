#!/usr/bin/env python3
"""The read-first grade: one reader reports every bug, one agent ranks them, and only a P1 or P2 is proven.

    python3 read_first.py read [--base origin/main] [--settled TEXT] [--declined TEXT]
    python3 read_first.py rank <read root>
    python3 read_first.py split <read root>

Run each from inside the repository, in that order, and dispatch the agents each one prints. No lens is walked but one: a
change whose added code names a source or a sink of outside input also gets a grader holding the outside-input lens. The
grade block writes every other lens as `(off)`, and `grade_block.py check` takes such a block only when `readFirst` is true in
the base branch's config.

`read` prints the dispatch of one `pr-grade:scan` agent, with the first read's prompt word for word, for any change and
any round: on a re-grade `--base` is the last commit graded, so the reader sees the fix commits alone.

`rank` turns the reader's report into suspects. Up to SPLIT_ABOVE of them go to one `pr-grade:prove` agent, which ranks
each and proves the P1s and P2s. More go to one that only ranks, writing a line per defect to `ranks.md`.

`split` reads those lines, refuses a suspect left without one, lists each P3 as a finding with no proof, and hands the
P1s and P2s to provers, PER_PROVER at most to each, with the defects of one file kept together where they fit.

`rank` or `split`, whichever dispatched the provers, ends with the `merge:` line and the `remove:` line.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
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

# One agent both ranks and proves up to this many suspects.
SPLIT_ABOVE = 6
PER_PROVER = 6
STATE = 'read.json'
# Claude Code refuses a subagent's Write to report*.md, summary*.md, findings*.md and analysis*.md.
RANKS = 'ranks.md'
# The one lens this grade walks, and what in an added line of code calls for it: a source of outside input, or a sink.
OUTSIDE_LENS, OUTSIDE_FILE, OUTSIDE_GROUP = 'L17', 'outside-input.md', 'outside-input'
# Read against `words(line)`, so a word inside a longer name counts.
OUTSIDE_INPUT = re.compile(
    r'\b(req|requests?|params?|headers?|cookies?|referr?er|origin|redirect\w*|webhook\w*|oauth\w*|upload\w*|payload|urls?'
    r'|uris?|post message|inner html|raw html|html safe|execute|subprocess|argv|user input|form data)\b')
# `S3 P2 L9 src/cache.ts:78 in Cache.evict - the log omits the key (rule: ...)`
RANK_LINE = re.compile(r'^[-*]?[ \t]*S(\d+)[ \t:.]+(P[123][ \t].+)$')
LENS_TITLE = re.compile(r'(?m)^###[ \t]+(L\d+)\.[ \t]*(.+?)[ \t]*$')
SUSPECT_LEAD = re.compile(r'^S\d+ ')
# A list item, or a file and line: what a reader writes about a bug, and not in a closing remark.
LISTS_A_BUG = re.compile(r'(?m)^[ \t]*[-*+][ \t]+\S|[\w/.-]+\.\w+:\d+')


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


def fields_of(made: list[str]) -> dict[str, str]:
    return dict(line.split(': ', 1) for line in made if ': ' in line)


def copy_notes(made: list[str]) -> list[str]:
    return [line for line in made if line.startswith(('not linked', 'missing', 'warning', 'note', 'linked'))]


def make_copies(state: dict, names: list[str], keeps_proofs: bool = True) -> tuple[Path, dict[str, str], list[str]]:
    root = Path(state['repository'])
    try:
        made = proof_dir.make(root, state['head'], names, grade_mode.load_config(root), Path(tempfile.gettempdir()),
                              since=state['base'], keeps_proofs=keeps_proofs)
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
    changed = [path for path in git(root, '-c', 'core.quotePath=false', 'diff', '--name-only', '--no-renames', fork,
                                    head).stdout.split('\n') if path]
    if not changed:
        sys.exit(f'read_first: no committed changes since {args.base}; nothing to grade')
    excludes = ''.join(' ' + shlex.quote(f':!{path}') for path in sorted(changed)
                       if path.rsplit('/', 1)[-1] in grade_prep.LOCKS)
    state = {'repository': str(root), 'base': fork, 'head': head, 'settled': args.settled, 'declined': args.declined,
             'change': f'git -C {shlex.quote(str(root))} diff {fork} {head} -- .{excludes}',
             'outside': takes_outside_input(root, fork, head, changed, grade_mode.load_config(root))}
    where, fields, notes = make_copies(state, ['read'], keeps_proofs=False)
    (where / STATE).write_text(json.dumps(state, indent=1) + '\n')
    refused = [note for note in notes if note.startswith(('not linked', 'missing'))]
    print('Dispatch one pr-grade:scan agent now, with this line as its prompt, unchanged:\n')
    print(grade_mode.SCAN_PROMPT.format(base=fork, head=head)
          + f' Write the report to {where / grade_mode.SCAN_REPORT} with the Write tool.'
          + f" Your proof copy: {fields['copy read']} (a clone of {head} outside the repository, yours alone)."
          + f" Your scratch directory: {fields['scratch read']}."
          + (f" In your copy: {'; '.join(refused)}." if refused else ''))
    print('\nWhen it returns, run this. Never read its report:')
    print(f"rank: python3 {shlex.quote(str(HERE / 'read_first.py'))} rank {shlex.quote(str(where))}")


def words(line: str) -> str:
    """The line in lower case with each name cut into its words: `callbackUrl` and `callback_url` read `callback url`."""
    line = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', line)
    return re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1 \2', line).replace('_', ' ').lower()


def takes_outside_input(root: Path, fork: str, head: str, changed: list[str], config: dict) -> bool:
    """Whether any line of code the change adds names a source or a sink of outside input. Tests and documentation do
    not count. A change it misses gets no lens, so the words lean wide."""
    code = [path for path in changed if not grade_mode.matches(path, config['tests'] + config['notCode'])]
    if not code:
        return False
    # Bytes, since a changed file need not be UTF-8.
    diff = subprocess.run(['git', '--literal-pathspecs', 'diff', '-U0', fork, head, '--', *code], cwd=root,
                          capture_output=True, check=True).stdout.decode('utf-8', 'replace')
    return any(OUTSIDE_INPUT.search(words(line)) for line in diff.splitlines()
               if line.startswith('+') and not line.startswith('+++'))


def load_state(where: Path) -> dict:
    try:
        return json.loads((where / STATE).read_text())
    except (OSError, ValueError) as failed:
        sys.exit(f'read_first: {where} is not a root `read_first.py read` printed: {failed}')


def suspects(where: Path) -> tuple[list[str], str]:
    """The reader's report as suspects without their numbers, and the rest of it. A missing or empty report stops the
    grade: with no lens walked, nothing else would have looked at the change. Bugs listed outside the numbered items are one
    more suspect, so none is dropped unseen."""
    report = where / grade_mode.SCAN_REPORT
    try:
        items, rest = grade_prep.suspect_items(report.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError) as failed:
        sys.exit(f'read_first: no report to rank at {report}: {failed}. Dispatch the reader again.')
    if not items:
        sys.exit(f'read_first: the report at {report} is empty. Dispatch the reader again.')
    items = [SUSPECT_LEAD.sub('', item, count=1) for item in items]
    if LISTS_A_BUG.search(rest):
        # A reader often puts its minor bugs under a heading after the numbered ones. As a suspect they need a rank.
        items, rest = [*items, f'Listed outside the numbered items:\n{rest}'], ''
    return items, rest


def numbered(items: list[str]) -> str:
    return '\n\n'.join(f'S{n} {item}' for n, item in enumerate(items, 1))


def change_block(state: dict, notes: list[str]) -> list[str]:
    return [f"- Repository: {state['repository']}", f"- Base: {state['base']}", f"- Head: {state['head']}",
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


def hand_out(read_root: Path, state: dict, jobs: dict[str, tuple[str, list[str], str]], listed: str = '',
             ranks: dict[str, list[str]] | None = None) -> None:
    """Make the proof copies, write each prover's prompt, record the grade for the merge, and print what to run.
    `jobs` maps a prover to its task, its suspects, and the rest of the report. `listed` is the report the ranker's
    P3s make, which the merge reads as one more group's. `ranks` holds the rank each prover's suspects were given, which the
    merge holds it to."""
    outside = [OUTSIDE_GROUP] if state['outside'] else []
    where, fields, notes = make_copies(state, [*jobs, *outside] or ['none'])
    try:
        lens_file = Path(state['repository']) / grade_mode.load_config(Path(state['repository']))['lenses']
        off = [lens for lens in grade_block.lens_ids(lens_file.read_text() if lens_file.is_file() else None)
               if not outside or lens != OUTSIDE_LENS]
        meta = {'repository': state['repository'], 'mode': grade_mode.READ_FIRST, 'base': state['base'],
                'head': state['head'], 'lenses': off + ([OUTSIDE_LENS] if outside else []), 'skipped': off,
                'groups': {**({'ranked': []} if listed else {}), **{name: [] for name in jobs},
                           **{name: [OUTSIDE_LENS] for name in outside}},
                'suspects': {name: len(items) for name, (_, items, _) in jobs.items()}, 'ranks': ranks or {}}
        (where / 'grade.json').write_text(json.dumps(meta, indent=1) + '\n')
        if listed:
            (where / 'ranked').mkdir()
            (where / 'ranked' / 'grade.md').write_text(listed, encoding='utf-8')
        if jobs:
            print('Dispatch one pr-grade:prove agent per line, all at once, with the line as its prompt, unchanged:\n')
        for name, (task, items, rest) in jobs.items():
            dispatch(where / name / 'prompt.md',
                     [f'Task: {task}', '', *prover_block(name, where, fields), *shared(state, notes), '',
                      '===== suspects =====', '', numbered(items),
                      *(['', 'The rest of the report, which numbers no suspect:', '', rest] if rest else [])],
                     state['change'])
        if outside:
            print('\nThe change handles outside input. Dispatch one pr-grade:grade agent beside them, with this line as its '
                  'prompt, unchanged:\n')
            skill = HERE.parent
            lens = (skill / OUTSIDE_FILE).read_text(encoding='utf-8')
            rules = grade_prep.skill_lens_text(grade_prep.skill_texts(skill)[0])
            if rules is None:
                sys.exit(f'read_first: {skill} does not hold sections 3 to 5, which the outside-input lens is graded by')
            dispatch(where / OUTSIDE_GROUP / 'prompt.md',
                     [f'Apply pr-grade lenses {OUTSIDE_LENS} to the change below.', '',
                      *prover_block(OUTSIDE_GROUP, where, fields), *change_block(state, notes), '- Lens file: none', '',
                      '===== lens text =====', '', 'This is the whole of your lens and the rules you grade by, so read no '
                      'other file for them.', '', lens[lens.index('### '):], '', rules[1]], state['change'])
        print(('\nWhen every one has returned, run' if jobs or outside else 'Nothing ranks P1 or P2, so nothing needs a proof. Run')
              + ' this and paste the block it prints:')
        print(f"merge: python3 {shlex.quote(str(HERE / 'grade_block.py'))} merge {shlex.quote(str(where))}")
        print(f"remove: {fields['remove']} {shlex.quote(str(read_root))}")
    except BaseException:
        proof_dir.remove(where, drop_proofs=True)
        raise


def rank(where: Path) -> None:
    state = load_state(where)
    items, rest = suspects(where)
    if len(items) <= SPLIT_ABOVE:
        hand_out(where, state, {'prove': ('rank every suspect, then prove each one you rank P1 or P2.', items, rest)})
        return
    print('Dispatch one pr-grade:prove agent, with this line as its prompt, unchanged:\n')
    dispatch(where / 'prompt.md',
             ['Task: rank only. Prove nothing and run nothing but git.', '',
              f'- Write your ranks to: {where / RANKS}', *shared(state, []), '',
              '===== suspects =====', '', numbered(items),
              *(['', 'The rest of the report, which numbers no suspect:', '', rest] if rest else [])], state['change'])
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
    items, _ = suspects(where)
    try:
        text = (where / RANKS).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as failed:
        sys.exit(f'read_first: no ranks to split at {where / RANKS}: {failed}. Ask the ranker for the file.')
    defects = read_ranks(text, len(items))
    notes = [defect for defect in defects if defect['rank'] == 'P3']
    listed = '\n\n'.join(f"{defect['line']}\nReported by the first read. Not proven: a P3 gets no proof." for defect in notes)
    jobs, ranks = {}, {}
    for number, group in enumerate(batches([defect for defect in defects if defect['rank'] != 'P3']), 1):
        handed = [f"ranked {defect['line']}\nThe reader's words:\n{items[defect['suspect'] - 1]}" for defect in group]
        ranks[f'prove-{number}'] = [defect['rank'] for defect in group]
        jobs[f'prove-{number}'] = ('prove each suspect. Each one is ranked, and the merge holds you to a P1 or P2: refute '
                                   'it with a test, or it blocks. Settle the ranked defect alone when the reader wrote '
                                   'of several.', handed, '')
    hand_out(where, state, jobs, listed + '\n' if listed else '', ranks)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='command', required=True)
    reading = sub.add_parser('read', help='print the reader\'s dispatch')
    reading.add_argument('--base', default='origin/main', help='where the branch left, or the last commit graded')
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
