## 10. The read-first grade

One reader reports every bug it sees, one agent ranks them, and only a P1 or P2 gets a proof. The lenses are off, but for one: a change whose code handles outside input also gets a grader holding the outside-input lens. A repository turns it on with `"readFirst": true` in `.claude/pr-grade.json`, and `grade_block.py check` takes its block only when the base branch says so.

You run scripts and dispatch agents. You never read the reader's report, rank a suspect, or prove one: the session that wrote a change does not get to call its own bug a note.

1. Commit the change. From inside the repository, run:

   ```sh
   python3 <base>/scripts/read_first.py read --settled '<each check that passed at the head, with its result>' --declined '<each review finding you declined, with its reason>'
   ```

   Pass `--base <branch>` when the branch did not leave `origin/main`. Dispatch the `pr-grade:scan` agent it prints. When it warns that the base branch does not set `readFirst`, as on the pull request that turns it on, dispatch nothing and grade with the lenses, from section 1 of `SKILL.md` on.
2. When the reader returns, run the `rank:` line. Dispatch every agent it prints, all in one message: the `pr-grade:prove` agents, and a `pr-grade:grade` agent when the change handles outside input.
3. When it printed a `split:` line, run that once the ranker returns, and dispatch every agent it prints, all in one message. When the split refuses the ranks, send the ranker its message and run the line again.
4. When every agent has returned, run the `merge:` line and paste the `## Grade` block it prints, as printed. A suspect listed as left to settle has no line its prover wrote: ask that prover for it, in one message, and merge again. For a prover that stopped at its turn limit, send: "Stop investigating and write your report now, from what you have. Put every suspect you have not settled under could not verify."
5. When the block says the outside-input lens is `(off)`, no added line held a word on the script's list. Say so below the block when you know the change handles outside input.
6. Lower the `Score` to 1/5 when a finding contradicts what the change says it is for. Never raise it.

A P1 or P2 blocks whether it was proven or could not be verified. One attempt is all it gets, so do not dispatch another. The same goes for a P1 or P2 the outside-input grader saw outside its lens. When a prover refuted that same bug, tell the person deciding which test did. A P3 is listed with no proof and never blocks. A bug the base has too is a P3, unless the change worsens it or claims to fix it. So is a bug in code that can never run. One in code that is only not switched on yet still blocks. A gap in a check blocks whether or not anyone sends that input today.

To fix one, move its proof test to the repository path the merge printed, see it red, and commit it alone. Then commit the fix and start again at step 1 with `--base <the last commit graded>`, so the reader reads the fix alone. Add `--branch-base <branch>` when the branch did not leave `origin/main`. The loop ends at the first round with no P1 or P2. The block of that round goes in the pull request, with the P3s of the earlier rounds below it.

Run the `remove:` line once each kept proof test has moved.
