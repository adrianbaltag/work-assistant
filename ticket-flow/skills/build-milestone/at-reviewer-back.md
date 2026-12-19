# A review came back

**Write it down first.** As soon as a review comes back,
before you tell or ask the engineer anything, put what it found in `review-notes.md`, the page beside
`requirements.md` in the project's brain folder (make it if it is not there). A later session goes on from it, so a
break loses nothing. One block per milestone, also when the review found nothing (its shape:
Step 5 of the build-milestone skill).

- A new finding goes under "No answer yet", word for word, with the reviewer's heading.
- The engineer's answer moves it: to "Open" if they picked it, to "Left as it is" if not.
  A "must fix" goes there with their reason: if they gave none, ask for it once.
- "Left as it is" is settled: never ask again, also when a later review reports it again.
- A finding leaves "Open" when a repair check says `FIXED`. A small "good to know" fix that
  needs no new review (Step 5's table) leaves it when the milestone's test files pass.
- A list with nothing in it says `none`.

No finding gets its own line in `handoff.md`. The log gets one line, at the tick
(Step 6 of the skill). Never drop a finding silently.

**The stop rule.** One round is: the repairs, then one repair check. So a milestone gets three reviews at most:
the full one and two repair checks, in one session or in several. After two rounds (the
block says `Repair checks so far: 2` or more), start no repair check on your own,
whatever is open. If a repair check would be next, or a "must fix" is still open, stop.
Tell the engineer plainly where things stand and ask what to do:
another round, split the milestone, or think the approach over. If findings wait for an
answer too, ask both in ONE message: the findings, then this question. No tick while a
"must fix" is open. "Another round" is one round: ask again after every extra round.
