---
name: handoff
description: Keeps the handoff that carries work from one session to the next, in the second brain. In a repo it edits the project's handoff.md (Now working on, Next up, Last update); outside a repo it saves a timestamped session page in session_handoffs/. Also finds past handoffs by time. Use when the user says "handoff", "write a handoff", "brain handoff" or "save this session", when a session starts with no handoff, when a box under Next up is done, before a session with lasting facts ends, and when the user asks what was done or decided at a time ("yesterday evening", "on 12/15").
---

<!-- Agreed 2026-12-12 (setup rethink row 1): plain English, no caveman; no Done, Model or Suggested skills
sections (a ticked box is the done). "True then: check the code before acting." is Matt Pocock's line
(mattpocock/skills, MIT): see ticket-flow/LICENSE-mattpocock-skills.txt.
Redesign M5 (Q15): the home skill brain-handoff is merged in here; one handoff skill for both places. -->

A handoff lives in the second brain, never in a repo, because the brain is the one place the next session and
the dashboard read. Two places, one skill:

| Where the session runs | The handoff |
|---|---|
| In a repo | The project's `handoff.md`, in its brain folder `projects/NAME/` (the repo's `CLAUDE.md` names it). One page per project, edited in place. |
| Outside a repo | One session page in `session_handoffs/`, named by its time, saved with `brain_save.py`. |

Plain, simple English, short lines. Logins and other secrets never go in a handoff.

`<brain_save.py>` below = `python3 "${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py"` (Windows: `python`
and `\` in the path). If `${CLAUDE_SKILL_DIR}` is not filled in with a real folder, use the "Base directory for
this skill" shown above. When it refuses, tell the user its sentence.

## Time

The session start hands a `Now:` line, like `Now: 12/17/2026 22:30 EST`: month/day/year, 24-hour clock, New
York time. Brain stamps use the same clock, so compare them directly. Dated lines in `handoff.md` use
`YYYY-MM-DD`.

## In a repo: the project's handoff.md

### The shape

The dashboard reads these three headings wherever they are; other headings are kept and not read.

```markdown
# NAME: handoff
Written <the time on the Now: line>. True then: check the code before acting.

## Now working on
<one line: where the work stands>

## Next up
- [ ] <a step small enough for one session>
- [ ] <the next step>

## Last update
- YYYY-MM-DD — <what happened>

## Watch out
<gotchas, and what the work needs that is not in the repo: a login, a file on another laptop, a person's answer>
```

- `PENDING` at the start of `## Now working on` = the project waits, with its reason after it.
- The page is missing: write it whole, in this shape. Else edit it in place with the Edit tool, because
  the dashboard writes to it too and a whole rewrite would drop its lines.
- On each write, set the Written line to the time on the latest `Now:` line.

### Ticking a box

When the step of a box is done and proven, change `- [ ]` to `- [x]` and add a dated line under
`## Last update`. A commit of code comes first, the dated line after it, so the notes are never ahead of the code.

### Notes behind

The session start says "Notes behind" when `handoff.md` is older than the repo's newest commit. Then offer the
missing lines: read `git log` since the newest dated line, and show one `- YYYY-MM-DD — <what>` line per piece of
work. Add them after the user's yes. Nothing waits on this: it is an offer.

### Every box ticked

Show the user what is left and the new boxes you would write under `## Next up`. After their yes, tick nothing
more: replace the ticked boxes with the new ones, and add a dated line. The old boxes stay in git history of the
brain, and in `## Last update`. Nothing left to do: say so, and set `## Now working on` to `done` after their yes.

## Outside a repo: a session page

A session page is one page in `session_handoffs/`, named by its time, like `handoff-12-17-2026_2230_EST`.

1. **Gather.** From this session: what was done, every lasting fact (a path, a server, how a tool runs, a fix that
   worked, a decision and its reason), and what is still open. Leave out what the brain already has: read
   `index.md` and the matching pages first.
2. **Show one list** and wait for the user's yes, because the brain keeps only what the user agreed to:
   - `Topic:` a few words.
   - each fact with its page (`new page` or `adds a line`).
   - `Open:` each item left.
3. **Save the facts** with the `ticket-flow:second-brain` skill's Save steps (its script, one `add` per fact).
4. **Save the session page:**

   ```bash
   <brain_save.py> new-page session_handoffs/handoff-NOW "Session handoff <Now stamp>" "<Now stamp>: <topic>" --names "handoff <M/D>"
   <brain_save.py> add session_handoffs/<page name it printed> "<what was done>" --under "Done"
   <brain_save.py> add session_handoffs/<page name> "<fact> (saved in <page>)" --under "Saved"
   <brain_save.py> add session_handoffs/<page name> "Folder: <working folder>" --under "Where"
   ```

   `NOW` in the page name becomes the time.
5. **Open lines go to the To do list**, one per item, because the session start shows that list every time:

   ```bash
   <brain_save.py> todo add "<item>"
   ```

6. **Tell the user** in one line: `Saved: handoff <stamp>, <n> facts, <n> to do, in <pages>`.

## Both places: the brain commit

When the brain folder is a git repo (it holds `.git`), end with a commit of the brain files this handoff changed,
each by name: `git -C <brain> add <file> <file>`, then `git -C <brain> commit -m "handoff <Now stamp>: <topic>"`.
By name, because a plain `git add .` would sweep in pages another session is still writing. Never push.

## Find a handoff by time

1. Turn the user's words into a time range with the `Now:` line ("yesterday evening" on 12/17 = 12/16 17:00 to
   23:59).
2. The brain index lists the session pages under `## session_handoffs`, each with its stamp. Open the pages whose
   stamp falls in the range. For a project, read the dated lines of its `handoff.md`.
3. Answer with what the page says, its stamp and its page. Nothing in the range: say so, and name the nearest
   handoff before and after.
