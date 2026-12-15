---
name: handoff
description: Writes, ticks and moves the project's handoff, handoffs/HANDOFF.md - the tick boxes that carry the work from one session to the next. Use when the user says "handoff" or "write a handoff", when a session starts with no handoff, when a box under Next up is done, and when every box is ticked or the user types done.
---

<!-- Agreed 2026-12-12 (setup rethink row 1): plain English, no caveman; no Done, Model or Suggested skills
sections (a ticked box is the done). "True then: check the code before acting." is Matt Pocock's line
(mattpocock/skills, MIT): see ticket-flow/LICENSE-mattpocock-skills.txt. -->

The handoff is one file per project: `handoffs/HANDOFF.md`. It stays open across sessions until every box is
ticked. Write it in plain, simple English, short lines.

## The shape

Every heading, in this order. The guard refuses any other shape.

```markdown
# HANDOFF: <project name>
Written (the hook fills this in). True then: check the code before acting.
This session: <1-2 sentences: what this session did>

## Now working on
<one line: where the work stands>

## Next up
- [ ] <a step small enough for one session>
- [ ] <the next step>

## Last update
- YYYY-MM-DD — <what happened>

## Watch out
<gotchas, and what the work needs that is not in the repo: a login, a file on another laptop, a person's answer>

## Files that matter
- <path>: <why>

## Open, Claude's ideas
- <an idea nobody has agreed to yet>
```

- After each Write, a hook stamps the real time on the Written line: read the file again before the next edit.
- Logins and other secrets never go in the handoff.
- Outside a repo, an OPEN ITEMS topic's handoff is `<brain>/O.I._HANDOFFS/<slug>.md`, in this same shape. The
  hooks say when to add, tick and close a topic.

## Ticking a box

When the step of a box is done and proven, change `- [ ]` to `- [x]` with the Edit tool, and add a dated line
under `## Last update`. Edit the file; write it whole only when it is new.

## Every box ticked: the next handoff

1. Write `handoffs/HANDOFF-new.md` in the same shape: what is left, with new boxes.
2. Run `python3 "${CLAUDE_SKILL_DIR}/../../scripts/swap_handoff.py" ask swap` from the project folder.
3. Show the user `This session` and the boxes of the new handoff, and ask for their yes.
4. After the reply `yes`, run `swap_handoff.py swap`. The old handoff moves to `COMPLETED_HANDOFFS/`.

Nothing left to do: run `swap_handoff.py ask finish`, ask the question it prints word for word, and after the
reply `yes` run `swap_handoff.py finish`.

Windows: `python "${CLAUDE_SKILL_DIR}\..\..\scripts\swap_handoff.py" ...`. If `${CLAUDE_SKILL_DIR}` is not filled
in with a real folder, use the "Base directory for this skill" shown above. The script is the only way a handoff
moves: when it refuses, tell the user its sentence.
