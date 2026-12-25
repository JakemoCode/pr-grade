# pr-grade

A Claude Code plugin that grades a change the way an external reviewer will, before you push it.

A correctness review asks whether the code does the right thing. The defects that get past one are usually somewhere else: in the operation a timeout stopped waiting for, which still holds its connection; in the second caller nobody had in mind; in the records an older version wrote that the new reader now rejects. One pull request went through two design proposals, an adversarial breaker, two rounds of high-effort review, and six acceptance verifiers, and a bot reviewer still found a P1 in about a minute. Every pass had looked at the connection pool. None asked what happened to the read the timeout abandoned.

pr-grade has one agent read the change and report every bug it sees, and a second agent, never the session that wrote the code, rank them. A serious bug blocks, and the score goes into the PR body, where a CI check can enforce it. A repository that wants more can turn on the lens grade: fourteen lenses that ask those questions on purpose, with every finding proven by running something.

## Install

```
/plugin marketplace add JakemoCode/pr-grade
/plugin install pr-grade@jakemocode
```

To update later, run this in the shell, then `/reload-plugins` in the session:

```
claude plugin marketplace update jakemocode && claude plugin update pr-grade@jakemocode
```

The scripts need Python 3.9 or later and nothing outside the standard library. The CI check and pull-request-body history also need an authenticated `gh`. The check-then-act scanner needs Node and the repository's own `typescript` package to read TypeScript and JavaScript; it reads Python with no extra setup. The near-miss table runs a JavaScript or TypeScript regex through `node` when it is on `PATH`, and lists it as found and not run otherwise.

## What it does

Commit, then run `/pr-grade`.

1. **Read.** One Opus `pr-grade:scan` agent reads the change and reports every bug it sees.
2. **Rank.** One `pr-grade:rank` agent ranks each one: P1 or P2 blocks, P3 is a note.
3. **Score.** `read_first.py block` prints the whole `## Grade` block, ready to paste into the PR body.
4. **Fix and re-grade.** Whoever fixes a bug writes the test that shows it. The next round reads the fix alone, until nothing blocks.

On 15 public pull requests with 53 known bugs, this listed 38 and blocked on 26, for $1.17 and 3.3 minutes a review. 90 of its 106 blocking findings were real as written, 15 were overstated, and 1 was wrong. See [the read-first grade](skills/pr-grade/read-first.md).

### The lens grade

With `"readFirst": false` in `.claude/pr-grade.json`, `/pr-grade` grades with the lenses. Run your usual code review first, fix what it proves, and commit.

1. **Prepare.** `grade_prep.py` reads the branch and picks a mode from what it touches: grade in the current thread, in one subagent, or fan out one subagent per lens group. It lists the callers of every function the branch modified, scans for check-then-act windows, runs each changed predicate against near misses, replays recorded state through any changed reader, and makes a throwaway clone of the head commit for each grader to run proofs in.
2. **Grade.** Each `pr-grade:grade` agent applies its lenses to the diff. A finding counts only with a run behind it, usually a test that fails against the unfixed code. Anything a grader believes but cannot demonstrate goes under `Could not verify`. On the first round of a change over 150 changed lines, one Opus `pr-grade:scan` agent reads it first, asked only to report every bug it finds, and its report reaches the grader holding L9 as numbered suspects to prove, refute with a passing test it keeps for the merge to find, or list as not verified.
3. **Merge and score.** `grade_block.py merge` combines the graders' reports and prints the lowest score the rules allow, what it leaves to your judgment, and the whole `## Grade` block with every finding and its proof, ready to paste into the PR body.
4. **Fix and re-grade.** Move each finding's proof test to its repository path and commit it alone, then commit the fixes and grade the fix commits alone with `grade_prep.py --base <last graded commit>`. Repeat until a round finds no P1 or P2.
5. **Enforce.** `grade_block.py check <pr>` refuses a PR whose grade is missing, below 5/5, missing a lens, in a cheaper mode than its files need, or older than its code. A read-first grade has one mode, so only the other rules apply to it.

Hand the graders the review findings you declined, each with its reason. They treat those as known and spend their turns elsewhere. Any review works: Claude Code's `/code-review`, another plugin, a second model, or a person's comments. Without one, pr-grade still runs, but the graders spend turns re-finding what the review would have caught.

## Why it works

**The author does not judge the bugs.** One agent finds them, another ranks them, and the session that wrote the change does neither. Asked to list every bug and nothing else, a strong model finds nearly all that a longer process does.

**The fix is graded too.** A repair is the most likely place for the next defect. In the run the lenses came from, the fix for one finding introduced the next one three times in a row, with the test suite green each time.

**The grade is bound to a commit.** The block records the SHA it graded, and the check compares it with the PR head through GitHub. A commit pushed after the grade fails the check until it is graded. The check reads its config from the base branch, so a PR cannot loosen the rules it is checked against.

The lens grade adds three more:

**Each lens is a defect that already escaped a careful review.** The lenses are questions a correctness review does not ask by habit. A repository adds its own whenever a reviewer finds something no lens names.

**A finding needs a run.** A failing test, or real inputs producing a wrong state. This keeps plausible-sounding findings out of the score and keeps real ones from being argued away.

**Silent-failure code gets more graders.** Code where a defect would pass every test (CI, gates, persistence, hooks, migrations) raises the mode, and so does code the config has not classified yet. Cheap grading is the failure nobody reports, so unknown code defaults to the expensive side.

## The fourteen lenses

| Lens | What it asks |
|---|---|
| L1. Abandoned work | For every timeout, race, early return, cancel, and retry: what happens to the operation nobody is waiting for any more? It still runs, still holds what it held, and still writes when it lands. |
| L2. Shared bounded resources | For every pool, queue, lock, cache, and rate limit the change touches: what is the bound, who else uses it, and what happens when it is reached? |
| L3. Unguarded failure reach | Where does a failure in the new code go? A handler, job, or listener that a framework calls may log an uncaught error, drop it, or end the process. |
| L4. Every other caller | The change was written with one caller in mind. What does it do to the others? A default that was right when written can turn wrong once a change binds what it stood in for. `grade_prep.py` lists the callers of each TypeScript, JavaScript, or Python function the branch modified. A changed type, option, or constant gets no list. |
| L5. State that outlives its reason | For everything written and never deleted (cache entries, listeners, pending rows, leases, timers, temp files): which line removes it? |
| L6. Contract drift | The behaviour moved. Did the docs, types, tests, error messages, tool descriptions, and registries that describe it move too? |
| L7. Check then act | When does a guard's state change, relative to the work it guards? An `await` or a second read between the check and the write lets every caller in that window through. `check_then_act.py` lists candidate windows in TypeScript, JavaScript, and Python for the grader to clear or prove. |
| L8. Failure direction | For every new fallback, default, and failure path: which way does it fail, and why is that the cheap direction? |
| L9. Correctness | For each changed line, what input, state, timing, or platform makes it wrong? Run the nearest input on each side of every check the diff adds or changes, test what a check names against what it tests, and run an unknown key through a validator and the writer behind it. `near_miss.py` runs each regex, `startswith`, and marker test the change adds against near misses of a string it accepts, and lists the other files that read the same parse anchor. |
| L10. Removed behavior | For each deleted or replaced line, what invariant did it enforce, and where does the new code re-establish it? A file moved out of a path-scoped rule, or a check moved to a tool whose matcher sees less, counts too. |
| L11. Cleanup | Reuse, simplification, efficiency, and altitude, each with the helper to call or the cheaper alternative and the concrete cost. Always a P3; never moves the score. |
| L14. Old state meets new code | What did earlier versions write that the new code will read? A changed reader must still read it, and a new kind of record must refuse the old values its rules exclude. When the branch touches a reader of a format the repository declares under `formats`, `history_replay.py` runs recorded instances through the base and head readers, and old values through each new kind of record. |
| L15. Promised coverage | Which inputs that the change says it covers does no line handle? List what its docstring, issue, and PR body name, trace each to the line that reads it, and run the repository's own instances through the head. |
| L16. Ambient assumptions | What does the change assume about the world outside the process: a tool's exit codes, the clock and timezone, the locale, the filesystem, the other sessions on the machine? `ambient.py` lists every process call the change adds with what the call site does with its exit code and what the registry says the command's codes mean, and, when the repository declares an `envSweep`, runs the tests the change touches under a shifted clock, locale, umask, and filesystem. |

The grader makes the call on every lens. The scripts behind L4, L7, L9, L14, and L16 hand it a starting list, and no script output clears a lens on its own. `proof_dir.py` gives every grader a clone of the graded commit to prove findings in, whatever its lenses.

The full definitions, with an example each, are in [the skill's `lenses.md`](skills/pr-grade/lenses.md#3-the-fourteen-lenses).

## Set up a repository

Every step is optional. With no setup, a change is graded read-first, and `/pr-grade` works as it is.

**Enforce the grade.** Copy [`templates/pr-grade-check.yml`](skills/pr-grade/templates/pr-grade-check.yml) to `.github/workflows/pr-grade.yml` and make its check required. It fetches the checker from a pinned pr-grade ref, so a PR cannot edit the check that judges it.

The other steps are for the lens grade, and most of what they set waits until `.claude/pr-grade.json` on the base branch sets `"readFirst": false`. Under a read-first grade, `silent` still decides which later commits make the grade stale, `silentCommand` still runs, and the lens file's headings still name the ids in the block:

1. **Classify your code.** Copy [`templates/pr-grade.json`](skills/pr-grade/templates/pr-grade.json) to `.claude/pr-grade.json` and set its `readFirst` to `false`. Under `silent`, list paths where a defect would pass every test. Under `ordinary`, list code a test would catch a defect in. Code that neither list names grades as silent.
2. **Restate the lenses.** Copy [`templates/pr-grade-lenses.md`](skills/pr-grade/templates/pr-grade-lenses.md) to `.claude/pr-grade-lenses.md` and rewrite each lens for your code: its real bounded resources, the callers people forget, how a finding is proven, and the fan-out groups. Where it differs from the skill, it wins. A lens heading you add becomes one the check requires, and a lens without a heading is neither graded nor required. The ids are forgesmith-os's, so a lens file copied before 0.16.0 numbers L9 differently: add headings for L9 to L11 and L14 to L16 as this release defines them, or keep your numbers and set `oldStateLens` and `ambientLens` to the ids your file uses. A config that pinned `oldStateLens: L9` from an earlier template drops the pin when it takes the new headings.
3. **Declare your formats**, if the code reads records an earlier version wrote: ledgers, structured PR bodies, JSONL logs, config files. See [Declaring a format](#declaring-a-format). This is what gives L14 a replay to work from. Declare an `envSweep` the same way, so L16 runs the tests a change touches under a shifted clock, locale, umask, and filesystem: see [Declaring an env sweep](#declaring-an-env-sweep).

This repository grades itself: see [`.claude/pr-grade.json`](.claude/pr-grade.json) and [`.github/workflows/pr-grade.yml`](.github/workflows/pr-grade.yml).

## Configuration

Every key in `.claude/pr-grade.json` is optional. A key you set replaces its default list whole, which is why the template repeats the defaults. Path patterns are globs: one with a `/` matches the whole path and its `*` crosses directories, and one without matches the file name.

| Key | Default | What it does |
|---|---|---|
| `lenses` | `.claude/pr-grade-lenses.md` | Where the repository's lens file lives. |
| `fanOutAbove` | `4` | Code files above this count raise the mode. |
| `silent` | CI workflows, hooks, Claude settings, migrations, and the two pr-grade files | Paths where a defect would pass every test. |
| `silentCommand` | none | A command that prints more silent paths, one per line, for a repository that already keeps that list. |
| `ordinary` | empty | Code a test would catch a defect in. `silent` wins over it. |
| `tests` | common test paths | Files that never count toward size and are never unclassified. |
| `notCode` | docs, Markdown, lockfiles, `LICENSE` | Files that never count toward size, and whose hits are dropped from the caller list, since prose that uses a function's name is not a caller. A script listed here loses its callers; list it under `countAsCode` instead. |
| `countAsCode` | empty | Paths that count toward size even under `tests` or `notCode`, such as a data file in `docs/` that the code reads. |
| `checkThenAct` | built-in name lists | Overrides for the L7 scanner: `writes`, `secondReads`, `transactions`, `locks`, `ignore`. |
| `formats` | empty | Records the code reads, for the L14 replay. |
| `nearMissLens` | `L9` | The lens whose grader gets `near_miss.py`'s near-miss table and second-reader list. |
| `oldStateLens` | `L14` | The lens whose grader gets the replay's output, for a lens file that numbers its lenses differently. |
| `exitCodes` | empty | Commands to add to the registry L16's scan reads, command to a note on its exit codes. |
| `envSweep` | none | The command that runs the test files a change touches, for the L16 env sweep. See [Declaring an env sweep](#declaring-an-env-sweep). |
| `ambientLens` | `L16` | The lens whose grader gets `ambient.py`'s output. |
| `promptFiles` | `true` | The prep writes each grader's prompt to `prompt.md` under its proof root and prints one line naming it. `false` prints the blocks for the coordinator to paste, as 0.17 did. |
| `sliceLenses` | `true` | Each prompt file also carries the skill's and the lens file's text for the grader's lenses, and every other piece of both, so the grader reads neither file. `false` leaves the lens text out, and the grader reads both itself. Off whenever `promptFiles` is. |
| `scanAbove` | `150` | A first read runs on round 1 of a `subagent` or `fan-out` grade of more than this many changed lines: the additions plus the deletions in the graders' diff, lock files and `--exclude-path` prefixes left out, a binary file counting none, and a rename counting its edits, or the whole file when one side of it is left out. `0` scans every such grade and `false` none. Off whenever `promptFiles` is. |
| `scanProofCopy` | `true` | The first read gets a proof copy of the head, with the links a grader's copy gets, and may run a test, a script or an interpreter there. `false` makes no copy, and it reads with git alone, as in 0.19.0. In the repository it runs nothing but git either way. |
| `readFirst` | `true` | Grades read-first: one reader reports every bug, one agent ranks them, and a P1 or P2 blocks. Nothing is proven, no lens is applied, the repository's own included, and the block writes each lens id as `(off)`. `false` grades with the lenses, and `check` then refuses a read-first block. It reads the base branch's config. See [the read-first grade](skills/pr-grade/read-first.md). |
| `proofDir` | `node_modules`, `.venv` | Installed dependencies to link into each proof clone, each with the files that pin it and the command that installs it. |
| `requireGrade.branches` | every branch | A regex; the check only requires a grade on matching branches. |

### How the mode is picked

| | `fanOutAbove` code files or fewer | more |
|---|---|---|
| no silent or unclassified file | in-thread | one subagent |
| a silent or unclassified file | one subagent | fan-out |

Uncommitted and untracked work counts. Both sides of a rename count, so a rename can raise the mode but never lower it. Fan-out groups come from the lens file, or default to correctness (L9, L10, L4, L11, L15), timing (L1, L2, L7, L16), and lifetime and contract (L3, L5, L6, L8, L14).

### Declaring a format

A format tells `history_replay.py` how to find records that earlier versions wrote and how to run your reader over them. When a branch changes one of a format's `readers`, the script makes two runs:

- **Replay.** The base and head readers each read every recorded instance. Any instance one accepts and the other refuses is listed.
- **Transplant.** Each new kind of record the branch adds is placed in a recorded instance, and every value recorded under the old kinds is run through it. A value the new kind accepts but its rules say it must refuse is a finding.

```json
"formats": [{
  "name": "review ledger",
  "readers": ["scripts/ledger.py"],
  "check": ["python3", "{tree}/scripts/ledger.py", "--validate", "{instances}"],
  "instances": [{"lines": "data/reviews/*.jsonl"}, {"prBodies": 200}],
  "records": "\"pass\": \"(?P<kind>[a-z-]+)\"",
  "values": "\"disposition\": \"(?P<value>[a-z-]+)\""
}]
```

| Key | Meaning |
|---|---|
| `readers` | Globs over the paths whose change triggers the runs. |
| `check` | The command that runs a reader. `{tree}` is the checkout whose reader runs, and `{instances}` is a JSON file holding a list of instance texts. It prints a JSON list with one list of problems per instance, empty when the reader accepts it. |
| `instances` | Where records live: `{"files": glob}`, `{"lines": glob}` (each non-empty line), or `{"prBodies": N}` (the last N merged PR bodies, through `gh`). |
| `records`, `values` | Optional regexes. `records` has a `kind` group naming a record's kind, and `values` has a `value` group for a field under it. The transplant runs only when both are set. |
| `tree` | Paths the base reader needs from the base commit. Defaults to each reader's directory. |

A repository that declares no format pays nothing. A failing source or command prints a note and never stops a grade. The full contract is in the docstring of [`history_replay.py`](skills/pr-grade/scripts/history_replay.py).

### Declaring an env sweep

An env sweep tells `ambient.py` how to run the tests a branch adds or modifies. When a branch touches a test file (one the `tests` globs match), the script runs the command in a proof copy of its own, once unperturbed and once per perturbation, and reports a pass or fail per run:

- `TZ=Pacific/Kiritimati`, then `TZ=Pacific/Pago_Pago`: fourteen hours east and eleven west of UTC;
- `LANG` and `LC_ALL` set to `tr_TR.UTF-8`, a locale whose case folding differs;
- `umask 077`;
- a `.DS_Store`, then a file holding a NUL byte, in each directory the change touches;
- CRLF line endings in each data file the change touches, a changed file that is neither code nor a test.

```json
"envSweep": {"command": ["python3", "-m", "unittest", "{tests}"], "timeout": 300}
```

`{tests}` stands for the changed test files, one argument each. The command runs from the copy's root with `timeout` seconds per run (default 300). A baseline run comes first, and when it fails nothing else runs. A repository that declares no `envSweep` pays nothing, and a change that touches no test is not swept. `exitCodes`, a map of command to note, extends the registry of commands whose exit codes surprise people; the `REGISTRY` table at the top of [`ambient.py`](skills/pr-grade/scripts/ambient.py) holds the built-in entries. The eight runs are serial, so a prep with a sweep can take up to eight times `timeout`; size `timeout` to the test files a change usually touches, and run the prep in the background when they take more than a minute.

## The grade block

```
## Grade

Mode: subagent
Graded: <full SHA of the last commit graded>
Score: 5/5
Blocking: nothing
Verified and clear: L1, L2, L3, L4, L5, L6, L7, L8, L9, L10, L11, L14, L15, L16
Could not verify: none

P3 src/cache.ts:78 in Cache.evict - eviction log omits the key
<what breaks, with the inputs and the resulting state>
<the command that showed it, and its output>
```

| Score | Meaning |
|---|---|
| 5 | No P1 or P2 survives. Merge. |
| 4 | One issue that must be fixed first. |
| 3 | Several issues, or one whose repair is a design decision. |
| 2 | A lens could not be applied, so the change is not assessed. |
| 1 | A finding contradicts the change's stated purpose. |

P1 means fix before merge, P2 fix or justify, and P3 is a note that leaves the score at 5. A lens skipped by a rule the repository keeps (`grade_prep.py --skip L2`) is written `L2 (not applicable)`.

On a re-grade, `Graded` moves to the last fix commit and `Mode` keeps the whole branch's mode. For a lens grade, the check compares `Mode` with every file the PR touches, so a block naming a fix round's lighter mode is refused.

## Enforcing it in CI

The workflow template runs `grade_block.py check` on `opened`, `edited`, `synchronize`, `reopened`, and `ready_for_review`. The job runs on a draft too, and the checker passes it without a grade.

- It counts only the PR's own files, so merging the base branch into the PR does not trip it.
- It fails closed when GitHub's lists are cut off (3000 PR files, 300 compared files) or when the PR moves during the check.
- The config and lens file are silent files by default, so a PR that changes them needs a heavier lens grade. A read-first grade has one mode.

## Skill files

`SKILL.md` is the core: where a grade starts, and what a lens grade needs before its graders report. The coordinator reads each file beside it at the step the core names, and a section keeps its number in whichever file holds it.

| File | Sections | Read |
|---|---|---|
| `SKILL.md` | 1 the diff, 2 mode and prep, 4 what a finding carries, 6 the report | On every invocation. Its first lines send a change to `read-first.md` |
| `read-first.md` | 10 the read-first grade | To grade a change, unless the repository sets `readFirst` to `false` |
| `lenses.md` | 3 the fourteen lenses | In-thread only. A grader gets its lenses in its prompt file |
| `scoring.md` | 5 scoring and settling | Once the graders report, or in-thread before grading |
| `fix-and-regrade.md` | 7 fix, then re-grade | When a grade holds something to fix |
| `setup-and-enforcement.md` | 0 repository setup, 8 enforcement | When setting a repository up, in-thread, or before marking a PR ready |
| `surface-grades.md` | 9 grading a surface | When grading code no branch is changing |

## Scripts

All live in `skills/pr-grade/scripts/`. The skill calls them; you rarely run one by hand.

| Script | What it does |
|---|---|
| `grade_prep.py` | Prepares a grade in one call: mode, lens groups (minus any `--skip`), callers, the L7 scan, the L9 near misses, the L14 replay, the L16 exit codes and env sweep, proof clones, and every grader's prompt. `--surface <path ...>` grades the code under paths with no diff (section 9, in `surface-grades.md`). With `--suspects <dir>` it holds back the line of the grader holding L9 and prints an `attach:` line, `--attach <proof root>`, which numbers the scan's report into that grader's prompt file and prints its line. |
| `grade_mode.py` | Picks the mode alone and prints the files that decided it. `--scan` also says whether a first read runs, and on a yes makes the scan's proof copy and prints the scan's prompt, naming the copy, and the prep's `--suspects` option. |
| `proof_dir.py` | Makes and removes the proof clones outside the repository, with dependencies linked in, and a `proofs` directory per grader for the tests that proved its findings. `remove` refuses while a kept test is still there. Nothing is registered in the repository. |
| `check_then_act.py` | Lists check-then-act windows (L7) in the functions a branch changed: a check, then an `await`, transaction boundary, or external call, then the write the check guards. A grader clears each one or proves the race. It never gates anything, and an empty list clears nothing. |
| `near_miss.py` | Runs every predicate a change adds or modifies, in Python, JavaScript, or TypeScript, against near misses of a string it accepts, and lists every other file that holds a parse anchor the change touches (L9). `near_misses()` is the generator, importable alone. |
| `history_replay.py` | Runs the replay and transplant for each declared format whose reader changed (L14). |
| `ambient.py` | Lists every process call a change adds or modifies with how its exit code is handled and the registry's note on the command, and runs the changed tests under each perturbation of a declared `envSweep` (L16). |
| `read_first.py read`, `rank`, `block` | The steps of a read-first grade: prints the reader's dispatch, hands what it reports to a ranker, and prints the grade its ranks make. |
| `grade_block.py merge <root>` | Merges the graders' reports, flags two findings at one line and any finding on a line the diff did not change, prints the move command for each proof test a grader kept, lists what it leaves to the coordinator's judgment, and prints the whole block with every finding, its `Score` marked a floor while anything on that list is open. |
| `grade_block.py check <pr>` | The enforcement check. |

`check_then_act.py --whole` scans every function in the changed files, and `--json` prints the list as data. `PR_GRADE_TYPESCRIPT` points the scanner at a `typescript` package when the repository has none.

The `pr-grade:grade` agent runs on Sonnet at `high` effort with 50 turns, and is read-only on the repository: it proves findings in its own clone. The `pr-grade:scan` agent, the first read, runs on Opus at `high` with 50 turns and no `CLAUDE.md`, reads no lens and no skill text, and writes one file, its report. In the repository it runs nothing but git. In the proof copy its prompt names it may run a test, a script or an interpreter, and with no copy named it runs nothing but git anywhere. The `pr-grade:rank` agent, which a read-first grade dispatches, runs on Sonnet at `high` with 50 turns: it ranks what the reader reported, and runs nothing but git.

### Embedding the checks

A repository that vendors the scripts and has selection rules the config cannot express can pass them in:

- `grade_mode.assess(changed, root, config, named={path: reason})` treats each exact path in `named` as a silent file with that reason.
- `grade_block.problems(..., assess=your_assess)` uses your selector in place of `grade_mode.assess`.

`grade_block.py` loads its own `grade_mode.py` by path under a private name, so a `grade_mode` module of yours is neither picked up nor replaced.

`lens_slices.py` cuts a lens file at its `### L<n>.` headings with `headings`, `lens_pieces` and `every_lens_found`. It imports nothing from the plugin, so your script can import it directly. `grade_block.py` loads it too, so a vendored copy of the scripts needs it beside `grade_block.py`.

## Update history

[`CHANGELOG.md`](CHANGELOG.md) records every release since 0.1.0, newest first. Each entry says what changed and why, and many name the grade that exposed the problem. EngOS PR #825 is one: three grades missed a new record type that accepted values it should refuse, which led to the transplant check in 0.12.0, now under L14.

## Tests

```
PR_GRADE_TYPESCRIPT=<path>/node_modules/typescript python3 -m unittest discover -s tests -v
```

Without `PR_GRADE_TYPESCRIPT` the TypeScript tests are skipped. CI installs TypeScript and sets `PR_GRADE_REQUIRE_TS=1`, so a missing compiler fails the run.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) lists what a pull request carries: a branch cut from fresh `origin/main`, the unit suite green on Python 3.9, 3.12 and 3.14, a version bump and changelog entry for anything that ships, and a `## Grade` block at 5/5 from `/pr-grade`.
