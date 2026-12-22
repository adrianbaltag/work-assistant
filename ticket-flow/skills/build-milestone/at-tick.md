# The tick

The last step of the build-milestone skill. "Step 3", "Step 5" and "Closing the ticket" are parts of its
`SKILL.md`, next to this file.

## Step 6: close the milestone

Only when the proof is in hand and, for a code milestone, the review is settled: the last
review said `VERDICT: PASS`, or every "must fix" is fixed or is under "Left as it is" in
`review-notes.md` with the engineer's reason. In the milestone's block there,
"No answer yet" and "Open" both say `none`. A "good to know" note never holds the tick.
In this order:

1. If any code changed since Step 3, or this session never ran Step 3 (a picked-up milestone
   with nothing open), run this milestone's test files once more (the last milestone: also the
   whole suite and the browser tests).
2. Tick it in `requirements.md`: `- [x] M<n> — ...`. This one line only.
3. If the folder has `.git`, commit the code that was looked at. The commit holds code only:
   the notes are brain pages.
   - Delete `.claude/review.diff`.
   - Add by name the files that were in a review. Also new charts in `docs/diagrams/`, new
     `.sql` in `queries/`, and `CLAUDE.md` if you changed it: `git add <file> ...`. Never add
     everything at once. A new test file made for a small "good to know" fix (Step 5) goes in too.
   - Run `git status`. Any other new or changed file was not reviewed, so do not add it. Tell
     the engineer which file it is and ask: does it belong to this milestone (then it goes
     through the review first), or should git leave it alone (then add a line for it to
     `.gitignore`)? Data files and files with logins are always left alone.
   - `git commit -m "M<n> — <what it delivers>"`, straight on the main line: no branch.
     Never push.

   If the folder has no `.git`, delete `.claude/review-files.txt`, so the next milestone
   starts its own list.
4. After the commit, in `handoff.md`, add ONE line under `## Last update`:
   `YYYY-MM-DD — M<n> ticked (<commit>), <proof>, <review>`. Why after: the line names the
   commit, so the notes are never behind the code. The last part says how the review ended,
   and how many findings of this milestone are under "Left as it is" in `review-notes.md`:
   - `2026-11-18 — M2 ticked (a1b2c3d), 6 tests pass, review passed after 1 fix round`
   - `2026-11-18 — M1 ticked (d4e5f6a), 23 tests pass, review passed, 4 notes in review-notes.md`
   - `2026-11-18 — M3 ticked (b7c8d9e), 9 tests pass, review: 1 must fix not fixed, 2 notes in review-notes.md`

   For a check-only milestone the last part is `no code, no review`.
   Put the next open milestone under `## Now working on` and the one after it under
   `## Next up`.
5. If that was the last milestone, do part 1 of "Closing the ticket" now: the message for the
   creator, a draft, not a milestone.
6. Tell the engineer what was done and what comes next. Then STOP. The next milestone starts
   in a new session (or `/clear`).
