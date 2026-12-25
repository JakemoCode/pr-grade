# CLAUDE.md

pr-grade: a Claude Code plugin that grades a change through fourteen lenses before it is pushed. Install name `pr-grade@jakemocode`.

## Grader agent

- Keep `agents/grade.md` at `effort: high`. Revisit `xhigh` only if one of these shows up:
  - `Could not verify` items pile up.
  - Proofs regularly use all three runs.
  - A reviewer finds a P1 or P2 in code a grader marked clear.
- Name grader output files `grade.md`. Claude Code refuses a subagent's Write to any basename that starts with report, summary, findings, or analysis and ends in `.md`.
- Have subagents write file text with Write, not a Bash heredoc.

## The clone stays on main, untouched

`~/Workspace/pr-grade` is a shared checkout. More than one session reads it, and the plugin loader's own copy under `~/.claude/plugins/marketplaces/jakemocode` tracks the same `main`. So:

- Never edit a file, switch branches, or commit in `~/Workspace/pr-grade`. Not a one-line fix, not a review's `--fix`, not a subagent.
- Every change starts with a worktree cut from fresh `origin/main`, then works only in that worktree. Fetch first, because `origin/main` is only as current as the last fetch and the clone's own `main` falls behind whenever another session merges:
  `git -C ~/Workspace/pr-grade fetch origin main && git -C ~/Workspace/pr-grade worktree add .claude/worktrees/<branch> -b <branch> origin/main`
  Never start work from the clone's `main` or from an `origin/main` you did not just fetch. `.claude/worktrees/` is gitignored.
- A review or grade runs against the worktree, never the clone. A `--fix` pass pointed at the clone edits `main`.
- When `git status` in the clone shows a modified file you did not expect, stop and ask whose it is before touching it. On 2026-11-05 a session branched inside the clone while another session's README edit sat there uncommitted, and a review's `--fix` then landed a second stray edit on `main`.
- When Jake says a PR merged, run these in order without asking: exit the worktree back to the clone, run `git pull --ff-only` in the clone (the only change to its files allowed there), remove the merged worktree and its branch, then cut a new worktree from the fresh `main`. Remove only worktrees this session created. Name another session's worktree under `.claude/worktrees/` and leave it.

## Lens ids

- L1 to L11 and L14 to L16 are in use. L12 and L13 are unassigned. L17 was the read-first grade's outside-input lens from 0.22.0 to 0.22.2, so do not reuse it.
- A new lens takes L18 or later. Check the ids in `skills/pr-grade/lenses.md` first, and never renumber one in use.
- Keep the `oldStateLens` default at L14 and the `ambientLens` default at L16.

## Public repo

pr-grade is public.

- Reuse code, text and process from Jake's own repositories wherever it improves pr-grade. Never say where it came from.
- Commit no review report, grader report, transcript or run record from a private repository here. That covers commits, PR bodies and issues.
- Make every fixture synthetic: same shape, invented content. A brief for a pr-grade session says so.
- Name private records only as things to read, and state in the brief's Limits that nothing from them is copied into the repository, a PR body or an issue.
- Before merging a PR, list its added files and read each fixture. A local, uncommitted check against private records is fine.

## Releases

- After a release, give Jake the shell form of the update, then `/reload-plugins` in the session:
  `! claude plugin marketplace update jakemocode && claude plugin update pr-grade@jakemocode`
- Use this form in PR bodies, issue bodies, and chat. `/plugin update` opens the generic menu instead of updating.
- Write each `CHANGELOG.md` bullet as "`file`: <added/fixed/changed/removed> X with Y to <outcome>". Put the old behavior in a **Before** sub-bullet and the grade that exposed it in a **Seen on** sub-bullet. Name the file the release's commit touched: grader behavior is `agents/grade.md`, coordinator rules are `SKILL.md` or the file beside it that holds the section, such as `skills/pr-grade/scoring.md`.
- Keep the `## X.Y.Z` headings. `.github/scripts/check_release.py` requires the version alone on its heading line (`^## <version>[ \t]*$`), so a date or note after it fails the release check.
- Grade a docs-only PR like any other. `.claude/pr-grade.json` `requireGrade` exempts only `dependabot/` branches, and `grade_block.py check` has no docs-only exemption, so a PR with no `## Grade` block fails the `grade` check. Run `/pr-grade` in the mode its prep prints and paste the block into the PR body. A `README.md` or `CLAUDE.md` diff grades in-thread, but `.claude/pr-grade.json` lists the skill's Markdown files under `skills/pr-grade/` and `agents/grade.md` as silent-failure files, so a diff to any of them needs at least a subagent.
