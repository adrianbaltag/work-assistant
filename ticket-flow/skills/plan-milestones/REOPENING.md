# Reopening the ticket

The engineer says something in a closed ticket broke, or needs a small change:
"reopen: <what broke>", or the same in other words. No reason given: ask what broke.

A prompt that starts with `reopen:` brings 3 parts from a hook: the Status line, the newest
`## Reopened` part and the project's brain page. Start from those. Open the whole
`requirements.md` only when they are not enough.

1. **The folder.** If the folder above this one holds the hidden file
   `.work-assistant-completed`, or this folder is not inside the work_repos folder, stop: the
   dashboard's ✓ Complete moved it to the folder for completed projects. Tell the engineer to
   Restore it on the dashboard's Completed tab first, then open Claude in the folder under
   work_repos. Why: only Restore brings a folder back, and the hooks watch only work_repos.
2. **Ask first, every time, before anything is written:** "Is this a fault or a small change
   in what was agreed (reopen), or a new wish (a new ticket)?" A new wish: say it is a new ticket with its own folder, made with
   **+ New project** on the dashboard, and it starts there with `ticket-flow:clear-ticket`.
   Stop.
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
   `git add requirements.md handoffs/HANDOFF.md`, then `git commit -m "Ticket reopened"`. Never
   push. Why first: a later session comes back at step 5 and must find the reopen done.
5. **The fix milestone.** A ticket closed before it had a plan, or with milestones still
   open, gets no new milestone: Step 0 of `SKILL.md` names its next step. Every milestone
   ticked: code waits for a new one. Propose it by "Changing the plan later"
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
