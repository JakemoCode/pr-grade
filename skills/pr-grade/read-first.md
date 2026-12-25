## 10. The read-first grade

One reader reports every bug it sees, one agent ranks them, and a P1 or P2 blocks. The lenses are off and nothing is proven. It is how a change is graded unless `.claude/pr-grade.json` sets `"readFirst": false`, and `grade_block.py check` refuses its block when the base branch does. A repository's own lenses are not applied either: its lens headings only name the kinds of defect and the ids in the block. One that relies on its lenses sets `false`.

You run scripts and dispatch agents. You never read the reader's report or rank a suspect: the session that wrote a change does not get to call its own bug a note.

1. Commit the change. From inside the repository, run:

   ```sh
   python3 <base>/scripts/read_first.py read --settled '<each check that passed at the head, with its result>' --declined '<each review finding you declined, with its reason>'
   ```

   When the branch did not leave `origin/main`, pass `--base <branch> --branch-base <branch>`. Dispatch the `pr-grade:scan` agent it prints. When it warns that the base branch sets `readFirst` to false, as on the pull request that takes that away, dispatch nothing and grade with the lenses, from section 1 of `SKILL.md` on.
2. When it has returned, run the `rank:` line, and dispatch the `pr-grade:rank` agent it prints.
3. When that has returned, run the `block:` line and paste the `## Grade` block it prints, as printed. When it refuses the ranks, send the ranker its message and run the line again.
4. Lower the `Score` to 1/5 when a finding contradicts what the change says it is for. Never raise it.

A P1 or P2 blocks as ranked. A P3 is listed and never blocks. A bug the base has too is a P3, unless the change worsens it or claims to fix it. So is a bug in code that can never run. One in code that is only not switched on yet still blocks. A gap in a check blocks whether or not anyone sends that input today.

To fix one, write a test that shows it, see it red, and commit it alone. When no test you can write goes red, the finding may be wrong. Stop and tell the user what you ran, since only a person can overrule the check. Otherwise commit the fix and start again at step 1 with `--base <the last commit graded>`, so the reader reads the fix alone. Keep any `--branch-base` you gave. The loop ends at the first round with no P1 or P2. The block of that round goes in the pull request, with the P3s of the earlier rounds below it.

Run the `remove:` line when you are done.
