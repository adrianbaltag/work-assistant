# Reopening the ticket

The engineer says something in a closed ticket broke, or needs a small change:
"reopen: <what broke>", or the same in other words. No reason given: ask what broke.

Start from three parts of the project's brain folder: the Status line and the newest
`## Reopened` part of `requirements.md`, and `overview.md`. Read the rest of `requirements.md`
only when they are not enough.

1. **The folder.** If the folder above this one holds the hidden file
   `.work-assistant-completed`, or this folder is not inside the work_repos folder, stop: the
   dashboard's ✓ Complete moved it to the folder for completed projects. Tell the engineer to
   Restore it on the dashboard's Completed tab first, then open Claude in the folder under
   work_repos. Why: only Restore brings a folder back, and the dashboard follows only work_repos.
2. **Ask first, every time, before anything is written:** "Is this a fault or a small change
   in what was agreed (reopen), or a new wish (a new ticket)?" A new wish: say it is a new ticket with its own folder, made with
   **+ New project** on the dashboard, and it starts there with `ticket-flow:clear-ticket`.
   Stop.

Then step 3 on: `REOPENING.md` in the plan-milestones skill.
