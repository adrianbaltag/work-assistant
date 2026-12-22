# Closing the ticket

When the ticket is done: `at-ticket-done.md`, next to this file: read it first.

**Part 1: show the creator.** Write a message in the brain folder's `drafts/` for the engineer to paste. Short and plain:

- the real issue, in one line, as the creator confirmed it
- what version 1 does now, following the Then lines of the contract
- how they can see it for themselves
- what waits for later, from the fence
- last line: "Does this solve it? Reply yes, or tell me what is missing."

In `handoff.md`, set `## Now working on` to
`PENDING (creator, YYYY-MM-DD): waiting for <name> to confirm the result.` Then stop.

**Part 2: the reply.** The engineer brings it, pasted or in their own words. That is their
call, as in clear-ticket. If it was not pasted, ask once: "Did they add any 'but' or any
extra wish?" The engineer's own project (the yes in `requirements.md` says `own project`):
there is no creator, so skip this question.

| What comes back | What it is | Do this |
|---|---|---|
| "Yes", "Works, thanks" | A real yes | Close the ticket (below). |
| "Yes, but can it also ..." | Version 1 is fine, and there is a new wish | Close the ticket. The wish is new work: a new ticket with its own folder, which starts there with `ticket-flow:clear-ticket`. Say so to the engineer. |
| "It does not do X", and X is in the contract | Not done | Add a milestone for X by the rules in `ticket-flow:plan-milestones`. In `handoff.md`, take out the PENDING line and put the new milestone under `## Now working on`. Build the milestone in a new session (or `/clear`). |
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
2. In `handoff.md`: take out the PENDING line if there is one, write `Ticket closed` under
   `## Now working on` and `Nothing` under `## Next up`, and add under `## Last update`:
   `YYYY-MM-DD — ticket closed, confirmed by <name>`. When the engineer closed it, the line
   is `YYYY-MM-DD — ticket closed by <engineer>`.
3. If the repo has `.git` and `git status` shows `CLAUDE.md` changed: `git add CLAUDE.md`, then
   `git commit -m "Ticket closed"`. Never push. The notes are brain pages: no repo commit.
4. Leave the project summary (`ticket-flow:project-summary`) for the end: it is written in a new
   session, after ✓ Complete, because the story goes next to the pages Complete moves, and Windows
   may refuse to move a folder that a Claude session is open in. A dropped ticket too: the story
   says what was built and why it stopped.
5. Tell the engineer the ticket is closed, and in one line that `/retro` is the way to say
   what to change in this flow (before `/exit`, because it looks back at this session). Then give
   them these steps, with the real name filled in:

   1. `/exit` this session, and close any program that has the folder open.
   2. Click ✓ Complete on the dashboard. Its question names the folder's new place.
   3. Open Claude in that new place and say `summarise this project: <name>`.

   Stop.
