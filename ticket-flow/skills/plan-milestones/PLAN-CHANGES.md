# Changing the plan later

Step numbers here are the steps of `SKILL.md`, next to this file.

Plans meet reality. When a build session shows that the plan is wrong:

| What happened | Do this |
|---|---|
| A milestone truly does not fit one session | Split it: M3 becomes M3a and M3b. |
| A step in `PLAN.md` was wrong | Fix the step. |
| A milestone is missing | Add it with the next free number. |
| Code sits in the top folder (an old ticket) | Offer the Tidy milestone once: read `TIDY.md`, next to this file. |
| The job turned out risky: it would change a live system, and `requirements.md` has no `RISKY:` line | Say so. The engineer decides if the job goes on as risky work, never you. If it does: put `RISKY: <what it changes>` at the top of `requirements.md` (the one line a plan change adds above `## Milestones`), and add what "Risky work" in Step 4 asks for. The dry run comes before any change. |
| The creator wants something new | That is not a plan change. It goes to `ticket-flow:clear-ticket`: the creator confirms the new contract, or it waits under "Later". |

Never renumber or reword a ticked milestone. Show the engineer the changed lines and the new
price (as in Step 7), get their yes, put today's date on the `Plan approved by` line, and add
a line under `## Last update` in `handoffs/HANDOFF.md` that says what changed and why.

Then commit the change, if the folder has `.git`, so the next session does not find it as
leftover changes. In the middle of building a milestone: the changed files go in with that
milestone's commit. At any other time: add the files you changed, by name
(`git add requirements.md PLAN.md handoffs/HANDOFF.md`), then `git commit -m "Plan changed"`.
Never push.
