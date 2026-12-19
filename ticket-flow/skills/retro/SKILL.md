---
name: retro
description: Look back at a coding session and list what to change in Claude's setup so the next session goes better. Use when the user types /retro, asks for a retrospective, or at the end of an implementation session.
---
<!-- Based on github.com/mattpocock/skills (skills/engineering/retro, commit dc4eb4d), MIT: see LICENSE-mattpocock-skills.txt at the plugin's top. -->
<!-- improvement: plain table of what to look for, "where a fix goes", retro_issues/ at work. -->
<!-- 2026-12-14: runs on both laptops and in ticket folders too: one flow everywhere. -->

Review the session, not the code. The goal: fewer mistakes and fewer tokens next time.

## Steps

1. Use `ticket-flow:writing-for-agents` for how to judge skills and CLAUDE.md files.
2. Look back over this session, or the one I name. An older session: read its session log on this laptop
   (the `.jsonl` files in `projects/` inside Claude Code's own folder).
3. Look for these, and keep only what really happened:

| Kind | Ask yourself |
|---|---|
| Finding things | Did it take long to find a file or a fact? Would one pointer line fix it? |
| Automatic checks | Did I make a mistake a test, ruff or a hook could have caught? Is there a check that exists but is not switched on? A repo with no check at all (no pre-commit hook, no test run before a merge) is itself a finding. |
| Review rules | Should the code reviewer get a new rule, or lose one? A fixed pattern gets an automatic check, not a written rule. |
| CLAUDE.md size | Is a rule there that belongs in a skill, a check, or nowhere? |
| Wasted tokens | Was a tool call or a loaded file much bigger than it needed to be? |
| Rules that did nothing | Which lines did not change what I did? |
| Missing information | What did I need and could not see (a log, a doc, a read-only login)? |
| Skills that ran | Did one need a fix that is forever? Run `python3 "${CLAUDE_SKILL_DIR}/scripts/skill_runs.py" report`. |

4. Show me the list, worst first. For each: what happened, the change you suggest, and where it goes
   (the next table).
5. Change nothing yourself. Wait for my pick.

## Where a fix goes

| The finding is about | The fix goes in |
|---|---|
| About me | the global `CLAUDE.md` |
| One project | that project's `CLAUDE.md` |
| A lasting fact | the second brain, with the `ticket-flow:second-brain` skill |
| A word | `GLOSSARY.md`: the one at the top of the work folder, or a repo's own outside it |
| Something a script can check | a test, a ruff rule or a hook |
| The plugin | Mac: built in the plugin. Work: one line in `retro_issues/` (below) |
| A line that did nothing | delete it |

## A plugin finding at work

Which laptop: the `machine=` line in `settings.ini` of the Work Assistant folder (the folder whose
`brain_folder=` names the second brain). `machine=work`, or no `machine=` line, is the work laptop.

At work the plugin is never changed: it is fixed on the Mac and pulled. So after my pick, the picked plugin
findings go into the second brain, one file per retro:

1. Make the file:
   `python3 "${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py" new-page retro_issues/retro-NOW "Retro of <the project>" "<one line: what the session was>"`
   The script turns `NOW` into the time stamp. Its `Saved:` line names the file.
2. One command per finding, with the file from step 1:
   `python3 "${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py" add retro_issues/<that file> "open | <the finding>"`
   The script stamps the line: `- 12/14/2026 14:32 EST | open | <the finding>`.
3. Tell me the file name, and to take a screenshot of it for the Mac.

Never type a time stamp yourself: the script makes every one.

## Skill fixes

`skill_runs.py` (in `scripts/` here) keeps each skill run. Nothing logs a run by itself any more, so when the user
corrects a skill's work, log the run first: `log <skill> --session manual --project <working folder>`.

- The user corrects a skill's work: `note <skill> "<what was corrected>"` right away. No correction: `clean <skill>`.
- After a note, ask "one-time, or every time?" and record `answer <skill> one-time|every-time`.
- Every time: show the one line for that skill and where it goes. After the user's OK, add it with a dated
  comment beside it, like `<!-- 2026-12-14 fix: the time stamp was missing -->`, then `fixed <skill> "<the line>"`.
- A fix is one line and keeps every safety rule, deny rule and guard. A bigger fix is a normal retro finding.
