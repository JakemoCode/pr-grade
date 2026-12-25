# Changelog

- Claude Code uses `version` in `.claude-plugin/plugin.json` to decide if an update exists, so each release increases it.
- After you update, run `/reload-plugins`.
- CI refuses a pull request that changes `skills/`, `agents/`, or `plugin.json` if it does not increase the version and add its heading here.
- When a change lands over several pull requests, label each but the last `hold-release` to merge it without a release.

Each entry says what changed, where, and why. Under it, **Before** is the old behavior and **Seen on** is the grade that exposed it.

## 0.24.0

A change is graded read-first unless the repository says otherwise.

- `skills/pr-grade/scripts/grade_mode.py`: changed the default of `readFirst` to true.
  - **Before:** `/pr-grade` walked the fourteen lenses unless a repository set `"readFirst": true`.
  - **To keep the lenses:** set `"readFirst": false` in `.claude/pr-grade.json` on the base branch. Do this in a repository with its own `.claude/pr-grade-lenses.md`, whose lenses a read-first grade does not apply.
  - **With the CI check:** a workflow whose `PR_GRADE_REF` pins a release before this one refuses a read-first block. Move the pin, or set `readFirst` to false. Setting it to true is enough for a pin at 0.23.0.
  - **With a copied template:** the templates of 0.22.0 to 0.23.0 set `"readFirst": false`, so a config copied from one keeps the lenses. Delete the key to take the new default.
- `skills/pr-grade/scripts/read_first.py` and `grade_block.py`: changed the warning and the refusal to say that the base branch sets `readFirst` to false.
- `skills/pr-grade/scripts/grade_block.py`: fixed `check` to encode the base branch's name when it reads that branch's config.
  - **Before:** a base branch named with `#` or `+` read as one with no config, so its `"readFirst": false` was lost.
  - **Seen on:** this release's own grade.
- `skills/pr-grade/SKILL.md`: changed the opening to send a change to `read-first.md`, and to keep the rest of the file for the lens grade and for a surface.

## 0.23.0

A read-first grade, still off by default, now reads, ranks, and blocks. It proves nothing.

- `skills/pr-grade/scripts/read_first.py`: changed `rank` to hand every suspect to one ranker, and added `block`, which prints the grade its ranks make, with the reader's own words under the first P1 or P2 they gave.
  - **Before:** up to four agents tried to prove each P1 and P2 before it blocked.
  - **Seen on:** a benchmark of 0.22.2 on 25 public pull requests. The proofs threw out 1 of 126 serious claims, and one they passed was false. Without them, on the 15 of those with known bugs, the grade lists as many of them, 38 of 53, for $1.17 a review in place of $2.24, and blocks on 26 in place of 31.
- `skills/pr-grade/scripts/read_first.py`: removed `split`, the hand-out to provers, and the outside-input grader.
- `skills/pr-grade/outside-input.md`: removed the outside-input lens, L17. 11 of its 15 blocking findings on that benchmark repeated the reader's.
- `agents/rank.md`: added the agent that ranks, with the ranking rules of `agents/prove.md`, which is removed.
- `skills/pr-grade/scripts/grade_block.py`: removed the `noted` and `predates` verdicts, and the rest of what only a prover's or the outside-input grader's report used.
- `skills/pr-grade/scripts/proof_dir.py`: removed the option to add copies to a root an earlier call made.
- `skills/pr-grade/read-first.md`: changed how a finding is fixed. The fixer writes the test that shows it, and a finding no test can show goes to the user, since nothing in the grade can overrule it.

## 0.22.2

A repository may hold a file that is not UTF-8, and a change may touch one.

- `skills/pr-grade/scripts/grade_prep.py` and `grade_mode.py`: changed the calls that search or diff the contents of files through git, to keep going past a byte that does not decode. A changed file whose name does not decode still stops the run.
  - **Before:** `grade_prep.py` ended in a `UnicodeDecodeError` when such a file named a function the change modified. When the change touched such a file, so did `check_then_act.py`, `near_miss.py`, `ambient.py`, and `grade_block.py merge`, which lost the block of a finished grade.
  - **Seen on:** the re-grades of 0.22.0 and 0.22.1, whose searches reached a test fixture in this repository.
- `skills/pr-grade/scripts/grade_prep.py`: changed the callers list to drop a piece of a matched line that names no location.
  - **Before:** a match in a binary file could list blank callers, ahead of the real ones and counted against the 30 shown.
- `skills/pr-grade/scripts/grade_mode.py`: changed a `silentCommand` that prints a path that does not decode to stop with a message that names it, in place of a traceback.
- `skills/pr-grade/scripts/near_miss.py`: changed the near-miss table to escape a lone surrogate in a pattern, such as half of an emoji's range.
  - **Before:** a Python change that added such a pattern stopped `near_miss.py` and `grade_prep.py` with a `UnicodeEncodeError`.
  - **Seen on:** this release's own re-grade.

## 0.22.1

A read-first grade ranks and proves what its outside-input grader sees outside its lens, instead of blocking on it unproven.

- `skills/pr-grade/scripts/read_first.py`: changed `read` to dispatch the outside-input grader beside the reader, and `rank` to hand each defect it lists under `Outside my lenses` to the ranker with the reader's bugs, so a repeat is folded and a P1 or P2 gets its proof.
  - **Before:** the grader ran beside the provers, and each P1, P2, or unranked note it wrote blocked as a claim nobody had tried to prove.
  - **Seen on:** a benchmark of 0.22.0 on 15 public pull requests. 26 of its 30 unproven blocking claims were such notes. At least 12 repeated a proven finding, one had been refuted by a test in the same grade, and one was an opening sentence.
- `skills/pr-grade/scripts/grade_block.py`: changed the merge to read the outside-input report as `rank` read it, and to hold the score when the file has changed since.
- `skills/pr-grade/scripts/read_first.py`: changed `rank` to refuse an outside-input report that leaves its lens unaccounted, or holds a line the merge would read as no finding or no note, and to print what to ask its grader for.
- `skills/pr-grade/scripts/proof_dir.py`: added `into` to `make`, which adds copies to a root an earlier call made, so the provers join the outside-input grader in one root and `remove` keeps or drops a whole grade. A `rank` or `split` that was killed can be run again.

## 0.22.0

A read-first grade, off by default: one reader reports every bug, one agent ranks them, and only a P1 or P2 is proven.

- `skills/pr-grade/scripts/read_first.py`: added `read`, `rank` and `split`, which print the reader's dispatch, hand its report to a ranker, and hand the P1s and P2s to provers, six at most to each, to grade a change with the lenses off. A suspect with no rank stops the split, and a missing report stops the grade. What the reader writes outside its numbered items is one more suspect. `read` warns when the base branch does not set `readFirst`, since `check` would refuse the block.
- `agents/prove.md`: added the agent that ranks the reader's suspects and proves the ones that would block.
- `skills/pr-grade/read-first.md`: added section 10, the steps a coordinator follows. `SKILL.md` sends a repository whose config sets `readFirst` there.
- `skills/pr-grade/scripts/grade_block.py`: changed `check` to take a `read-first` block only when the base branch sets `readFirst` to true, and to refuse a lens written `(off)` in any other mode.
- `skills/pr-grade/outside-input.md`: added the outside-input lens, L17, which walks each value from outside to every place it lands. `read_first.py` gives it a grader of its own on every change that touches code. A lens grade does not hold it.
- `agents/prove.md`: added two rules to a read-first rank. A bug the base has too is a P3, unless the change worsens it or claims to fix it, and so is one in code that can never run. A bug in code that is only not switched on yet keeps its rank, as a gap in a check does.
- `skills/pr-grade/scripts/grade_block.py`: added the `predates` verdict to `Suspects:`, which closes a suspect as a P3 when its line names a kept test that fails at the base too.
- `skills/pr-grade/scripts/grade_block.py`: added the `noted` verdict to `Suspects:`, for a P3 listed with no proof. It must name a P3 finding. Both count only in a read-first grade.
- `skills/pr-grade/scripts/grade_block.py`: changed a finding's path to allow a space when a lens id comes before it, in every mode.
  - **Before:** the merge read `P2 L9 my file.py:3 - ...` as prose, so the finding was left out of the block.
  - **Seen on:** this release's own grade.
- `skills/pr-grade/scripts/grade_block.py`: changed the merge, in every mode, to hold the score while a report has a line that opens with a P1 or P2 and reads as neither a finding nor a claim, and to print the line.
  - **Before:** `P2 L9: a.py:3 - ...` read as prose, and the change could score 5/5 with the finding in no list.
  - **Seen on:** this release's own grade.

## 0.21.8

The CI template runs the checker on every event, so a ready pull request can no longer pass the required check by having its job skipped.

- `skills/pr-grade/templates/pr-grade-check.yml`: removed the job's `if: ${{ !github.event.pull_request.draft }}`. The checker reads the pull request live and exits 0 for a draft, so a draft still passes, now by one short job. A repository that copied the template removes the same line from its copy.
  - **Before:** the job skipped when the event's payload said draft. An agent that pastes the grade block and marks the pull request ready back to back fires an `edited` and a `ready_for_review` run together; the concurrency group cancels one, and when the survivor is the `edited` run its payload still says draft, so the job skips. GitHub reads a skipped required check as passed, so a ready pull request showed as mergeable with its grade never checked.
  - **Seen on:** JakemoCode/code-health pull request #3, runs 49398186006 (cancelled) and 49398187060 (skipped), the first use of the template there.
- `skills/pr-grade/scripts/grade_block.py`: changed `check` to test the draft flag before it reads the base branch's config.
  - **Before:** a draft reached the config read first, so with the job now running on drafts, a malformed `.claude/pr-grade.json` on the base branch, or an API error reading it, failed the check on a draft.
  - **Seen on:** this release's own grade.

## 0.21.7

A stat the system refuses now keeps what it guards on every Python version: `make`'s sweep leaves the root, `remove` refuses with nothing removed, and the ambient sweep writes no stray there. Each probe whose False answer led to a deletion reads through one helper that raises on a refusal.

- `skills/pr-grade/scripts/grade_mode.py`: added `stat_or_none`, which returns None only for a missing path or a name no file can have, and raises on any other refusal, for `proof_dir.py` and `ambient.py` to probe through before a delete.
  - **Before:** each script probed with `Path.exists`, `is_file`, `is_dir`, `is_symlink` or `glob`, which from Python 3.14 answer False or yield nothing for a refused stat, and `glob` does so on every version for a directory it cannot list.
  - **Seen on:** the 0.21.6 re-grade, which named the sweep and `remove`.
- `skills/pr-grade/scripts/proof_dir.py`: changed `sweep` to read a root, its marker, the marker's repository and each grader's `grade.md` through `stat_or_none`, and to list each root with `os.scandir`, so a refusal at any of them leaves the root.
  - **Before:** on 3.14, an idle root of another repository that still exists was deleted when its marker refused a stat, since it read as markerless, or when that repository's directory refused one, since it read as gone. On every version, a report in a grader directory the sweep could not list did not count as activity.
  - **Seen on:** the 0.21.6 re-grade; reproduced with a macOS ACL that denies `readattr` on the marker, under 3.14.
- `skills/pr-grade/scripts/proof_dir.py`: added `kept_proofs`, which `remove` now calls inside its read of the root, to walk each `<name>/proofs/` with `os.scandir` and `stat_or_none`, raising when a directory cannot be listed or an entry's stat is refused, so `remove` refuses with `cannot be read, so nothing was removed`. `remove` lists every root it removes, and walks the proofs only when a kept one would hold the root, so `--drop-proofs` and a scratch root still go when a proof refuses a stat.
  - **Before:** `remove` found kept proofs with `glob` and `is_file`, so on 3.14 a kept proof that refused a stat was not counted and `rmtree` deleted it, and on 3.9 and 3.12 the same proof stopped the remove with `not fully removed` though nothing was removed. A root of mode 0300, which can be entered but not listed, got `not fully removed` on every version, though `rmtree` had removed nothing.
  - **Seen on:** the 0.21.6 re-grade; the `--drop-proofs` case on this release's own grade, kept at `tests/test_remove_unneeded_walk.py`.
- `skills/pr-grade/scripts/ambient.py`: changed `_write_strays` to skip a path where `stat_or_none` finds anything, a link included, and to raise on a refused stat, which costs that row `could not run`.
  - **Before:** a file that refused a stat on 3.14, or a dangling link on any version, read as nothing there, so the row wrote the stray over it or through the link, and the cleanup deleted the file or the link from the proof copy.
  - **Seen on:** this release's audit of every probe that guards a delete.

## 0.21.6

`proof_dir.py remove` refuses a root whose stat or marker read is refused, says nothing under it was removed, and removes the rest, and the lens-file slicer is a module of its own that an outside script can import.

- `skills/pr-grade/scripts/proof_dir.py`: fixed `proof_roots` to leave out a root whose probe raises `OSError`, so that root's own `remove` refuses it and the others on the line are removed.
  - **Before:** since 0.20.1, on Python 3.9 and 3.12, a root under an unreadable parent, such as a mode 000 directory, raised a `PermissionError` traceback before the per-root loop, so `remove` deleted nothing, a valid root named after it included.
  - **Seen on:** reading `main`, which calls `proof_roots` outside the loop's `except OSError`.
- `skills/pr-grade/scripts/proof_dir.py`: changed `remove` and `proof_roots` to stat a root and its marker with `os.stat` and `os.lstat`, taking only a missing path as missing, so a root whose stat or marker read is refused gets `cannot be read, so nothing was removed` on every Python version.
  - **Before:** on 3.9 and 3.12 the refusal said `not fully removed` though nothing was touched. On 3.14, where `Path`'s probes answer False for a refused call, it said the root held no marker, and a root in the temp directory that a macOS ACL denied `readattr` printed `already removed`, exited 0 and stayed on disk.
  - **Seen on:** this release's own grade.
- `skills/pr-grade/scripts/proof_dir.py`: changed `remove` to read the marker's third line as bytes, and `sweep` to skip a root whose marker does not decode, so neither ends in a traceback.
  - **Before:** a marker that was not UTF-8 raised `UnicodeDecodeError`: `remove` left that root and every one after it, and `make`'s sweep stopped the make.
  - **Seen on:** this release's own grade for `remove`; the sweep reads the same marker.
- `skills/pr-grade/scripts/grade_block.py`: added a check for `lens_slices.py` before loading it, so a copy of the scripts without it exits with a message naming the file to copy.
  - **Before:** such a copy ended in a `FileNotFoundError` traceback.
  - **Seen on:** this release's own grade.
- `skills/pr-grade/scripts/grade_prep.py`: changed the cleanup after a failed prep to catch `SystemExit` from `proof_dir.remove`, so the fault or interrupt that stopped the prep is the one raised.
  - **Before:** since this release refuses an unreadable root with `SystemExit`, that refusal would have replaced the fault.
  - **Seen on:** this release's own re-grade.
- `skills/pr-grade/scripts/lens_slices.py`: added the module, holding `headings`, `lens_pieces`, `every_lens_found`, `fenced_lines` and `LENS_HEADING`, moved from `grade_prep.py` and `grade_block.py`. It imports nothing from the plugin. A repository that vendors the scripts needs this file beside `grade_block.py`.
  - **Before:** reaching the slicer meant loading `grade_prep.py`, which loads `check_then_act.py`, which imports `grade_mode` by bare name, so a caller that had already imported its own `grade_mode` got an ImportError.
  - **Seen on:** importing `grade_prep` from a script outside the plugin.
- `skills/pr-grade/scripts/grade_prep.py`, `skills/pr-grade/scripts/grade_block.py`: changed both to load the moved names from `lens_slices.py` by path. Slicing and the required lenses do not change.
  - **Before:** each file defined its part.
  - **Seen on:** the same import.

## 0.21.5

A grader's `Verified and clear` field now holds lens entries and nothing else. A line holding a sentence, a heading, a lens named any other way, or a stray paren outside one closing note makes the merge read every lens that grader holds as unaccounted, and its floor drops to 2/5.

- `skills/pr-grade/scripts/grade_block.py`: added `cleared_field(lines)`, which `merge` now calls, to read a report's `Verified and clear` lines as lens entries and return None when any item opens with no lens id or is one `cleared_notes` cannot read whole, so a remark voids the field instead of being skipped. A bare `none` still clears nothing, and a note with a stray paren still clears its lens when it is the one note that ends its line. A consumer that vendors this file, such as ForgeSmith-OS's `scripts/trim_report.py`, can call `cleared_field` in place of its own `clear_lines`, `clear_items` and `cleared_notes` loop to read the field the way the merge does.
  - **Before:** `nothing on this line; the lens notes follow.` on the field's line cleared nothing and was skipped, every lens line below it read as clear, and the merge printed a settled 5/5. `Correctness (walked every hunk).`, `not applicable:` above `L2`, `l1 (walked 6 callers)`, `Lens 1 (walked 6 callers)` and `L1 (everything above is a quick look( not verified` were each skipped the same way while the lines beside them cleared. A stray paren outside one closing note, the tail of a wrapped note included, left only its own line unaccounted; it now voids the field. When no finding holds that line's lens, the floor was already 2/5 and only the lenses the coordinator asks about widen. When a finding holds it, the floor drops from that finding's score to 2/5.
  - **Seen on:** ForgeSmith-OS PR #2671, graded with 0.21.4, reported in ForgeSmith-OS issue #2673. ForgeSmith-OS PR #2685 tried tolerating the sentence and was dropped after two grade rounds showed no syntax rule tells a remark from a verdict. This release's own grade proved the stray-paren remark, kept at `tests/test_remark_with_stray_paren.py`.
- `agents/grade.md`: changed the report shape to leave the `Verified and clear:` line empty, and said that every line of the field is a lens entry, `L<n>` with its note, or empty, with a lens judged not applicable written as a lens entry whose note says why, and that a stray paren outside a closing note reads as a remark.
  - **Before:** the template's `Verified and clear:` line held the placeholder `<nothing on this line; ...>`, which a grader copied as prose.
  - **Seen on:** ForgeSmith-OS PR #2671.
- `skills/pr-grade/scoring.md`: said a remark in a grader's `Verified and clear` leaves every lens that grader holds unaccounted, and that the coordinator asks for the field again rather than reading the remark.
  - **Before:** the coordinator's rule named only a lens the merge calls unaccounted.
  - **Seen on:** ForgeSmith-OS PR #2671.

## 0.21.4

A one-line `Verified and clear` value holding a stray paren now clears nothing from the item that holds it to the end of the line, and the merge's floor drops to 2/5. One lens per line, which graders now write, keeps a stray `(` to its own lens. A stray `)` reads as the tail of a wrapped note and leaves its line and every line above it unaccounted.

- `skills/pr-grade/scripts/grade_block.py`: changed `clear_items` to split only at commas outside parentheses, with no clamp and no cut after a `)`, so that no comma a stray paren could have moved is read as a boundary. A stray `(` runs its item to the end of the value, and a stray `)` runs the item holding the value's first `)` to the end. `cleared_notes` reads such an item only as lens ids before one note whose first `(` stays open until the `)` that ends the item, and otherwise clears nothing from it, so an item with a stray `)` never clears.
  - **Before:** 0.21.2 and 0.21.3 each guessed which paren was the stray one, and each guess cleared a lens named only inside a note. On 0.21.3, `L1 (it( calls f(), L2, and L3), L3, L4` cleared L2 and the merge printed 5/5, as did `L1 (it( head) L4, L3 (walked parse(), L2, L1 callers)` and `L1 (it( head)., L3 (walked parse(), L2, L1 callers), L4`. `L1 (see 1), L2, 2) also)` cleared L2 on every release. `L1 (it( head), L2 (the L1, L3 readers agree), L3` reads two ways, a stray `it(` or a missing `)`, and now clears nothing.
  - **Seen on:** a root-cause review of 0.21.3's cut rule, which reproduced the lines above.
- `skills/pr-grade/scripts/grade_block.py`: changed `merge` to read each `Verified and clear` line of a report on its own, without a leading list bullet, and take the union, instead of joining them with `, ` first, and to write the inner parens of each note that does not balance as brackets, so the block's one combined line balances and reads back the same lenses. Added `clear_lines(lines)`, which drops a line with a `)` that closes nothing on it, the tail of a note wrapped at one indent, and every line above it, since any of them may sit inside that note, so a wrapped note's middle line is never read as a clearance of its own. A stray `(` keeps to its own line.
  - **Before:** a stray paren on one line of a report ran on into the lines below it, the combined line copied the stray into the block, and a line written as `- L2` cleared nothing.
  - **Seen on:** the same review, and this release's own grade, which proved that a note wrapped over three lines at one indent cleared L1 from a middle line reading `L1`, and its review, which showed a wrap after `parse()` or a `1)` doing the same.
- `agents/grade.md`: changed the report shape to one cleared lens per line under `Verified and clear`, its id first and no bullet, so a stray paren in one note leaves only that lens unaccounted.
  - **Before:** the shape put every cleared lens on one line.
  - **Seen on:** the same review.
- `skills/pr-grade/SKILL.md`, `skills/pr-grade/scoring.md`: changed the block's `Verified and clear` template to write a paren inside a note as a bracket, and said the merge does the same for a note that does not balance, so an in-thread block reads the way a merged one does.
  - **Before:** the template showed notes with no rule about a paren inside one.
  - **Seen on:** the same review.

Known limit: two strays that cancel on one line still forge a boundary, as `L1 (see 1), L2, and it( later)` clears L2. 0.21.1 read it the same way. One lens per line avoids it. A note wrapped at one indent and never closed leaves no tail, so `L2 (walked parse()` then `L1` with no closing line clears L1, as a missing `)` would on one line.

## 0.21.3

- `skills/pr-grade/scripts/grade_block.py`: fixed `cleared_notes` to cut an item that holds a stray `(` only after the first `)` that a comma and a lens id follow, and to split the rest the same way again, so a lens named after a comma inside a later note is no longer cleared and a later note is no longer cut short. An item with no such `)` stays whole. Added `clear_items(value)`, the item splitter `cleared_notes` now calls, so a consumer that vendors this file can call it instead of keeping a copy.
  - **Before:** 0.21.2 split that item at every `, L<n>`, so `L1 (a marker above a single-line it( head), L3 (walked parse(), L2, L1 callers)` cleared L2, which appears only inside L3's note, and the merge printed 5/5 with L3's note cut. `L1 (it( head), L2 (the L1, L3 readers agree), L3` lost L2 and its note, and `L1 (calls f( once, L5, L6)` cleared L5.
  - **Seen on:** a review of 0.21.2's split rule, which reproduced both lines above.

## 0.21.2

- `skills/pr-grade/scripts/grade_block.py`: fixed `cleared_notes` to split a `Verified and clear` item again at each comma before a lens id when that item's own `(` and `)` do not match, and to read a note that opens with `(` and ends the item with `)` as one note, so a lens note holding an unbalanced `(` clears its own lens and the lenses after it. A balanced item is never re-split, and a line that cannot be read still clears nothing.
  - **Before:** the depth count never came back down after an unbalanced `(`, so every `, L<n>` after it joined the same item, the item failed to parse, and `merge` reported those lenses as unaccounted.
  - **Seen on:** a grade whose note read `L9 (marker sits above a single-line it( head), L10, L11`.

## 0.21.1

- `skills/pr-grade/scripts/proof_dir.py`: fixed `make` with a `--no-local` clone, which reads objects through `git upload-pack` and writes each copy a pack of its own, followed by a fetch of the graded commit and the `--since` commit by SHA, so a repack in the graded repository can no longer kill a copy mid-clone and a commit no branch reaches still lands in the copy. Both run with `fetch.fsckObjects` off, so a `transfer.fsckObjects` set globally does not refuse an old commit with a malformed header that the repository already holds. A copy still holds its own objects, so a reset and `gc` in the author's checkout cannot break it. Each copy costs more: on a 387 MiB repository a copy took 1.9 s to clone instead of 0.02 s, five copies 13.9 s instead of 4.4 s with checkout, and each wrote its own 387 MiB pack.
  - **Before:** the local clone hardlinked object files one at a time, and a `git repack -d` in the repository, such as the one `git maintenance run --auto` starts after a commit, deleted a file between the listing and the copy. The clone died with `failed to copy file`, `hardlink different from source` or a ref to a missing object, and `grade_prep` exited before any grader started.
  - **Seen on:** a fan-out grade whose prep failed while a commit's detached maintenance repacked the repository.
- `skills/pr-grade/scripts/grade_prep.py`: changed the proof-copy failure message, and `proof_dir.py`'s own, to print the whole git command line, so it says whether the clone, the fetch or the checkout failed.
  - **Before:** the message named the command's first words only, which for the checkout, and with this release's `-c` options for every call, were an option instead of the subcommand.
  - **Seen on:** this release's code review.

## 0.21.0

A refutation in the 0.19.0 form, a `Command:` and its `Output:`, now lands under `Could not verify`. A repository that vendors these scripts vendors 0.21.0 before it updates the installed plugin.

- `skills/pr-grade/scripts/grade_block.py`: changed the `Suspects:` merge to count a `refuted` line only when a `Proof test:` line below it names a file that is there, resolved, under that grader's `proofs/refuted/`, to settle a refutation by a file the coordinator can open and rerun instead of by parsing the command the grader wrote. The merge checks that the file is there and never runs it. `read_report` takes a `Proof test:` line only outside the suspect's fences, so a line a run printed names nothing. Any other refutation, a `Command:` and `Output:` pair included, moves to `Could not verify` as refuted without a proof test, at the rank its line gives.
  - **Before:** `is_run` judged each `Command:` against tables of runners, wrappers, shells and separators, and every round of patching it moved a case between failing open and failing closed.
  - **Seen on:** issue #84, where four grade rounds of its parked branch each found a new P2 in that check.
- `skills/pr-grade/scripts/grade_block.py`: removed `is_run`, `_program`, `_unfenced`, the `RUNNER`, `SEPARATORS`, `WRAPPERS`, `WRAPPER_VALUES`, `DURATION`, `SHELLS`, `COMMAND` and `OUTPUT` patterns, and each read suspect's `runs` key, which `proofs` replaces, to leave `read_report` the one reader of a suspect's fenced output.
  - **Before:** `_suspects` tracked fences its own way to split each `Command:` from its `Output:`, and its disagreements with `read_report` were rounds 2 to 4 of issue #84's P2s.
  - **Seen on:** issue #84.
- `skills/pr-grade/scripts/grade_block.py`: changed `settle_suspects` to return each claim with whether it blocks, read from the suspect's rank, the first `P<n>` on its line, so a P3 whose stated ranking rule names a P2 leaves the score.
  - **Before:** the merge read any P1 or P2 in a suspect claim's text as blocking, which every P3 line explaining why it is not a P2 would have tripped.
  - **Seen on:** this release's rule that every suspect line states its rank and the rule behind it.
- `skills/pr-grade/scripts/grade_block.py`: fixed `_opens_item` with a rule that an `S<n>` line under `Suspects:` starts a suspect at any depth, so the `Proof test:` lines below a deeper-indented suspect are its own.
  - **Before:** an `S2` line indented past `S1` folded into `S1`, and a `Proof test:` under it closed `S1`.
  - **Seen on:** this release's round 1, P3 L9.
- `skills/pr-grade/scripts/grade_block.py`: changed the merge to list a finding's proof test kept under a grader's `refuted/` apart from the others, under a heading saying the `remove:` line deletes it without refusing, so the coordinator is not told a refusal will hold it.
  - **Before:** such a test was listed under "which refuses while one is still here", and the remove deleted it.
  - **Seen on:** this release's round 1, P3 L6.
- `skills/pr-grade/scripts/proof_dir.py`: changed `make` to create an empty `refuted` directory in each `proofs` directory, and `remove` to delete what is under it without the kept-proof refusal, so a test that refuted a suspect lives for the grade and never enters the repository.
  - **Before:** any file under `proofs/` made `remove` refuse until it was moved or `--drop-proofs` deleted every kept test.
  - **Seen on:** issue #84's design comment.
- `skills/pr-grade/scripts/grade_prep.py`: added a `Your refuted directory` line to each grader's block, naming its `proofs/refuted/` by full path, to give the grader a literal path to write the test to.
  - **Before:** the block named only the proofs directory.
  - **Seen on:** issue #84's design comment.
- `agents/grade.md`: changed the suspect rules so a grader ranks each suspect by section 5's ranking rule before it decides how to settle it, keeps the run it makes to refute one as a passing test in its refuted directory named on a `Proof test:` line, and writes the rank and the rule behind it on every suspect line, P2 and P3 alike, to make a rank lowered to skip a test and a rank raised to look careful the same visible error.
  - **Before:** a refutation was a `Command:` and `Output:` pair, and the rule for a P3 ("spend no proof run on a nit to keep a grade clean") named only what ranking down saved.
  - **Seen on:** issue #84's design comment. This release's round 1 found the grader's own dropped suspicion, its inputs and its no-copy `remove:` rule still described the old way, two P3 L6.
- `skills/pr-grade/SKILL.md`: changed section 2's list of a grader's own block to name its refuted directory.
  - **Before:** the list stopped at the proofs directory.
  - **Seen on:** this release's round 1, P3 L6.
- `skills/pr-grade/scoring.md`: changed section 5's suspects rule to the proof-file check, and to take an unproven suspect's P3 as the grader ranked it, with its stated rule as the record and no re-rank grade by grade.
  - **Before:** section 5 closed a suspect on a `Command:` that ran code with its `Output:`.
  - **Seen on:** issue #84's design comment.

## 0.20.1

- `skills/pr-grade/scripts/grade_block.py`: fixed `read_report` with one fence rule, `fence_after`, that its finding and suspect readers and `_suspects` share: a fence closes only at a line holding a run of its marker at least as long and nothing else, as CommonMark has it, and a suspect's fence also opens after `Output:` on its line, unless a backtick follows on the line, which makes it a code span. Inside a suspect's open fence an `S<n>` line joins the suspect, and `_suspects` finds `Command:` and `Output:` only outside fences. So a field, suspect or run a script printed stays output and clears no lens or suspect.
  - **Before:** a ```` ```python ```` line inside fenced output closed the fence, and `` Output: ``` `` opened none, so a printed `Verified and clear: L2, L3` cleared lenses the grader never cleared. A printed `S2` line read as a suspect, and a printed `Command:` and `Output:` pair as a run, so an unanswered suspect or a grep-only refutation read as settled by a run.
  - **Seen on:** issue #93, from rounds 3 and 4 of grading issue #84's parked branch, and this release's round 1, two P2 L9.
- `skills/pr-grade/scripts/proof_dir.py`: fixed `remove` with a check that a missing root is shaped like one `make` printed, `pr-grade-proof-` and an eight-character suffix, in the temp directory or in the directory of another proof root on the same line, to refuse a mistyped or truncated root again while a second run of the two-root `remove:` line still succeeds. A suffix with one character changed still reads as removed, since nothing records what `make` printed.
  - **Before:** any path that did not exist printed `already removed: <path>` and exited 0, so a typo read as cleaned up.
  - **Seen on:** issue #94, PR #92's round 2, P3 L9, and this release's round 1, P3 L9.
- `skills/pr-grade/scripts/grade_mode.py`: fixed `scan` with a `try` around the report directory, the git-only fallback's directory and the `scan.json` write that removes whichever was made when any of them fails or is interrupted, and on an `OSError` exits naming it, so a failure after the copy is made leaves nothing in the temp directory.
  - **Before:** an `OSError` there ended the run with the scan's root and clone left behind, and no `remove:` line could name them.
  - **Seen on:** a read of `scan` as PR #92 merged it, after its grade, and this release's round 1, P3 L3.
- `skills/pr-grade/scripts/proof_dir.py`: changed `make` to mark a root `scratch` on the marker's third line when `keeps_proofs` is false, as `grade_mode.py` makes the scan's, and `remove` to drop such a root without the kept-proof refusal, since nothing in the grade flow keeps a proof the scan writes.
  - **Before:** a test the scan wrote under `<scan root>/scan/proofs/` made plain `remove` refuse the scan's root with exit 1, and `--drop-proofs` was the only way past it.
  - **Seen on:** a read of `scan` as PR #92 merged it, after its grade.
- `agents/scan.md`: changed the run rule to say that what the scan writes in its proof copy and scratch directory is scratch and its report is all that survives, so it puts what the graders need in the report.
  - **Before:** nothing told the scan its runs would be removed unkept.
  - **Seen on:** a read of `scan` as PR #92 merged it, after its grade.
- `skills/pr-grade/scripts/grade_mode.py`: fixed the notice `scan` prints when `"scanProofCopy": false` and `make` fails, to name the root for the scan's report instead of a proof copy nobody asked for.
  - **Before:** it printed `notice: no proof copy for the scan, so it reads with git alone`.
  - **Seen on:** a read of `scan` as PR #92 merged it, after its grade.

## 0.20.0

- `skills/pr-grade/scripts/grade_mode.py`: added a proof copy for the first read. On `scan: yes`, `--scan` makes one with `proof_dir.make`, linked as a grader's copy is, names it, its scratch directory and any dependency it did not link in the scan's dispatch line after the unchanged question, and records its root as `scan.json`'s `proof`, so the scan can run inputs without running anything in the author's checkout. A copy that cannot be made prints a `notice:` and the scan goes git-only.
  - **Before:** the scan had no copy and ran nothing but git.
  - **Seen on:** issue #89. On PR #73, across three scans each, the scan that ran inputs raised 7 of issue #75's nine and the git-only scan 5, at a median wall clock of 361 s against 366 s.
- `skills/pr-grade/scripts/grade_mode.py`: changed where `--scan` puts the report's directory, now `<proof root>/first-read/` under the scan's own root, made with or without a copy, so the prep's `remove:` line removes it and `proof_dir.make`'s sweep of an idle root reaches one no prep removed.
  - **Before:** each yes made a `pr-grade-scan-*` directory in the temp directory that only the attach removed, so a second `--scan`, a prep that failed, or one that withheld no grader left it behind for good.
  - **Seen on:** PR #88's round 1, a P3 that issue #86 carried and that moved to issue #89.
- `agents/scan.md`: changed the run rule, so the scan may run a test, a script or an interpreter in the proof copy its prompt names and installs nothing there. In the repository it still runs nothing but git, and with no copy named, as a 0.19.0 `grade_mode.py` dispatches it, it runs nothing but git anywhere.
  - **Before:** the scan ran nothing but git, wherever it was.
  - **Seen on:** issue #89, where the two findings the git-only scan missed were the two reached by running an input.
- `skills/pr-grade/scripts/grade_prep.py`: changed the `remove:` line to name the scan's root after the graders' when `scan.json` holds one, to remove it with the grade's other copies once every grader has reported.
  - **Before:** the `remove:` line named one root.
  - **Seen on:** issue #89.
- `skills/pr-grade/scripts/proof_dir.py`: changed `remove` to take several roots, removing each it can and exiting non-zero naming the ones it refused, and to print `already removed: <root>` for a root that no longer exists, so one `remove:` line covers the graders' copies and the scan's and runs again cleanly after a kept proof test refused it once.
  - **Before:** `remove` took one root, and refused a missing one as not a proof root.
  - **Seen on:** issue #89, and this release's round 1, P2 L9: the second run of the two-root line exited 1 on the scan's root already gone.
- `skills/pr-grade/templates/pr-grade.json`: added `"scanProofCopy": true`, the key that turns the scan's copy off, so the template still shows every key. `false` keeps the 0.19.0 git-only scan, and anything but true or false stops `--scan`.
  - **Before:** nothing configured the scan's copy.
  - **Seen on:** issue #89.
- `skills/pr-grade/scripts/grade_prep.py`: fixed `skill_texts` with a per-file read that skips a file it cannot read as UTF-8 text and names it, in the `--skill` exit and in a `notice:` line, so one stray file no longer drops the skill's text and the messages point at the file instead of the sections.
  - **Before:** one unreadable `*.md` beside the skill gave no skill text at all, and both messages blamed sections 3 to 5.
  - **Seen on:** PR #83's round 2, P3 L8 (issue #82).
- `skills/pr-grade/scripts/grade_mode.py`: fixed `round_one` with a check that git resolves `--branch-base` to `refs/remotes/<branch base>` before it reads the part after the slash as a local branch, so a local base such as `release/c0` no longer reads a re-grade as round 1. Its docstring now says the local-branch case is for a remote-tracking base (issue #91).
  - **Before:** an unrelated local `c0` at the re-grade's fork made a re-grade against `release/c0` read as round 1 and scan again.
  - **Seen on:** PR #88's grade, P3 L9 (issue #86).
- `skills/pr-grade/scripts/grade_mode.py`: fixed `graded_lines` with a literal-path, whole-file count of the kept side of a rename whose other side is excluded, so the count matches the lines the graders' diff shows.
  - **Before:** such a rename counted 0, so a round 1 over `scanAbove` could get no first read.
  - **Seen on:** PR #88's grade, P3 L9 (issue #86).

## 0.19.0

- `agents/grade.md`: added the `Suspects from a first read:` hand-off and a `Suspects:` report field, with one line per suspect as `proven`, `refuted` with a `Command:` and its `Output:`, or `could not verify` with a rank. A dropped suspicion of the grader's own is now closed by a run or listed, never argued away.
  - **Before:** suspects reached a grader as free text, and it wrote them up in whatever shape it chose, including "refuted ... Not run as a test".
  - **Seen on:** the scan-then-proof test, ForgeSmith-OS PR 1435.
- `skills/pr-grade/scripts/grade_block.py`: added `Suspects:` to `read_report` and a check to `merge`. A refutation whose commands run no code, each with its own output, moves to `Could not verify`. A handed suspect with no line, or a proven one naming no finding, stays on the list left to the coordinator.
  - **Before:** nothing read the suspects a grader answered, so an argued-away suspect closed silently.
  - **Seen on:** the scan-then-proof test, ForgeSmith-OS PR 1435.
- `skills/pr-grade/scoring.md`: added to section 5 what the merge prints for each kind of suspect line, and what the coordinator does with each.
  - **Before:** section 5 had no rule for suspects.
  - **Seen on:** the scan-then-proof test, ForgeSmith-OS PR 910, whose proven suspect was ranked P3 for a reason about today's callers.
- `agents/scan.md`: added the first read, an Opus agent at effort `high` with 50 turns, no `CLAUDE.md` and no lens or skill text, given the scan-then-proof test's bare prompt and told to run nothing but git and to write its report to one file, to put an Opus reading of a large change in front of the graders.
  - **Before:** only the Sonnet graders read a change, and on 27 recorded escapes the grader alone expects 8.3 catches a pass.
  - **Seen on:** the scan-then-proof test, where the read then the grader proved 13 of the 27 at P2 or higher.
- `skills/pr-grade/scripts/grade_mode.py`: added `--scan`, which prints `scan: yes` or `scan: no` with its reason, from the mode, the round and `scanAbove` (default 150 changed lines), and on a yes prints the scan's prompt and the prep's `--suspects <dir>`, to start the scan before the prep with no judgment left to the coordinator.
  - **Before:** there was no first read to decide.
  - **Seen on:** ForgeSmith-OS's escape ledger, where changes over 150 lines are 35% of graded changes and 60% of escapes.
- `skills/pr-grade/scripts/grade_prep.py`: added `--suspects <dir>`, which holds back the prompt file and dispatch line of the grader holding L9, and `--attach <proof root>`, which numbers the scan's report into that file as `S1`, `S2` and on, writes `grade.json`'s `suspects` count, and prints the line, to keep every grader waiting on no other and the coordinator from typing the report. A report with no numbered items goes whole as `S1` with a `notice:`. With no report, or a report of another head than the prep's, the grader goes with no suspects and `grade.json`'s `firstRead` says the first read did not run. Either way the attach then removes the scan's directory.
  - **Before:** nothing wrote the `Suspects from a first read:` section or `grade.json`'s `suspects`.
  - **Seen on:** PR #85's round 1, P3 L15.
- `skills/pr-grade/scripts/grade_block.py`: added a `first read:` line to `merge`, from `grade.json`'s `firstRead`, to show in every grade whether the first read ran.
  - **Before:** a grade had no first read to report.
  - **Seen on:** the brief for this release, which requires a scan that fails never to block a grade and never to pass unreported.
- `SKILL.md`: changed section 2 to run `grade_mode.py --scan` first, dispatch the scan with the line it prints, add `--suspects` to the prep, and run the `attach:` line before the withheld grader.
  - **Before:** section 2 began with the prep.
  - **Seen on:** the scan-then-proof test.
- `skills/pr-grade/scripts/grade_prep.py`: changed the default `--branch-base` to origin/main, else a local main or master, else `--base`, the same default `grade_mode.py --scan` reads, to keep a re-grade's Mode and its scan decision on the whole branch in a repository with no origin/main. `fix-and-regrade.md` says so.
  - **Before:** with no origin/main the branch base was `--base`, so a re-grade's block kept only the fix commits' mode.
  - **Seen on:** this release's grade, round 1, P3 L8.
- `skills/pr-grade/templates/pr-grade.json`: added `"scanAbove": 150`, so that the template still shows every key.
  - **Before:** the template had no key for the first read.
  - **Seen on:** the scan-then-proof test.

## 0.18.0

- `grade_prep.py`: added prompt files, one `<proof root>/<group>/prompt.md` per grader holding its shared block and its own block, with one printed line per grader naming the file in place of the blocks, so that the coordinator passes a line as the Agent prompt instead of retyping the blocks. `"promptFiles": false` prints the blocks as before.
  - **Before:** the prep printed a shared block and one block per grader, and the coordinator pasted both into each Agent call, all of it output tokens.
  - **Seen on:** five measured grades in the reader-and-loop study, where the retyping was 13% of the Opus coordinator's time, about 35 seconds a grade.
- `agents/grade.md`: added a first-turn rule for a dispatch that names a prompt file: read it alone and treat it as the dispatch, and stop with `Could not grade: no prompt file at <path>` when it is missing, so that a grader handed one line grades from the same text it was pasted before. A pasted dispatch still reads as it stands.
  - **Before:** the grader's Inputs assumed the dispatch was pasted whole, and its `description` told a dispatcher to paste.
  - **Seen on:** the same five grades.
- `SKILL.md`: changed section 2 to pass each grader's printed line as its Agent prompt, then the `Probe first:` list, and to paste the blocks only in-thread or with `"promptFiles": false`.
  - **Before:** section 2 told the coordinator to paste the shared block and each grader's block.
  - **Seen on:** the same five grades.
- `skills/pr-grade/templates/pr-grade.json`: added `"promptFiles": true`, so that the template still shows every key.
  - **Before:** the template had no key for the prompt files.
  - **Seen on:** the same five grades.
- `grade_prep.py`: added the lens text to each prompt file: SKILL.md section 3's opening and each lens the grader holds, sections 4 and 5, and the lens file less the lens sections of lenses it does not hold, so that a grader reads neither source and a fan-out grader stops reading lenses it does not hold. `--skill PATH` names the SKILL.md to slice, and `"sliceLenses": false` leaves the text out.
  - **Before:** every grader read the whole lens file and SKILL.md sections 3 to 5 itself and re-read them each turn, a fan-out grader all fourteen lenses in both.
  - **Seen on:** 115 ForgeSmith-OS grader runs since 2026-11-10 in the reader-and-loop study, where the two files were 18% of what a grader re-read.
- `grade_prep.py`: changed the dispatch line to name the diff command, so that a grader's first turn reads its prompt file and the change together.
  - **Before:** the line named the file alone, and the grader ran the diff in its second turn.
  - **Seen on:** PR #78's measured grader run, whose second turn read the sources and ran the diff.
- `agents/grade.md`: added the rule that a part under `===== lens text =====` is the grader's copy of the file it names, so that a grader with lens text in its prompt file reads neither SKILL.md nor the lens file. A pasted dispatch, or a file with no lens text, reads both as before.
  - **Before:** the grader read the lens file and SKILL.md sections 3 to 5 in its first or second turn whatever its dispatch held.
  - **Seen on:** the same 115 runs.
- `SKILL.md`: changed section 2 to say what each prompt file carries after the dispatch, and to name `--skill` and `"sliceLenses": false`.
  - **Before:** section 2 said the file held the shared block and the grader's block.
  - **Seen on:** the same 115 runs.
- `skills/pr-grade/templates/pr-grade.json`: added `"sliceLenses": true`, so that the template still shows every key.
  - **Before:** the template had no key for slicing.
  - **Seen on:** the same 115 runs.
- `skills/pr-grade/scripts/grade_block.py`: changed `merge` to print the whole `## Grade` block with every finding, its lines and its `Proof test:` at the repository path, so that the coordinator pastes the block instead of retyping each finding.
  - **Before:** the draft block held only the six fields, so the coordinator typed every finding and its proof out again.
  - **Seen on:** five measured grades, where that retyping was 21% of the Opus coordinator's time, about 55 seconds a grade.
- `skills/pr-grade/scripts/grade_block.py`: added a list of what section 5 leaves to judgment to the merge's print, and wrote the block's `Score` as `<n>/5 floor; settle the items above, then write the score` while that list is open, so that a score is never pasted as settled while a judgment call is open.
  - **Before:** the draft printed `Score: <floor>/5` whatever was open, so a floor of 5 with an outside-lens defect or an unchecked anchor passed `check` pasted as it stood.
  - **Seen on:** the same five grades, read for what a paste-as-printed block would need.
- `skills/pr-grade/scripts/grade_block.py`: fixed `read_report` to keep every line inside a finding's fence as that finding's output, so that a fenced line shaped like a report field neither ends the finding nor clears a lens.
  - **Before:** a fenced `Verified and clear: L1, L2` under a finding ended it and marked L2 clear for a grader that cleared only L1.
  - **Seen on:** round 2 of this pull request's own grade, which reproduced it at the base commit.
- `skills/pr-grade/SKILL.md`: changed sections 5 and 6 to tell the coordinator to paste the merge's block and edit only the lines its judgment touched, so that no finding is retyped.
  - **Before:** section 6 gave the block's shape and the coordinator wrote it out.
  - **Seen on:** the same five grades.
- `skills/pr-grade/SKILL.md`: changed the skill to a core holding sections 1, 2, 4 and 6, with the other sections moved word for word into files beside it: section 3 to `lenses.md`, 5 to `scoring.md`, 7 to `fix-and-regrade.md`, 0 and 8 to `setup-and-enforcement.md`, and 9 to `surface-grades.md`. Each section keeps its number, and the core names each file at the step that needs it, so that a coordinator loads 15,593 bytes on invoking the skill instead of 45,573 and reads the lenses only in-thread.
  - **Before:** invoking the skill loaded the whole file, about 11,000 tokens, re-read on every later turn of the coordinator's session, though since PR #80 a coordinator that dispatches graders never needs the lenses, 44% of it.
  - **Seen on:** the context-loading measurements in the reader-and-loop study, 2026-11-20.
- `skills/pr-grade/scripts/grade_prep.py`: changed `skill_lens_text` to read each numbered section from whichever of the skill's files holds it, and `--skill PATH` to take the skill's directory, or one file holding sections 3 to 5, so that the prompt files keep carrying the skill's lens text after the split and a caller can still name a blinded copy. A section found in two files, or a skill file that is not UTF-8 text, stops the slicing, and a dotfile such as an AppleDouble `._lenses.md` is skipped.
  - **Before:** `skill_lens_text` read sections 3 to 5 from one `SKILL.md`, and `--skill` named that file.
  - **Seen on:** the split above, which `test_the_skill_text_holds_every_lens_and_sections_4_and_5` was written to catch.
- `skills/pr-grade/scripts/grade_prep.py`: fixed `skill_lens_text` to return section 3 whole and cut it with `sliced_lens_file`, so that a non-lens heading between two lenses, such as a `### Note on ranking`, reaches every grader as the lens file's pieces do.
  - **Before:** the text under such a heading reached no prompt file, and the grader was told not to read the source.
  - **Seen on:** round 4 of PR #79's grade, filed as issue #81.
- `agents/grade.md`: changed where a grader reads the skill's sections when its prompt file carries none: section 3 in `lenses.md`, 4 in `SKILL.md`, and 5 in `scoring.md`, with its score taken from section 5 in `scoring.md`, so that a pasted dispatch or a vendored prep with no skill beside it still reads every lens.
  - **Before:** the grader read sections 3 to 5 of `SKILL.md`, the one file that held them.
  - **Seen on:** the split above.

## 0.17.2

- `agents/grade.md`: added `omitClaudeMd: true` to the frontmatter to stop a grader loading the user, project, and local `CLAUDE.md` files of the session that dispatched it, so that a grader reads grading instructions only.
  - **Before:** a grader inherited the dispatching session's whole instruction stack. Measured from `~/Workspace` with the stack present, the grader's first request held 29,332 tokens from 0.17.1's agent and 8,906 with the key, and it re-reads that on every turn. The stack is about the session's work, and some of it (fix every loose end, ask the user) works against grading.
  - **Seen on:** 115 ForgeSmith-OS grader runs since 2026-11-10: a first request of 46,800 tokens against about 10,500 with no inherited instructions, 54% of everything a grader re-reads over a median of 13 turns.
- `skills/pr-grade/templates/pr-grade-lenses.md`: added a sentence under `## Proof` saying a grader does not load `CLAUDE.md`, so that what it needs to run things in the repository goes in that section.
  - **Before:** the template said nothing about `CLAUDE.md`, and a repository could keep its run instructions there on the assumption that its graders read them.
  - **Seen on:** the same 115 ForgeSmith-OS grader runs, whose graders took their repository's `CLAUDE.md` from the dispatching session, a path `omitClaudeMd` closes.

## 0.17.1

- `near_miss.py`: fixed `js_scan` to take a JavaScript or TypeScript file's string literals from the same token pass that finds its comments and regex literals, and to blank each regex literal's body before the string predicates are read, so that a regex is seeded from the file's real literals and no text inside a comment or a regex literal reads as a string.
  - **Before:** the literals came from a quote pattern run over the raw text, so an apostrophe in a comment (`// don't`) opened a "string" that ran to the next quote and swallowed the real literals after it, and a quote inside a regex literal (`/['"]/`) produced a junk literal that seeded the regex beside it. A regex printed "no seed found", or was seeded from the junk and read accepted on every row.
  - **Seen on:** the downstream review of 0.17.0 at `cf18598`, reproduced by a grader run on 2026-11-20 (issue #75, line 361).
- `near_miss.py`: fixed the near-miss table to escape every line break in its rows, so that a pattern holding one, or a node error quoting such a pattern, stays on its row.
  - **Before:** `_describe` printed a multi-line pattern raw, so a pattern line starting `merge:` or `remove:` became a line of the prep's print, and a consumer that reads that print a line at a time read it as the prep's own.
  - **Seen on:** the same review (issue #75, line 516).
- `near_miss.py`: added `MAX_NOTES`, 10, to cap the `not scanned` notes, with a line counting the rest, and listed the files that failed to scan ahead of the files with no scanner, so that the cap never cuts a file the grader has to read by hand.
  - **Before:** each changed file with no scanner added a line; 300 changed `.go` files gave 302 lines, 16,601 characters, re-read on every grader turn.
  - **Seen on:** the same review (issue #75, line 428).
- `near_miss.py`: added `MAX_HIT_LINES`, 10, to cap the line numbers listed for each second reader, with a count of the rest.
  - **Before:** `MAX_READERS` capped the files under an anchor but not their line numbers, and 12 files of 400 hits gave one 19,041-character row.
  - **Seen on:** the same review (issue #75, line 734).

## 0.17.0

- `near_miss.py`: added a near-miss table with two kinds of row to give L9's Boundaries probe a floor. Every predicate the change adds or modifies, a regex or a `startswith`, `endswith`, `in`, `includes`, or `==` test against a marker string in Python, JavaScript, or TypeScript, runs against near misses of a string it accepts: the seed with a prefix, a suffix, other casing, surrounding whitespace, CRLF, a Unicode lookalike, empty, and embedded in a longer word, then every other literal of its file and the touched tests that it accepts. A string predicate is seeded with its own literal, a regex with the first literal it matches there, or printed with "no seed found". Python's `re` runs a Python regex and `node` a JavaScript one, each in a child process with a timeout and a CPU limit; a regex found and not run says why. `near_misses()` is importable alone, for issue #43.
  - **Before:** a grader picked the near misses for a changed check by hand, and the case the check was built for passed while its edges went untried.
  - **Seen on:** EngOS PR #900, where `\*\*\s*withdrawn\b` settled a row headed `**Withdrawn rows**`, and PR #855, where a whole-line anchor and a substring anchor disagreed (issue #47).
- `near_miss.py`: added a second-reader list to name, for each parse anchor the change touches (the string a predicate tests, a regex's longest literal run, a separator), every other file at the head whose code holds the same text, so that two readers of one format get the same inputs. Documentation is dropped as the callers search drops it, and tests are counted, not listed.
  - **Before:** nothing found a second reader, and a grade flagged one only when a grader happened to read both files, then ranked the drift as an L11 cleanup.
  - **Seen on:** EngOS PR #990, where `wave_report.py` split `## Loose ends` by hand beside check-pr's own reader, missed CRLF, and ran into the footer, graded P3 when it was a P2; PR #840, where a builder and CI disagreed on a heading; and PR #975, a second ledger parser (issue #47).
- `grade_prep.py`: added `near_miss.py`'s output to the block of the grader holding `nearMissLens` (default L9), or to the shared block when none does; a skipped L9 skips it.
- `SKILL.md`: changed section 2 and L9's Boundaries to say what the table and the list give the grader holding L9, that both are floors, and that neither moves the score.
- `agents/grade.md`: added how to read `near_miss.py`'s output: settle every row that accepts what the check exists to refuse, seed a regex the script could not, and run the near misses through each second reader.
- `templates/pr-grade.json`: added `nearMissLens`.

## 0.16.2

- `agents/grade.md`: changed the report so a grader names a cleared lens only in `Verified and clear`, with the strongest input it tried as the lens's note, such as `L4 (walked 6 callers)`, and writes an `L<n>:` line only for a lens with a finding, a suspect, or a `Could not verify` item, so that a report records findings and not their absence. Every lens the grader holds is still accounted for, in `Verified and clear` or kept out of it by a finding or a claim. `grade_block.py merge` already built the lens table from `Verified and clear`, findings, and claims, and never read a lens line, so it needs no change: a report from an older grader, lens lines and all, merges as before, and a 0.16.1 merge reads a 0.16.2 report.
  - **Before:** the grader wrote an `L<n>: Clear: ...` line for every lens it held and listed `Verified and clear` as bare ids. About 20% of a three-group round's report text was those lines, which no reader used.
  - **Seen on:** forgesmith-os rounds `fe091b1b` (14,269 characters, 11,402 with the lines trimmed) and `8dc5c1ab` (8,278 to 6,036), where PR #2124 began trimming the lines from the reports it keeps (forgesmith-os issue #2128).
- `SKILL.md`: changed section 3 to say where a clearance's input is written, as the lens's note in `Verified and clear`. The merge's draft block keeps each note, so the PR body's `Verified and clear` line now carries them.

## 0.16.1

- `grade_prep.py`: added `--exclude-path PREFIX`, repeatable, to leave every path starting with PREFIX out of the `Change:` diff and its file count, as lock files are left out of the diff. A branch's mode still counts them, since `grade_block.py check` sizes the mode from every file the pull request touches. A repository that commits its kept grade reports passes their directory so a re-grade does not grade them as code.
  - **Before:** a `--base <last graded>` re-grade diffed every path the fix commits touched, lock files aside, so the reports a `keep` commit filed for the earlier round landed in the change. `notCode` leaves documentation out of a surface's change only, never a branch's.
  - **Seen on:** forgesmith-os PR #1790 grade round 3, where a grader raised a P3 against the round 2 report it was reading as code (forgesmith-os issue #1793).

## 0.16.0

- `SKILL.md`, `templates/pr-grade-lenses.md`, `grade_block.py`, `grade_prep.py`: renumbered the lenses to forgesmith-os's ids and adopted four lenses from its lens file, so that the one repository grading with a lens file and the skill agree on what each id means. L9 is now Correctness, L10 Removed behavior, L11 Cleanup, L14 Old state meets new code (the old L9), L15 Promised coverage, and L16 Ambient assumptions (new, below). L12 and L13 are unassigned. The default groups are forgesmith-os's: correctness (L9, L10, L4, L11, L15), timing (L1, L2, L7, L16), lifetime and contract (L3, L5, L6, L8, L14). `oldStateLens` defaults to L14 and `ambientLens` to L16.
  - **Before:** the skill had nine generic lenses and said it did not replace a correctness review. forgesmith-os's lens file had carried a Correctness lens, Removed behavior, Cleanup, and Promised coverage for a month under ids the skill did not know, and the skill's own L9 meant old state while the lens file's meant correctness.
  - `grade_block.py check` requires every id in `DEFAULT_LENSES` of a repository without a lens file, so a pull request graded under 0.15 and checked under 0.16 is refused until it is re-graded, and a check workflow that leaves `PR_GRADE_REF` at `main` picks that up at its next run. A repository with a lens file keeps its own ids: it adds the headings it wants and sets `oldStateLens` and `ambientLens` where they differ from L14 and L16. One that pinned `oldStateLens: L9` from an earlier template and adopts this release's headings removes the pin, or its replay goes to the Correctness grader.
  - **Seen on:** the forgesmith-os lens file at 2026-11-05 (its `### L9. Correctness` through `### L15. Promised coverage`, and `## Ranking`), and the triage of issue #39.
- `SKILL.md`: added L16, ambient assumptions, to ask what a change assumes about the world outside the process: a tool's exit codes, the clock and locale, the filesystem, and the other sessions on the machine.
  - **Before:** L1, L2, and L7 asked about concurrency inside the process, and nothing asked about the environment. A blind `/code-review high` on the same commits kept finding this class and the grade did not.
  - **Seen on:** EngOS PR #752 (`gh pr checks` exits 1 when a pull request has no checks), PR #910 (a local date against UTC records), PR #840 (a `.DS_Store` blocked a rebuild), PR #990 (a CRLF body read as no section), and issue #310 (a NUL byte hid a caller from grep) (issue #39).
- `ambient.py`: added two lists for the grader holding L16. The exit-code list names every process call the change adds or modifies, in Python, JavaScript, TypeScript, or a shell script, with what the call site does with the exit code and a registry note when the command's codes surprise people; a repository extends the registry under `exitCodes`. The env sweep runs the tests the change touches, in a proof copy of its own, once per perturbation: a timezone east and west of UTC, a Turkish locale, `umask 077`, a `.DS_Store` and a NUL-byte file in each changed directory, and CRLF in each changed data file. A repository opts in under `envSweep` with the command that runs `{tests}`.
  - **Before:** a grader that wanted to prove a `tar` exit 2 was misread built a shim by hand and spent most of a proof budget on it, and no run tried the author's tests under another zone or locale (issues #46 and #38).
- `grade_prep.py`: added `ambient.py`'s output to the block of the grader holding `ambientLens` (default L16), or to the shared block when none does, and one more proof copy, `env-sweep`, when a declared sweep has a changed test to run; a skipped L16 skips both.
- `SKILL.md` section 5: added forgesmith-os's ranking rule, so that a changed default explicit sites keep from reaching, a guard whose wait can time out open, a stand-in check, a validator accepting what the writer drops, enforcement a move left behind, and a check that skips an input its scope covers are each a P2 whoever writes the input today; an L11 finding is always a P3.
- `agents/grade.md`: added how to read `ambient.py`'s output: settle every call with a registry note by a shim on the copy's `PATH` or the reason the call site handles the code, and treat a failing sweep row as a suspect until the run in the copy names the defect.
- `templates/pr-grade.json`: added `ambientLens`, `exitCodes`, and `envSweep`.

## 0.15.0

- `agents/grade.md`: added keeping a proof test, so that a grader whose proof is a test writes it to a `proofs` directory beside its report and names it under the finding as `Proof test: <file>, ran at <repository path>`, to give the repair the test that already reached the trigger.
  - **Before:** the grader proved a finding with a test in its proof copy, reported the command and its output, and `proof_dir.py remove` deleted the copy. The author then wrote a second test for the same defect, and that one could miss the trigger the first one hit.
  - **Seen on:** EngOS's dispute path, which sends a fresh grader to confirm that an author's scenario test reaches the trigger a grader's own test already reached (issue #42).
- `proof_dir.py`: added a `proofs` directory per grader to `make`, printed as `proofs <name>:`, and made `remove` refuse while a kept test is still there, naming each file, unless `--drop-proofs` is passed.
  - **Before:** `remove` deleted the root whatever it held, so a kept test lasted exactly as long as the coordinator remembered to copy it first.
- `grade_block.py merge`: changed the finding list to read a `Proof test:` line as part of the finding above it, print the kept file and its repository path on the finding's line, and print one `mv` line per kept test, quoted for the shell, for the coordinator to run before the `remove:` line. A file named without its directory is looked for under `proofs`, and one the merge cannot find is said to be missing and gets no line.
- `grade_prep.py`: added the grader's proofs directory to its prompt block.
- `SKILL.md`: changed section 7 to start each repair from the kept test, moved to its path, seen red, and committed alone before the fix; a P3 the author fixes ships with its test the same way, and one left listed ships nothing. Section 6's finding shape carries the committed test's path.

## 0.14.0

- `agents/grade.md`, `SKILL.md`: changed how a lens closes, so that a clearance names the strongest input the grader tried and where that input failed to break the code, to keep a lens from closing on a claim nothing checked.
  - **Before:** step 2 said "clear, naming the line or fact that makes it so", which rewards closing at first look. A clearance read `the range is compared with semver.gte` and recorded an opinion; now it reads `0.4.0-beta.1 and >=0.4.0-0 both refused at line 73` and records what was tried.
  - **Seen on:** EngOS PR #905, where the grade found that a prerelease of the next minor passed the later-Runtime refusal and ranked it P3 because "no build writes that range". The lens was cleared on a claim about today's callers, not on an input that tried to break it (issue #40).
- `SKILL.md`, `agents/grade.md`: added a ranking rule to section 5, so that a defect in a check ranks by what the check exists to refuse, never by whether today's callers write the input it lets through.
  - **Before:** section 5 ranked by what a defect does to a run, and a grader read a check's defect as harmless when no current caller produced the input. The check is the only thing between that input and the code, and callers change.
  - **Seen on:** the same PR #905 grade.
- `SKILL.md`, `agents/grade.md`: added a `Probe first:` list to section 1, so that the coordinator names the hunks carrying one of three shapes that keep preceding real defects, and every grader spends its proof turns there first.
  - **Before:** a smell was graded as a note, when it could direct attention. The shapes are a status read out of prose, a second reader of a format another module already reads, and a compound condition of four or more clauses. The list orders a grader's work and moves no score.
  - **Seen on:** EngOS PR #900, where "withdrawn status comes from prose" sat beside the P2 it caused; PR #990, where a second reader flagged as a cleanup P3 was the CRLF P2; and PR #930, where a five-clause ternary held the range defects (issue #41).

## 0.13.3

- `templates/pr-grade-check.yml`: changed the `actions/setup-python` pin from v7.0.0 to v7.1.0 to match this repository's own workflows, which Dependabot bumped.
  - **Before:** the template pinned v7.0.0. Dependabot reads only `.github/workflows/`, so `tests/test_workflow_pins.py` failed the bump until the template followed.
  - **Seen on** pull request #57, the Dependabot actions group bump.

## 0.13.2

- `grade_prep.py`: fixed the docstring to say a changed type, option, or constant gets no line in the caller list, so that a reader knows to pass its callers with `--callers`.
  - **Before:** it said such a change "is named as not derived, never left out silently." The list names only other languages, files an adapter could not read, and entry points. A changed constant printed `- none: the branch modified no function that existed before it`.
  - **Seen on** the README lens table in pull request #62, which repeated the claim until a probe in a proof copy refuted it.

## 0.13.1

- `grade_prep.py`: changed the caller search to drop a hit in a file `notCode` names, with the matcher the mode uses, so that prose using a function's name is not listed as a caller. A function named `clear`, `apply`, `close` or `confirm` is also a word. A file `countAsCode` names stays in.
  - **Before:** the search covered every file but vendored directories, so on a surface grade of baby-day-planner's hooks seven of twenty functions showed thirty documentation hits and no code caller, with the real callers hidden behind "and 105 more". A branch grade had the same search, and only rarely touched a function with a common-word name.
  - **Seen on** the first `--surface` run against baby-day-planner at 54bf3d1, the day 0.13.0 shipped.
- `grade_prep.py`: fixed the caller search to match the name as a fixed string with `-F`, so a JavaScript name with a `$` in it finds its callers.
  - **Before:** the name ran as a regex, so `items$` matched every line that ends in `items` and missed `items$()`.
  - **Seen on** the code review of 0.13.1.

## 0.13.0

- `grade_prep.py`: added `--surface <path ...>` to grade the code under some paths as committed at HEAD, with the empty tree as the base, to reach code that no branch is changing.
  - **Before:** a grade began at a diff, so code nobody touched had no way in. The only route was a throwaway branch that rewrote the files.
  - Every function counts as new. Test files under the paths are left out of the change and the caller list but stay in the proof copy. Callers outside the surface are listed and the ones inside are counted. L7 scans the whole surface, and the mode comes from the surface's files by the rule a branch uses.
  - It takes one surface per command and refuses `--base` and `--branch-base`. A path outside the repository, or with no file committed at HEAD, stops the run with the path named.
  - `history_replay.py` runs for a declared format whose reader is under the paths, with the head as its own base: the empty tree holds no instance and would make the transplant call every record kind in the repository an addition. The replay lists recorded instances but finds no disagreement. Proof copies pass `since=None`, so no pinned install reads as drifted against an empty base.
  - **Seen on:** the baby-day-planner code health audit on 2026-11-04, where a class of bug had passed every branch review and no open branch touched the code that held it.
- `grade_block.py`: added a `Surface:` line to the draft block after `Mode:`, read from `grade.json`, and made `check` refuse a body whose block carries one with "a surface grade is not a pull request grade", to keep a surface grade out of a merge gate.
  - **Before:** nothing marked a block as a surface's, so one pasted into a pull request body could pass for that pull request's grade.
- `SKILL.md`: added section 9, Grading a surface, with when to run one (on a trigger, never a cadence), the command, how to read the score, and what the first run cost, to keep a surface grade from becoming a routine.
  - **Seen on:** the same run, six surfaces and 139 production files for about 900k subagent tokens, with eight proven P2s and fifteen P3s.

## 0.12.3

- `agents/grade.md`: limited the grade agent to deleting only what it created, by its literal path in its scratch directory or proof copy and never by a pattern in a shared directory, to keep a grader's cleanup out of other sessions' files.
  - **Seen on:** EngOS PR #1211's round 3 grade, where a grader used `rm -rf` on every `grade-rules-*` entry in the macOS temp directory. Another session's test kept its repositories under the same prefix.

## 0.12.2

- `grade_block.py merge`: made a repeated heading in a grader's report add to its field, to keep every list the report holds.
  - **Before:** `read_report` replaced a field's items each time its heading opened, so a report with two `Could not verify:` lists kept only the second, and the first list's open claims stayed out of the score floor and the draft block.
  - **Seen on:** EngOS's round 6 grade of `feat/review-records` (EngOS issue #742).

## 0.12.1

- `history_replay.py`: changed the carrier's problems to the ones every value gets identically, unmasked and counted, so that a carrier record whose own text holds the example value no longer makes its other findings read as a refusal of every value.
  - **Before:** the transplant took the carrier's problems from the intersection of problems masked per value. Masking changed that finding for the example value only, so it dropped out of the intersection and showed on every other row as `new kind refused`.
  - A value the carrier's text also holds still shows its own refusal. A problem that names the value differs per value, so a new kind that refuses every value by name still shows as refusing them.
  - Masking now occurs only when a row is printed.
  - **Seen on:** EngOS PR #1064's re-grade prep, with PR #1063 as the carrier (issue #49).

## 0.12.0

- `SKILL.md`, `templates/pr-grade-lenses.md`: added L9, old state meets new code, to catch a changed reader that no longer reads every instance the base read, and a new kind of record that accepts old values its rules exclude.
  - The default groups put L9 with lifetime and contract. `grade_block.py check` requires L9 of a repository without a lens file. A repository with one adds a `### L9.` heading, or names its own id in `oldStateLens`.
- `history_replay.py`: added the replay and the transplant, run for each format that `.claude/pr-grade.json` declares under `formats` when the branch changed its reader, to give the L9 grader a list to start from.
  - They work as the README's [Declaring a format](README.md#declaring-a-format) describes. Instances are merged pull request bodies, files, or lines of files at the base.
  - `grade_prep.py` gives the output to the grader that holds the lens `oldStateLens` names, `L9` by default. When no grader holds it, every grader gets the output.
  - A repository that declares no format pays nothing.
  - **Seen on:** EngOS PR #825, which added a tagged review pass whose findings take one disposition. Its validator let the tagged pass take every disposition an ordinary pass takes. Three grades missed it, the last after the lens file asked for this probe. In a blind replay on PR #825's head, with the transplant's output and the L9 text, two graders out of two reported it at P2.

## 0.11.1

- `grade_block.py merge`: read a finding's file written as an absolute path in the repository or a proof copy as the path inside that tree, so that `<repo>/scripts/canary_scoring.py:95` reads as `scripts/canary_scoring.py:95`.
  - **Before:** 0.11.0 flagged it as not in the head commit, though the diff changed it, and missed its overlap with the same line written relative.
  - It resolves a path cited through a link, such as macOS's `/var` for the `/private/var` git prints.
  - A proof copy under the repository reads as the copy, and an absolute path outside both keeps the note.
- `agents/grade.md`: had the grade agent write a finding's `<file>` as the path inside the repository, as `git diff --name-only` prints it.
  - The merge reads only finding lines this way. A `Could not verify` claim still has the path as the grader wrote it.

## 0.11.0

- `agents/grade.md`: added the enclosing function and an optional span to a finding line, such as `P1 L4 src/reports/run-report-renderer.ts:78 in RunReportRenderer.renderHtml - cached render is dropped` or `<file>:<start>-<end>`, to anchor each finding where the defect is.
  - The grade agent cites the head line where the defect is: the changed line, the head line where removed code was, or the unchanged line the change broke.
  - It takes every number from the head file, never by counting from a hunk header.
  - **Seen on:** EngOS's grader canary of 2026-10-08. A grader proved a P1 on line 78 and cited line 77, the lookup above it.
- `grade_block.py merge`: added a flag on a finding whose line touches no line the graded diff changed, naming the nearest changed line and its function, to catch a finding cited on the wrong line.
  - It reads that function at the head with the scanner's Python and TypeScript adapters. When two changed lines are at the same distance, it names both.
  - It flags and does not refuse, because a defect can be in a caller the change did not touch. SKILL.md section 5 tells how the coordinator re-anchors or confirms each flag.
  - When a `grade.json` names no repository, or git cannot read a diff, it prints `anchors: not checked` with the reason.
- `grade_block.py merge`: taught it to read the symbol and the span while still reading `<file>:<line> - <title>`, so that earlier reports still score.
  - It removes a leading `./` and a column after the line (`<file>:78:5`).
  - When two findings' spans overlap in one file, it flags them as at one line.
  - A 0.10.1 merge dropped all of a finding line with ` in <symbol>`, so a report in the new shape needs a 0.11.0 merge.

## 0.10.1

- `proof_dir.py make`: added a sweep of two kinds of root no make reached before, to clean up proof copies whose own repository can no longer remove them:
  - A root whose marker names a repository that no longer exists, such as a worktree removed after its grade. It is removed after seven idle days. **Before:** only that repository's own make could remove it.
  - A root with no marker, removed on the same terms. A grader makes one when it writes its report after the coordinator removed the root.
- A root of a repository that still exists is still left to that repository. A markerless root's own time protects one that a make is creating now.

## 0.10.0

- `grade_prep.py`: added `--skip L2,L3` to keep lenses out of a grade without a decoy group or a hand-written report.
  - A skipped lens gets no grader and no proof copy. `grade.json` records it under `skipped`, and the prep prints a `skipped:` line.
  - `--skip` refuses a word that is not a lens id the lens file defines, a lens a `--groups` group also names, and a list that skips every lens.
  - **Before:** a repository whose lens file limits a lens to some paths had one way to keep it out. It passed the lens to `--groups` as a separate group. That group got a proof copy no grader used. The author also wrote the group's report by hand, so the merge did not score the round 2/5.
- `grade_block.py merge`: counted a skipped lens as applied and drafted it as `L2 (not applicable)`.
  - A finding or open claim another grader raises under a skipped lens has priority over the skip. A `grade.json` from an earlier prep has no `skipped` key, and skips nothing.
- `grade_block.py merge`: kept each grader's notes in the draft's `Verified and clear`, so that `L3 (not applicable)` stays as written where 0.9.0 drafted only `L3`, to let a checker see a note it disagrees with.
  - A checker can refuse a note, such as a grader that says a lens is not applicable when the repository's rules put it in scope. It could not see a note that the draft removed.
  - The draft still removes a note on a lens that a finding holds, because that lens is not clear.

## 0.9.0

- `grade_mode.py`: changed code that no rule names to grade as silent, to stop unnamed code from grading in the cheap direction.
  - `ordinary` in `.claude/pr-grade.json` lists code where a test would find a defect.
  - A code file is unclassified when `ordinary`, `silent`, `silentCommand`, and a caller's named files do not cover it. An unclassified file increases the mode, as a silent-failure file does.
  - `ordinary` is empty by default and in the template, so a repository without it grades every code change in one subagent or more, until it lists its ordinary code.
  - Tests and `notCode` are never unclassified, and `silent` has priority over `ordinary`.
  - Each unclassified path's reason says to add it to `ordinary` if a test would find a defect there, or to `silent` if none would.
  - While the config has no `ordinary` key, `grade_mode.py` and `grade_prep.py` print one `notice:` line that tells why the mode increased.
  - **Before:** an unnamed path graded as ordinary code. EngOS fixed four such holes by hand. They include its Prettier config and a module its architecture tests use.
- `grade_mode.py`: changed `countAsCode` entries to globs over the full path, so that a repository with a data file in each folder lists it once.
  - An exact path still matches only itself. An entry without a `/` is still a full path, not a file name.
  - **Before:** 0.7.0 took only exact paths, so a repository that adds a data file in each folder had to edit the config for each one. (EngOS adds owner, port, and write-path maps in each slice.) Until it did, the size count did not include the file, and the grade was one tier too cheap.
- `grade_mode.py`: required `silent`, `ordinary`, `tests`, `notCode`, and `countAsCode` to each be a list of strings, stopping with a message otherwise, to keep a stray string from matching every file.
  - **Before:** it read `"ordinary": "src/*"` one character at a time, and its single `*` would make every file ordinary.

## 0.8.1

- `agents/grade.md`: gave the grade agent the Write tool for its report and any scratch script, limited to the report path and the scratch directory its dispatch names, so that a grader in a worktree-isolated session can write its report.
  - **Before:** a worktree-isolated session refuses a `python3 - <<'EOF'` heredoc whose text names git, and a report almost always cites `git grep`.
  - **Seen on:** EngOS Slice 001, where these heredocs were 216 of the 1,730 refusals.
  - It writes a proof test in the scratch directory and copies it into the proof copy with `cp`. It still never edits, stages, or commits anything in the repository.
- `grade_prep.py`, `grade_block.py merge`: renamed a grader's report to `<root>/<group>/grade.md`, which the prep prints, the merge reads, and the stale-root sweep checks, because Claude Code refuses a subagent's Write to a file named `report*.md`.
  - A grader that a 0.8.0 prep dispatched still writes `report.md`, which a 0.8.1 merge does not read. Pass its reply with `merge --report`.

## 0.8.0

- `grade_block.py merge`: added `--report <group>=<file or ->` to take, from a file or stdin, the report of a group that wrote no `<group>/report.md`.
  - **Before:** a grader could reply with its report but not write the file. Its lenses then showed `no report from <group>`, and the floor was 2/5. A coordinator that ran as a subagent could not write the file for it.
  - The merge refuses `--report` for a group that wrote its file, for a group the grade does not have, and for an empty report.
- `agents/grade.md`: had the grade agent confirm its report file exists before it replies, and write it again if not.
- `agents/grade.md`: had the grade agent write each `Could not verify` claim as its own `- ` bullet, which the merge reads as one claim.
- `grade_block.py merge`: joined an indented line under `Could not verify` that starts with a possessive lens id, such as `L2's pool releases the handle`, to the claim above it, to stop it scoring as a blocking claim of its own.
  - This does not apply when the line names a rank, or the claim above is a P3, because then it would not count.
  - **Before:** 0.7.1 made the line a separate claim with no rank, counted it as blocking, and put the floor one point low.
  - A bare lens id still starts a claim, because `L2 pool releases` and `L2 handle may leak` read the same. To count a claim two times is the safe error.

## 0.7.1

- `grade_block.py`: read each lens id in `Verified and clear` with its own note, so that `L1 (a) L2 (b)` and `L1 (a) L2` both clear both lenses, where 0.7.0 cleared only L1 in the first and nothing in the second. `L2 not applicable` still clears nothing.
- `grade_block.py merge`: read a `Verified and clear` with one lens per line as one item per line, so that `L1 (proved by test_x)` then `L3 (no await)` clears both.
- `grade_block.py merge`: kept an indented line that starts with a lens id or a rank as a separate claim, not joined to the claim above. Wrapped prose still joins.

## 0.7.0

- `.claude/pr-grade.json`: added `countAsCode`, exact paths that count toward size even when `notCode` matches them, such as a manifest under `docs/` that the code reads.
  - The mode selector, `grade_prep.py` (its modes, callers, and L7 scan), `check_then_act.py`, and `grade_block.py check` all read it.
  - A listed path that changes after the grade counts as changed code.
- `grade_block.py merge`: joined a line indented under a report item to that item, so that a wrapped `Could not verify` claim is one claim. **Before:** it counted the second line as a separate, blocking claim.
- `grade_block.py`: cleared a lens in `Verified and clear` only when its item is lens ids alone, or lens ids followed by a note in parentheses.
  - `L2 not applicable` no longer clears L2, in `merge` or `check`. `L1 L2 L4` in one item clears all three.
- `grade_block.py merge`: named an unassessed lens in the draft block's `Blocking`. **Before:** it showed `nothing` under a 2/5.

## 0.6.0

- `scripts/grade_prep.py`: added one call that prepares a grade, because on a large session one coordinator turn costs several grader turns and the coordinator did this prep by hand. It:
  - picks the mode;
  - divides the lenses among graders from the lens file's `## Fan-out groups` table;
  - lists the callers of each function the branch changed, for TypeScript, JavaScript, and Python, and names any other language as not derived;
  - runs the L7 scan for the grader that holds L7;
  - makes the proof copies, and prints every grader's prompt.
- `scripts/proof_dir.py`: added a clone of the graded commit per grader, outside the repository, to prove in without registering anything in the repository.
  - The clone links in `node_modules` and `.venv` when their pin files match the graded commit and the branch did not change them. `proofDir` in `.claude/pr-grade.json` names other items.
  - **Before:** graders built worktrees, and one of them leaked at the turn cap.
  - When a root stays behind, the same repository's next grade removes it after a week with no copy made and no report written.
- `grade_block.py merge`: added one call that merges the reports graders write to files into where each lens ended, the findings, the lowest score the rules allow, and a draft block.
  - It never joins two findings at one line, and an unproven P2 under `Could not verify` stays a claim. The coordinator keeps the judgment calls.
- `check_then_act.py`: marked a window the diff did not change, so that a grader does not run the scan again with `--json` to find out.
- `tools/tally_run.py`, outside the plugin: added a measure of a grading run, with each subagent's turns, cache reads, model time, and turn-limit stops, from a session transcript.

## 0.5.0

- `agents/grade.md`: pointed the grade agent at the skill installed with it, `${CLAUDE_PLUGIN_ROOT}/skills/pr-grade/SKILL.md`, and stopped it searching the filesystem.
  - **Before:** graders that searched used up to eight of fifty turns on it, and read three different installed versions.
- `agents/grade.md`: listed everything a dispatch gives in the agent's `description` (the repository and lens file paths, base and head SHAs, lenses, settled checks, declined findings, the callers list, and the L7 scanner output) so that a coordinator that never loads the skill still sees the contract.
- `agents/grade.md`: gave the grader a turn budget it can follow:
  - parallel calls for everything it knows it needs;
  - whole-file reads for short files;
  - `git grep -a` at the graded commit, and shell forms that a worktree-isolated session accepts;
  - a proof ladder of three runs for each finding.
  - Removed "Report by turn 45", because a grader cannot see its turn number.
- `agents/grade.md`: ended every lens in the report with a sentence, and added `Outside my lenses`. An unproven claim that would be a P1 or P2 keeps its lens out of `Verified and clear`, and scores as the finding it would be.
- `agents/grade.md`: lowered the grade agent to `high` effort from `xhigh`, because most of a grader's turns are reading and judgment, and Anthropic's guidance keeps `xhigh` for the hardest coding and agentic work.
- `SKILL.md`: changed the coordinator to:
  - merge the graders' reports before it scores;
  - send a capped grader one message to report;
  - review fix commits and merges before it grades them again;
  - give every grader the callers list, found with `git grep -a`.

## 0.4.0

- `grade_mode.py`, `grade_block.py`: let a repository that embeds the scripts pass in its own rules.
  - `grade_mode.assess` takes `named`, exact paths mapped to the reason each is a silent-failure file.
  - `grade_block.problems` takes `assess`, a selector to use in place of the plugin's.
- `grade_block.py`: loaded the `grade_mode.py` beside it by path, under a private name, so that it does not pick up or replace a caller's own `grade_mode` module.
  - It also no longer adds its directory to `sys.path`, and has no module-level `assess`.
  - A caller that rebound `grade_block.assess`, or imported `grade_mode` after `grade_block` without its own path entry, must pass `assess=` instead.

## 0.3.1

- `grade_mode.py`, `check_then_act.py`: sized a re-grade by the fix commits alone, with `grade_mode.py --base <the last commit graded>` and the scanner on the same base for L7, so that a two-line fix no longer costs what the first grade did.
  - **Before:** without `--base`, the whole branch set the size of every round.
  - Every lens still runs, and the loop stops at the first round with no P1 or P2.
- `SKILL.md`: ranked a finding as P3 when a run fails either way and in the same direction, and the only defect is how the failure reads, such as a traceback where a message belongs. This holds in a re-grade whose fix was about messages.
- Made pr-grade public, so that installing needs no git access and `templates/pr-grade-check.yml` needs no `PR_GRADE_TOKEN`.
  - The template also pins its actions by commit SHA.

## 0.3.0

- `scripts/check_then_act.py`: added a list of the check-then-act windows (lens L7) in the functions a branch changed, so that a grader starts from a list instead of searching by hand.
  - It reads TypeScript and JavaScript through Node with the repository's own `typescript` package, and Python with the standard library's `ast`.
  - It never gates: it exits 0 whenever it runs, and an empty list clears nothing.
  - The skill runs it once per grade, and gives the output to the grader that holds L7.
- `SKILL.md`: moved the grade after a correctness review, not alongside it, and passed the graders the declined findings, each with its reason, so that they spend turns elsewhere.
  - A grader reports a declined finding again only when it can show the reason is wrong.
  - Any review that returns findings works, and `/code-review` is not necessary.

## 0.2.0

- `templates/pr-grade-check.yml`: added a CI workflow that makes the grade a merge gate. It runs the checker from a pinned pr-grade ref, so that a pull request cannot edit the check that judges it. It passed a live test in GitHub Actions.
- `README.md`: added a real grade.
- `grade_mode.py`: stopped on a failed `silentCommand` with the command's own message, not a traceback.

## 0.1.0

- First release: the pr-grade skill, the `grade` agent, `grade_mode.py`, `grade_block.py check`, and the lens and config templates.
