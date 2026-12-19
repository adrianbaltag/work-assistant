# Rule block for work_repos\CLAUDE.md

Put the block below in `work_repos\CLAUDE.md`, in place of the older "Milestones" block.
It has one part: "Milestones". If you pasted an older copy (a longer one, with rules on what
Claude may write before the creator's yes, a handoff file in the repo, or `quick fix`), paste this
one over it.
Claude reads this block in every session, so it holds only what every session needs.
The skills hold the rest.

```markdown
## Milestones
- A ticket goes through the ticket-flow skills, in this order:
  clear-ticket (until the creator's yes), plan-milestones (until you
  approve the plan), build-milestone (ONE milestone per session).
- Milestone line: `- [ ] M1 — <what it delivers> · Done when: <proof>`.
  Proof = named pytest tests that pass (code milestone),
  `user check — <what the user looks at>`, or both.
- Where the notes are: in the second brain, the project's folder
  `projects/<NAME>/` (requirements.md, plan.md, handoff.md,
  review-notes.md). The repo's CLAUDE.md names it in one line:
  `Notes: second brain, projects/<NAME>/ (...)`. The repo holds code
  only: no notes file goes in it.
```
