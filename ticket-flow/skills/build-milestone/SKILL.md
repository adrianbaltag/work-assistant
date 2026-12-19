---
name: build-milestone
description: Builds ONE milestone of a planned ticket per session - test first, code, proof, an independent strict review, the tick. Use when the user says "build M1", "next milestone", "continue the ticket" or "start building", or opens a ticket with an approved plan and an open milestone. Also when review findings come back, before ticking a milestone or saying anything is done or fixed, when the last milestone is ticked and the ticket must be closed with the creator, and when the engineer says the ticket is done (at any stage).
argument-hint: <milestone ID, or the creator's reply to the result>
---

<!-- Adapted from obra/superpowers (MIT, © 2025 Jesse Vincent). The licence: `ticket-flow/LICENSE-superpowers.txt`. -->

# Build milestone

One milestone, one session: test first, code, proof, an independent review, the tick. Then stop.

## Rules for the whole skill

- **ONE milestone per session.** When it is ticked, stop. The next one starts in a new
  session. Why: a fresh session reads the plan again instead of trusting its memory, each
  review covers one small piece, and the dashboard card stays true.
  So code is written only with an approved plan and an open milestone; after the tick, only notes
  (`.md`, charts in `docs/diagrams/`, `.sql` in `queries/`) in this session.
- **No code without a failing test first.**
- **No "done" and no tick without fresh proof.** If you did not run the check in this message,
  you cannot say it passes.
- **No tick on a code milestone without a review.** There is no way to skip it.
- Never weaken or delete a test to make it pass.
- Tests never touch a live system. Build a tiny made-up copy of the data instead.
- Build only what the milestone says. A new idea goes on a list for the engineer, not into
  the code.
- Talk in plain, simple words. When the engineer must do something: ONE step, then wait.
- **No branches in a ticket folder.** Every commit goes straight on the main line (the
  folder's one branch, `main` or `master`). A ticked milestone is one commit. Never make,
  switch, merge or delete a branch by yourself, even when the engineer's own rules say that
  work goes on a branch. A folder that is already on another branch: Step 0 says what to do.
- **This plugin decides the steps in a ticket folder:** plan, review, tick, commit, close. The
  engineer's own rules, skills and agents for planning, reviewing, debugging, committing or closing work
  stay quiet here: do not run them on top of these steps. Their rules for HOW code is written
  (logging, code checks such as ruff, style) still count.
- The ticket's `CLAUDE.md`, and `MY_DEFAULTS.md` if there is one in the project folder or the
  folder above it, say how this team lays out, runs and logs its code. Follow them.
- **Where the notes are.** The repo holds code only. `requirements.md`, `plan.md`, `handoff.md` and
  `review-notes.md` are pages in the project's brain folder, `projects/<TICKET-KEY>/`, the one the
  repo's `CLAUDE.md` names. Edit them in place there, and never add them to a repo commit. Why: the
  dashboard reads the brain, and each fact has one home.

## Step 0: where are we?

Read `requirements.md`, `plan.md` and `handoff.md`. Take the first row that fits.

**Notes behind.** Session start says "Notes behind" when `handoff.md` is older than the repo's
newest commit (or you see that yourself in `git log`). Offer once to write the missing
`## Last update` lines from those commits (`git log --format="%h %ad %s" --date=short`), one line
per commit, and write them only after the engineer's yes. Nothing waits for it: a no, and you go on.

| What you find | Do this |
|---|---|
| The engineer says the ticket is done (dropped, or done another way) | Close it, at any stage: before the creator's yes, before a plan, or with milestones still open. Go to "Close the ticket" in "Closing the ticket", and write that the engineer said so. |
| `requirements.md` has a `## Closed` section | Look at the newest of `## Closed` and `## Reopened`: if `## Reopened` is lower in the file, the ticket is open again: if every milestone is ticked and no milestone line under it yet, the fix milestone is missing, so stop, the next step is `ticket-flow:plan-milestones`, "Reopening the ticket", step 5; else take the next row that fits. Else the ticket is closed. Say so. If the engineer says something broke or needs a small change ("reopen: <what broke>"), the next step is `ticket-flow:plan-milestones`, "Reopening the ticket". A new wish is a new ticket with its own folder: it starts there, with `ticket-flow:clear-ticket`. Else stop. Reading the ticket and answering questions about it is always fine: only writing is limited. |
| Status is not `CONFIRMED BY CREATOR` | Stop. The next step is the `ticket-flow:clear-ticket` skill. |
| No milestone lines, or no `Plan approved by` line | Stop. The next step is the `ticket-flow:plan-milestones` skill. |
| A milestone was already ticked in this session | Stop. Tell the engineer to start a new session (or `/clear`) for the next one. |
| Every milestone is ticked, and `## Now working on` in `handoff.md` says `waiting for <name> to confirm the result` | The result is already with the creator. Go to "Closing the ticket", Part 2, and ask the engineer for the reply. |
| Every milestone is ticked | Nothing was sent yet. Go to "Closing the ticket", Part 1. |
| The first open milestone is already built: the newest line under `## Last update` in `handoff.md` says `M<n> built, tests pass, waiting for review`, or `review-notes.md` has a block for it | Do not build it again. If `review-notes.md` has a block for this milestone, the full review is done: go to "Picked up from an earlier session" in `REPAIR-CHECK.md`, next to this file. It says when the proof runs again. No block: the full review never ran, so go to Step 3 and get the whole proof again (run the suite, and ask for a user check again if "Done when" has one; an earlier session's proof does not count), then go to Step 4. The files to review: with `.git`, the changed files in the folder; without it, the files listed in `.claude/review-files.txt`. |
| There is an open milestone | Take the FIRST open one. Tell the engineer which one it is and what its "Done when" says. |

**The branch.** Whichever row you took, unless it told you to stop: if the folder has `.git`,
run `git status` before anything else. Its first line names the branch. `main` or `master`: go
on. Anything else: do nothing by yourself. Tell the engineer which branch the folder is on
and what is on it that the main line does not have (`git log main..HEAD --oneline` lists
those commits; say `master` if that is the main line's name), and ask what to do. Do not go
on until that is settled. Then do what the engineer says: switching, merging or deleting a
branch is their call, never yours. Why: work that sits only on that branch must not be left
behind, or moved, without the engineer.

Only when you took the last row (there is an open milestone to build), check these three
things before you start. In every other row, skip them.

- **Leftover changes.** If the folder has `.git`, run `git status`. Changed files from before
  this session would get mixed into this milestone's review. Tell the engineer what is there
  and ask what to do with it. Do not start until that is settled.
- **Too big?** Read the milestone's section in `plan.md`. Only if it truly will not fit in one
  session, stop and split it (M3a, M3b) by the rules in `ticket-flow:plan-milestones`. The
  engineer approves the split. Then build the first half.
- **Code in the top folder** (an old ticket), with no `Layout:` line in `CLAUDE.md` and no Tidy
  milestone yet: offer the Tidy milestone once, by `ticket-flow:plan-milestones`, "Code in the
  top folder". Why: new code would land beside the old, in the wrong layout.
- **The log.** If `## Now working on` in `handoff.md` names another milestone, or still
  says the ticket waits for the creator to confirm the result, fix it: it names the milestone
  you are about to build.

## Step 1: which kind of milestone is it?

| Its "Done when" says | Kind | What to do |
|---|---|---|
| Named tests | Code | Steps 2, 3, 4, 5, 6 |
| `user check — ...` and no code is written | Check only | Step 3, then Step 6. No review: there is no code to review. |
| Both | Code | Steps 2, 3, 4, 5, 6 |

If a "check only" milestone turns out to need code, it is a code milestone. All steps apply.

## Step 2: test first, one behaviour at a time

Follow the milestone's steps in `plan.md`. Where a new file goes: `at-new-folder.md` in
`ticket-flow:clear-ticket`. The rules for tests: `at-test-file.md`, next to this file.
Read it before your first test file edit.

Python logging: before your first `.py` write, read the laptop's rules
(`at-python-personal.md` or `at-python-work.md`, by `machine=` in `settings.ini`).

1. **Write one test** for one behaviour, with the name from `plan.md` and the exact values
   from `requirements.md`. Use the real code and small made-up sample data. Fake only the
   outside world (database, API, email, clock), never your own functions.
2. **Run it and watch it fail.** It must fail because the behaviour is missing, not because
   of a typo or a bad import. If it passes at once, it tests something that already works:
   change the test. One kind passes at once by nature: a "does not happen" test (the code
   must never send, delete or change X). Keep it, and after step 3 break the code on purpose
   once (take out the check that stops X): the test must go red. Then undo the break.
3. **Write the smallest code** that makes it pass. No options "for later".
4. **Run this milestone's test files**, not only the new test. The whole suite and the browser
   tests run once, at the end, after the last milestone: a full run per milestone costs minutes
   and tokens. Report every failure by name, even one you did not cause.
5. **Tidy up** names and repeats while the suite stays green. No new behaviour here.
6. Next behaviour: back to 1.

A test with one of these signs passes for the wrong reason, or breaks for none. Change it:

| Sign | Do this instead |
|---|---|
| Breaks when the code is rearranged but does the same thing | Test through the function the job calls |
| Checks that one of your own functions "was called" | Check the result |
| Looks inside the code's own working data to see what happened | Check what the code gives back or writes out |
| Works out the expected value the same way the code does | Write it as a plain number or text, from `requirements.md` |

If you wrote code before its test, delete that code and start again from the test. Do not
keep it "for reference".

A bug you meet on the way: first a test that shows the bug and fails, then the fix. The test
stays, so the bug cannot come back. Its cause is not clear at once: read `BUGS.md`, next to
this file.

If the plan turns out to be wrong (a step that cannot work, a missing piece), stop and tell
the engineer. Fix the plan together by the rules in `ticket-flow:plan-milestones`, then carry
on. Never quietly build something other than what the plan says.

## Step 3: prove it

Read the milestone's "Done when" and get exactly that proof.

| "Done when" says | The proof | Then |
|---|---|---|
| Named tests pass | Run this milestone's test files now. The last milestone: also the whole suite and the browser tests, once. Read all of the output: those tests exist and pass, nothing fails, no errors. | Quote the result, for example "6 passed". |
| `user check — ...` | By the rules in "A user check" below: a fresh agent holds the output against the real thing, or the engineer looks when only their eye can judge. | Show the report, or wait for their answer, then compare. No answer, or "not yet", is not a pass. |
| Both | Both. Tests first. | |

**A user check.** Two kinds: <!-- 2026-12-18 fix: the engineer asked for a fresh agent to check output against the real thing -->

- **Output held against the real thing** (a list against a folder, a count against a file): a
  fresh-context agent does the looking, because it has not seen the build, so it looks without
  bias. Give it what to run (read only, a dry run only) and where to look, never the answer you
  expect. Show the engineer its report, with its last line: it
  matches, or it does not and why.
- **A look only the engineer can judge** (a page, a mock-up, a picture): the engineer looks, by
  the steps below.

When the engineer looks, whatever it checks:

1. Show what to look at: what to open or run, and where to look. One step at a time.
2. Ask an open question: "What do you see there?", "How many rows do you count?"
3. Never say the expected answer first, and never count it, read it off or sum it up for
   them. After "you should see 12 rows, right?" the engineer can only say yes, and that yes
   proves nothing.
4. Compare only after their answer. It fits what `requirements.md`, the tests or the script's
   own output say: a pass. It does not: say what was expected, and take it as a failed proof
   (below).

Output that lands in the chat, from a `!` command the engineer ran or pasted by them, is
shown, not checked. You can read it, but nobody has said yet what they see in it. So still
ask the open question, and wait for their own words. `!` is a fine way to run the step: it
is only not the answer.

These are not proof:

- an earlier run, or "should pass now", "looks right", "probably"
- a test that passes for another milestone
- another agent saying the tests passed: run the tests yourself
- green tests, when "Done when" asks for a user check
- the engineer's "yes" to an answer you said first: ask again, with an open question
- output in the chat, from a `!` command or a paste: it is shown, not checked. Ask what
  they see in it

If the proof fails, say what really happened, with the output. Then fix it or ask. Do not go on.

## Step 4: the independent review (code milestones)

The reviewer is a separate agent that has never seen this session. It can only read. It
judges the code, not your reasons. This first review is full and strict: it reads
everything the milestone changed. A review after it only checks the repairs (Step 5).

1. **Collect what changed.**
   - With `.git`: for each new file, by name, run `git add -N <file>` (never a data file or
     a file with logins). Then save the changes to a file with
     `git diff HEAD --output=.claude/review.diff`. Make the `.claude` folder first if it is
     not there.
   - Without `.git`: save the list of files this session made or changed in
     `.claude/review-files.txt`, one path per line. If the file is already there, an earlier
     session of this milestone wrote it: keep its lines and add yours. A later session cannot
     know what this one changed, so the list must be in a file. If you picked the milestone up
     from an earlier session and the file is missing, ask the engineer which files belong to
     this milestone.
2. **Start a fresh `ticket-flow:code-reviewer` agent.** Give it only these:
   - the path of the diff file, or the list of changed files from `.claude/review-files.txt`
   - the milestone ID, and the paths of `plan.md` and `requirements.md`

   Never give it your reasoning, a description of what you built, a note that the tests pass,
   or a hint about what to skip. It must judge from the code alone.

   Say nothing about how risky the job is. The reviewer works that out itself, from the
   `RISKY:` line in `requirements.md` and from what the code does. Do not ask the engineer
   about it either.
3. **Read the whole review** before you do anything. It has a `RISK:` line, a `MUST FIX`
   list, a `GOOD TO KNOW` list, and a last line: `VERDICT: PASS` or `VERDICT: FIX`.

If the reviewer cannot be started (the plugin's agent is missing, an error, no budget left):
do not review your own code and call that a review. The milestone stays open. Add under
`## Last update` in `handoff.md`:
`YYYY-MM-DD — M<n> built, tests pass, waiting for review: <why it could not run>`.
Tell the engineer, and stop.

If the engineer asks to skip the review, say no kindly and say why: the tick means "proved
and reviewed", and it is worth nothing if it sometimes means less. Then offer what does help:
the milestone waits as it is, with the line above in the log, until a review can run.

## Step 5: the findings

| List | What is in it | The tick |
|---|---|---|
| `MUST FIX` | A real case ("with this input, this wrong thing happens") and one of four reasons: a wrong result, a broken promise to the creator, harm to a live system (in every job: a test that reads a live system), a secret | Waits until it is fixed, or the engineer says no and gives a reason |
| `GOOD TO KNOW` | Everything else: weak spots, and doubts with no real case | Does not wait. The engineer sees these once and picks. |

`VERDICT: PASS` means `MUST FIX` is empty. There can still be notes under `GOOD TO KNOW`.

The reviewer sorts by how risky the job is. So the same weak spot can be a "must fix" in a
job that changes a live system, and "good to know" in a job that only reads. Never move a
finding to the other list yourself.

**Write it down first.** The rules: `at-reviewer-back.md`, next to this file. Read it
when a review comes back. The block in `review-notes.md` has this shape:

   ```markdown
   # Review notes

   What the code reviews found, and what happened to it. One block per milestone.

   ## M<n> (YYYY-MM-DD)
   Repair checks so far: 0

   No answer yet (the engineer has not said what to do):
   - MUST FIX: <the finding, word for word>
   - GOOD TO KNOW: <the finding, word for word>

   Open (picked for repair, not past a repair check yet):
   - MUST FIX: <the finding, word for word>
   - GOOD TO KNOW: <the finding, word for word>

   Left as it is (the engineer's choice):
   - GOOD TO KNOW: <the finding, word for word>
   - MUST FIX: <the finding, word for word>. Reason (<engineer>): <their reason>
   ```

`VERDICT: PASS` and no notes: go to Step 6.

**Notes before the tick.** `GOOD TO KNOW` notes, also with `VERDICT: PASS`, go to the
engineer before the tick: "Tell the engineer" below, in one numbered message, then wait for
their pick. Step 6 starts only after the answer.

**Tell the engineer.** First check each finding against the real code. A finding is a claim,
not an order: find the line and see if the problem really happens.

Then tell the engineer about all of them in ONE message, numbered. The "must fix" ones come
first, under their own heading. Then the "good to know" ones. For each one:

- first sentence: what it is about, the code, the plan, or the paperwork (`requirements.md`,
  `plan.md`, the log). Why: a finding about a missing `RISKY:` line once read as doubt about
  the code the engineer chose
- what is wrong, in plain words, and where
- why it matters: what would happen to a real person using this
- what the fix would change
- if you believe the finding is wrong, or is in the wrong list: say so, with facts (the file,
  the line, a test). No opinions.

A finding that starts with `Approach:` is a doubt about the way the code is built. It is in
one of the two lists like any other finding. Say that it is about the approach: fixing it
may change more than one line.

A finding can say that the code changes something live and `requirements.md` has no
`RISKY:` line. Then the job turned out risky. Never add a `RISKY:` line yourself to settle
it. Stop and tell the engineer that the job turned out risky. The plan changes first, by
the rules in `ticket-flow:plan-milestones` ("Changing the plan later"): it gets its dry run.

Say which ones hold the tick and which do not. End with one question: "Which ones do I fix?
Say 'all', or the numbers."

Then wait. Fix nothing before the answer. This is the only time the engineer is asked about
the "good to know" notes: a later review adds no new ones. When the answer comes, move each
finding in the block before you repair anything.

**Repair what the engineer picked.** (A session that picked the milestone up stages nothing
and checks the whole milestone: see "Picked up from an earlier session" in `REPAIR-CHECK.md`.)

1. If the folder has `.git`, first stage the files the last review looked at, by name:
   `git add <file> <file> ...` (never a data file or a file with logins, never everything
   at once). After a repair check, those are the files its repairs touched. From here on, a
   plain `git diff` shows only the repairs.
2. Take the picked findings one at a time:
   - Write a test that shows the problem, and watch it fail. If it passes, it does not show
     the problem yet. If the problem cannot be shown in a test, tell the engineer and ask
     how to go on.
   - Fix only that. Run this milestone's test files.

**Does it need a new review?**

| What you repaired | Then |
|---|---|
| At least one "must fix" | A repair check: read `REPAIR-CHECK.md`, next to this file. |
| Only "good to know" notes, and every fix stayed small | No new review. Go to Step 6. |
| Only "good to know" notes, and a fix grew | A fix grew when it adds new behaviour, or touches a code file the note does not name (its own test does not count). Tell the engineer that it grew, and why. Then a repair check (`REPAIR-CHECK.md`). |
| Nothing | Go to Step 6. |

**A repair check, or a milestone picked up from an earlier session:** read `REPAIR-CHECK.md`,
next to this file. It holds the repair check, what comes back, a pointer to the stop rule (two rounds
at most) and "Picked up from an earlier session".

If the session ends with the milestone still open, add under `## Last update` in
`handoff.md`:
`YYYY-MM-DD — M<n> built, tests pass, waiting for review: <N> findings open in review-notes.md`.
The block already holds every finding, so nothing else has to be saved.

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

## Closing the ticket

The last milestone is ticked, the creator replied to the result, or the engineer says the
ticket is done: read `at-ticket-done.md`, then `CLOSING.md`, both next to this file. It holds Part 1 (show the creator),
Part 2 (the reply) and "Close the ticket".

## Stop and start over when

- you wrote code before its test
- a new test passed the first time you ran it (a "does not happen" test: Step 2, item 2)
- you cannot say why a test failed (read `BUGS.md`)
- you are about to write "done", "fixed" or "works" without a run in this message
- you think "too simple to test", "I'll add the test after" or "just this once"

## Common mistakes

| Mistake | Do this instead |
|---|---|
| Starting the next milestone "because there is time" | One per session. Stop. |
| Ticking in the same message as a code change, with no run after it | Run the milestone's test files, then tick |
| Telling the reviewer what you did, why it is right, or how risky the job is | The diff and the three paths. In a repair check also the old findings, word for word. Nothing else. |
| Sending fixes back to the same reviewer | A new one every time |
| Running the full review again after a repair, or in a new session | Only the first review is full. The next ones are repair checks on the findings in `review-notes.md`. |
| Holding the tick for a "good to know" note | Only a "must fix" holds the tick |
| Moving a finding to the other list yourself | The reviewer sorts. If you disagree, tell the engineer why, with facts. |
| Fixing a finding before the engineer answered | One message with all findings, then wait |
| Asking about the "good to know" notes a second time | Once. What is not fixed is in `review-notes.md`. |
| Fixing more than the finding ("while I'm here") | Only that bug |
| Leaving out a finding the engineer said no to | It goes in `review-notes.md`. A "must fix" goes there with their reason. |
| Reviewing your own code when the reviewer cannot run | The milestone waits, and the log says why |
| Saying what a user check should show, then asking "right?" | Show where to look, ask what they see, compare after their answer |
| Making a branch for a milestone | No branches in a ticket folder. Commit on the main line. |
| Finding the folder on another branch, and switching back or merging by yourself | Say which branch and what is on it, and ask. The engineer decides. |
| Running the engineer's own planning, review or closing skill as well | The plugin decides the steps. Their rules for how code is written still count. |
| Committing every file in the folder at once | Only the reviewed files, by name. The notes are brain pages: never in the commit. |
| Taking a new wish for a fault in version 1 | Check it against the contract |
| Writing "confirmed, no but" when nobody asked | Only what happened. A check goes in the file only if you asked it and the engineer answered. |
