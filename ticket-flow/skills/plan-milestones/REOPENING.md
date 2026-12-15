# Reopening the ticket

The start and steps 1 and 2: `at-reopen.md`, next to this file (the hook hands it when the engineer
types `reopen:`).

3. A fault or a small change: add this heading in `requirements.md` below everything else and
   above `## The ticket, as pasted (never change)`. Everything else stays as it is, the old
   `## Closed` too.

   ```markdown
   ## Reopened (<date>): <what broke>
   ```

   `<what broke>` is in the engineer's own words. This heading opens the ticket again: the
   hooks and the dashboard read the newest of `## Closed` and `## Reopened`.
4. **Log and commit the reopen now**, before anything else: in `handoffs/HANDOFF.md` add under
   `## Last update` `YYYY-MM-DD — ticket reopened: <what broke>`, and put
   `Reopened: <what broke>` under `## Now working on` in place of `Ticket closed`. If the folder has `.git`:
   `git add requirements.md`, then `git commit -m "Ticket reopened"`. Never
   push. Why first: a later session comes back at step 5 and must find the reopen done.
5. **The fix milestone.** A ticket closed before it had a plan, or with milestones still
   open, gets no new milestone: Step 0 of `SKILL.md` names its next step. Every milestone
   ticked: code waits for a new one. **Is this risky?** Ask it again for the fix, whatever the
   first version was: would the fix change, delete, close or send anything in a live system?
   Yes, and `requirements.md` has no `RISKY:` line: say so; the engineer decides, by the row
   "The job turned out risky" in `PLAN-CHANGES.md`, and the fix gets its dry run first.
   Then propose it by "Changing the plan later"
   (`PLAN-CHANGES.md`): the next free number, its "Done when", and the price. Small changes of
   one reopen go in ONE fix milestone (one build session, one review; its proof = each change's
   test and one check by the engineer): say why in the offer. Changes that touch different things
   may be split: say why too. After the engineer's yes: add it as a milestone line under
   the `## Reopened` heading (the hooks look for it there: until then a session is sent back
   to this step, never to closing), put it under `## Now working on` in `handoffs/HANDOFF.md`, and
   finish as "Changing the plan later" says (`git commit -m "Plan changed"`). The reopen line
   is never written again here. A no, or no answer yet: stop; a later session comes back here.
6. Tell the engineer the fix milestone is built in a new session (or `/clear`). Stop.

When the fix is ticked, the ticket closes again by "Closing the ticket" in
`ticket-flow:build-milestone`: Part 1 shows the creator the fix.
