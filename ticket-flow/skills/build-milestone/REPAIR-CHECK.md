# Repair check

Part of Step 5 in `SKILL.md`, next to this file. Step numbers here are that file's steps.

**The repair check.** It does not review the milestone again. It checks only the repairs: is
each old finding really fixed, and did a repair break something?
If `Repair checks so far` says 2 or more, ask the engineer first, as the stop rule says.

- With `.git`: for each new file a repair made, by name, run `git add -N <file>`. Then save
  only the repairs: `git diff --output=.claude/review.diff`. There is no `HEAD` in it this
  time, so it leaves out what you staged.
- Without `.git`: add the files the repairs made or changed to `.claude/review-files.txt`.
  The reviewer gets only those files this time, not the whole list.
- Start a NEW reviewer, never the old one. Give it only these:
  - the words "Repair check"
  - the "Open" list from `review-notes.md`, copied word for word, each finding under the
    heading it had (`MUST FIX`, `GOOD TO KNOW` or `REPAIR NOTES`)
  - the path of the diff file, or the list of the files the repairs touched
  - the milestone ID, and the paths of `PLAN.md` and `requirements.md`

As soon as it comes back, before anything else, bring the block up to date:
add 1 to `Repair checks so far`. Take each `FIXED` finding off. Move each `NOT FIXED` one to
"No answer yet", with what the reviewer says still goes wrong. Put what is new there too.

What comes back:

| It says | What it means |
|---|---|
| `FIXED` | The old finding is gone, and its test would catch it if it came back. |
| `NOT FIXED` | The old finding is still there. It keeps the heading it had. |
| `broken by a repair` under `MUST FIX` | Something worked before the repair and does not now, with a real case and one of the four reasons. A "must fix". |
| `new, outside the repairs` | A new "must fix" the reviewer ran into. It adds no new "good to know" notes. |
| `REPAIR NOTES` | A repair broke something that fits none of the four reasons. It does not hold the tick. The engineer sees it and picks, as with a "good to know" note. |

- Nothing is under "No answer yet": go to Step 6.
- Something is: tell the engineer in one message, as in "Tell the engineer" (Step 5), and
  move each finding by their answer. After `VERDICT: PASS` none of it holds the tick, and what they pick is repaired
  like any "good to know" note. After `VERDICT: FIX` it is the next round, if the stop rule
  below allows one. Both start at step 1 of "Repair what the engineer picked".

One round is: the repairs, then one repair check. So a milestone gets three reviews at most:
the full one and two repair checks, in one session or in several. After two rounds (the
block says `Repair checks so far: 2` or more), start no repair check on your own,
whatever is open. If a repair check would be next, or a "must fix" is still open, stop.
Tell the engineer plainly where things stand and ask what to do:
another round, split the milestone, or think the approach over. If findings wait for an
answer too, ask both in ONE message: the findings, then this question. No tick while a
"must fix" is open. "Another round" is one round: ask again after every extra round.

**Picked up from an earlier session.** Step 0 sends you here when `review-notes.md` has a
block for this milestone. The full review is done: do not run it again. Trust nothing an
earlier session staged or knew about files. In this order:

1. Something is under "No answer yet": tell the engineer and move each finding by their
   answer, as in "Tell the engineer". Never repair a finding the engineer did not pick.
   If `Repair checks so far` says 2 or more and a repair could follow, the stop rule's
   question goes in the same message.
2. "Open" says `none`: the review is settled. No new proof and no repair check here: go to
   Step 6 (its step 1 runs the suite once, so the tick has fresh proof).
3. A finding is under "Open": for each one, see if its repair is there: a test that shows the
   problem, and it passes. If not, repair it now, test first. Stage nothing in this session:
   skip step 1 of "Repair what the engineer picked".
4. Then get the whole proof again (Step 3: an earlier session's proof does not count), and run
   a repair check, whatever the table in Step 5 says ("Does it need a new review?"): the code
   may have changed since the last review, by hand or in Step 3 of this session.
   If `Repair checks so far` says 2 or more, ask the engineer first, as the stop rule says.
   When the check comes back, go on at "As soon as it comes back" above.

Every repair check in this session, the first one too, gets the WHOLE milestone:

- With `.git`: `git add -N` each new file, by name, then
  `git diff HEAD --output=.claude/review.diff`, as in Step 4. If `git status` shows an
  untracked code or test file you did not make, ask the engineer first if it belongs to
  this milestone.
- Without `.git`: add the files this session made or changed to `.claude/review-files.txt`,
  then give it the whole list.
- In place of the words "Repair check", say: "Repair check on a picked-up milestone. This
  holds the whole milestone, not only the repairs. Check only these findings."
