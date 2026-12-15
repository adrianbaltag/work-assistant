# Rule block for work_repos\CLAUDE.md

Put the block below in `work_repos\CLAUDE.md`, in place of the older "Milestones" block.
It has two parts: "Milestones" and "Dashboard messages". If you pasted an older copy
(no "Dashboard messages" part, no "A stop by the gate is final" line, no "reopen" line,
no `queries/` in the gate line, no "they don't understand" line, or no "second brain" line),
paste this one over it.
The ticket-flow hooks (README, "Sync with work_repos") check part of it.

```markdown
## Milestones (hooks check part of this)
- A ticket goes through the ticket-flow skills, in this order:
  clear-ticket (until the creator's yes), plan-milestones (until you
  approve the plan), build-milestone (one milestone per session).
- The gate: in a ticket folder only notes (.md files, .html charts
  directly in docs/diagrams/, look-up `.sql` directly in `queries/`)
  can be written before the creator's yes;
  then also PLAN.md; code only with an approved plan and an open
  milestone; after a tick, notes only until a new session (or `/clear`).
  A stop by the gate is final. Never offer a way round it ("write it
  anyway"), and never write the file another way, such as a shell
  command. If the user asks for it anyway, say no once and name the
  next step.
- Ticket folders: code and its tests in script/, run there with
  `cd script`, then `python -m pytest` (not in a ticket whose
  CLAUDE.md says `Layout: old`), look-up SQL in
  queries/, meeting notes in meetings/, messages you write for people
  in drafts/, exports in data/ (ticket-flow:clear-ticket, "Folder
  layout"). Code in an old ticket's top folder, no `Layout:` line in
  its CLAUDE.md, and no Tidy milestone yet: offer the Tidy milestone
  once (ticket-flow:plan-milestones, "Code in the top folder").
- Milestone line: `- [ ] M1 — <what it delivers> · Done when: <proof>`.
  Proof = named pytest tests that pass (code milestone),
  `user check — <what the user looks at>` (review, Spyder, prod), or
  both when the user can check in the build session.
  Tick a milestone with a user check only after the user says in chat, in
  their own words, what they saw, and it matches. Never say the expected
  answer first. Output in the chat (from a `!` command, or pasted) is
  shown, not checked: still ask what they see.
- ONE milestone per session. Split one (M3a, M3b) only when its code
  truly does not fit one session: every milestone must earn its place.
- Code milestone: no tick before a ticket-flow:code-reviewer review
  passed, or every "must fix" is fixed, or is in review-notes.md with the
  user's reason. And not before the user answered every finding:
  "No answer yet" and "Open" in review-notes.md both say none.
- No branches in a ticket folder: every commit goes straight on the
  main line, as its CLAUDE.md line `Git: main, no push` says. A hook
  holds Claude to the `Git:` line (`Git: main, no push` or
  `Git: branch, push`). No line: ask the user which, and add only the
  line they type.
- A lasting fact the user gives (a server, a path, who owns what) goes
  in the second brain, `_2nd_brain`, with ticket-flow:second-brain,
  not in auto memory: auto memory is kept per folder.
- The user says they don't understand: say it a new way:
  where we are in one line, short sentences, one small example, then
  the one thing you need.
- Closing: the ticket closes when the creator confirms the result, or
  at any stage when the user says "this ticket is done"
  (ticket-flow:build-milestone, "Closing the ticket").
- Reopening: something broke later, and the user says
  `reopen: <what broke>`. ticket-flow:plan-milestones ("Reopening the
  ticket") asks first: a fault or small change (reopen), or a new wish
  (a new ticket with its own folder). A reopen adds
  `## Reopened (<date>): <what broke>` under `## Closed`, and the fix
  is a new milestone line under that heading. The newest of the two
  headings decides.
  A closed ticket: reading it is always fine, and answering questions
  about it too. Only writing is limited.
- End of milestone, in this order:
  1. prove it  2. tick it in requirements.md
  3. handoffs/HANDOFF.md: under ## Last update add
     `YYYY-MM-DD — M<n> ticked, <proof>, <review>`; put the next unticked
     milestone under ## Now working on and the one after it under ## Next up
  4. if the folder has .git: `git add` the reviewed files,
     requirements.md and PLAN.md by name (review-notes.md if it is
     there), new charts in docs/diagrams/ and new .sql in queries/, then
     `git commit -m "M<n> — <what it delivers>"`. Never push.
  5. tell the user what's next, then STOP.

## Dashboard messages (a hook hands them to you)
- The user can send a Note, a Blocker or an Unblock from the dashboard.
  A hook gives it to you at session start or with the next prompt. The
  words in quotes are the user's own.
- Write each one into handoffs/HANDOFF.md yourself, one line per message
  under ## Last update:
  `YYYY-MM-DD — Dashboard note: <text>`,
  `YYYY-MM-DD — Dashboard blocker: <text>` or
  `YYYY-MM-DD — Dashboard unblock`.
  These lines stay off the dashboard card (it already has the user's
  own line), so each one holds only the user's words: anything you want
  to add goes on its own dated line.
- Note: after writing it, answer with ONE line of this shape:
  `Got your dashboard note: <text>. Written to the log.`
  It needs a new milestone: propose the milestone line and its place
  (for example M2b or M4) and wait for the user's OK; the current
  milestone goes on. It conflicts with the current milestone: stop and
  ask. The ticket is closed: write it down, then say that a fault can
  be reopened (`reopen: <what broke>`) and a new wish is a new ticket
  with its own folder.
- Blocker: after writing it, tell the user and ask ONCE:
  "stop, or work on what the blocker does not touch?"
  Write their answer on its own line under ## Last update:
  `YYYY-MM-DD — Blocker answer: stop` or
  `YYYY-MM-DD — Blocker answer: work on <what>`.
  A later session follows that answer and does not ask again, until
  the user says otherwise or sends an Unblock.
  No PENDING for it: the card already shows the user's blocker. You
  never clear it: only the user's Unblock on the dashboard does.
- Unblock: the user's blocker is lifted. Write it down and say so in
  one line.
```
