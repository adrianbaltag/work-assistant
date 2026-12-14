# Closing the ticket

The ticket is done when the creator says the result solves their problem (every milestone is
ticked, Part 1 and Part 2 below), or when the engineer tells you the ticket is done. The
engineer can close it at any stage: before the creator's yes, before a plan, or with
milestones still open (a dropped ticket). Then go straight to "Close the ticket" below.

**Part 1: show the creator.** Write a message in `drafts/` for the engineer to paste. Short and plain:

- the real issue, in one line, as the creator confirmed it
- what version 1 does now, following the Then lines of the contract
- how they can see it for themselves
- what waits for later, from the fence
- last line: "Does this solve it? Reply yes, or tell me what is missing."

In `handoffs/HANDOFF.md`, set `## Now working on` to
`PENDING (creator, YYYY-MM-DD): waiting for <name> to confirm the result.`

If the folder has `.git`, commit this edit by name, so the next session does not find it
as a leftover change: `git add handoffs/HANDOFF.md`, then
`git commit -m "Result sent to the creator"`. Never push. Then stop.

**Part 2: the reply.** The engineer brings it, pasted or in their own words. That is their
call, as in clear-ticket. If it was not pasted, ask once: "Did they add any 'but' or any
extra wish?" The engineer's own project (the yes in `requirements.md` says `own project`):
there is no creator, so skip this question.

| What comes back | What it is | Do this |
|---|---|---|
| "Yes", "Works, thanks" | A real yes | Close the ticket (below). |
| "Yes, but can it also ..." | Version 1 is fine, and there is a new wish | Close the ticket. The wish is new work: a new ticket with its own folder, which starts there with `ticket-flow:clear-ticket`. Say so to the engineer. |
| "It does not do X", and X is in the contract | Not done | Add a milestone for X by the rules in `ticket-flow:plan-milestones`. In `handoffs/HANDOFF.md`, take out the PENDING line and put the new milestone under `## Now working on`. If the folder has `.git`, commit the files you changed, by name, with `git commit -m "M<n> added"`. Build the milestone in a new session (or `/clear`). |
| "It does not do X", and X is not in the contract | A new wish, not a fault | The same as "yes, but". Ask the creator if version 1 does what was agreed. |
| The engineer says "the ticket is done" | The engineer closes it | Close the ticket, and write that the engineer said so. |

**Close the ticket:**

1. Add at the end of `requirements.md`. The Status line stays as it is. A ticket that was
   reopened gets a new `## Closed` below its `## Reopened` line: never change or remove the
   old ones. The newest of the two headings decides.

   ```markdown
   ## Closed
   Pasted:
   > <the creator's exact words>
   (<name>, <where: Slack, Jira comment, email, call>, <date>)
   ```

   No paste: in place of the first two lines write `Told by <engineer>: <what the creator said>`.
   Closed by the engineer: write `Closed by <engineer> (<date>): <what they said>`.
   These three are the only labels, and the lines say only what really happened. Never write
   that something was checked or ruled out ("confirmed, no but") unless you asked it in this
   chat and the engineer answered. Then add their answer as a line of its own:
   `Asked about a "but": <the engineer's answer>`.
2. In `handoffs/HANDOFF.md`: take out the PENDING line if there is one, write `Ticket closed` under
   `## Now working on` and `Nothing` under `## Next up`, and add under `## Last update`:
   `YYYY-MM-DD — ticket closed, confirmed by <name>`. When the engineer closed it, the line
   is `YYYY-MM-DD — ticket closed by <engineer>`.
3. If the folder has `.git`: add the files you just changed, by name
   (`git add requirements.md handoffs/HANDOFF.md`, and `CLAUDE.md` if `git status` shows it
   changed), then `git commit -m "Ticket closed"`. Never push.
4. Write the project summary: follow `ticket-flow:project-summary`. A dropped ticket too: the
   page says what was built and why it stopped.
5. Write `drafts/flow-feedback.md`: 2 or 3 lines on what slowed the engineer or was unclear in
   this flow (the steps, not the code), from `handoffs/HANDOFF.md`, `review-notes.md` and this
   session. Ask the engineer nothing: you write it from what happened. Reopened and closed again:
   add a new dated block at the end, never change the old one. `drafts/` is out of git, so it is
   not committed.
6. Tell the engineer the ticket is closed, and in one line that `drafts/flow-feedback.md` is
   there for the colleague who looks after ticket-flow, if they want to pass it on. Stop.
