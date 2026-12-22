---
name: clear-ticket
description: Turns a vague ticket into a clear problem that the ticket creator has confirmed. Use at the start of any ticket or new project, whenever the user pastes a ticket, says a ticket is unclear, or asks "what does this ticket want", and when the user pastes or reports a reply from the creator or a senior colleague. Use it before any plan, milestone or code. Sets up the ticket folder and writes requirements.md; no plan, no code.
argument-hint: <ticket text, or the creator's reply>
---

<!-- Adapted from obra/superpowers (MIT, © 2025 Jesse Vincent). The licence: `ticket-flow/LICENSE-superpowers.txt`. -->

# Clear ticket

Tickets are usually vague. A plan built on a guess gets built twice. This skill gets from
"I am not sure what this ticket wants" to "the creator read the real issue and said yes".

The engineer does not need to understand the ticket to start. Their gaps are useful: every gap
goes to the person who can close it.

## Rules for the whole skill

- **The chat was summarised since you read this skill? Read this whole file again** before you go on.
  Why: after a summary only the first part of a long skill comes back, and nothing says the rest is gone.
- Talk in plain, simple words. No jargon. If a technical word is needed, explain it once.
- Ask ONE question per message, then wait, unless a step says ONE message (Step 0 for an
  older ticket, Step 4 for the grill: team defaults and your own checks). A wall of
  questions gets skimmed, and skimmed answers are guesses.
- No plan, no milestones, no code, no pseudo-code here. Those come after the creator's yes, in
  the next skill. Planning early hides the open questions behind work that looks like progress.
  So until the yes, only notes (the brain folder's pages, charts in `docs/diagrams/`, look-up `.sql` in
  `queries/`) can be written.
- **Where the notes are.** The repo holds code only. `requirements.md`, `plan.md`, `handoff.md` and
  `review-notes.md` are pages in the project's brain folder, `projects/<TICKET-KEY>/`, the one the
  repo's `CLAUDE.md` names. Edit them in place there. Why: the dashboard reads the brain, and each
  fact has one home.
- Never fill a gap yourself. If nobody in the chat knows, it is a question for someone.
- Never answer for the engineer. Their own answer, even "I don't know", is what you need.
- Made-up names and data only in examples.
- **This plugin decides the steps in a ticket folder:** plan, review, tick, commit, close. The
  engineer's own rules, skills and agents for planning, reviewing, debugging, committing or closing work
  stay quiet here: do not run them on top of these steps. Their rules for HOW code is written
  (logging, code checks such as ruff, style) still count.

## The three labels

Every fact about the ticket carries one label. Use the same three words everywhere.

| Label | Meaning |
|---|---|
| **Known** | Written in the ticket or the code, or said by the creator or a senior. Carries its source and date. |
| **Guess** | Someone thinks so, but nobody confirmed it. |
| **Unknown** | Nobody here knows. |

A Guess is as open as an Unknown. Neither is settled until someone who knows has seen it: as
a real question, or on a list of things we assume out loud (Step 4).

## Step 0: where are we?

This skill usually runs over several sessions, because the creator takes time to answer. So
first read `requirements.md` in the project's brain folder, if there is one, and pick up from its
Status line:

| What you find | Go to |
|---|---|
| The engineer says the ticket is done (dropped, or done another way) | Stop. It can close at any stage: the next step is `ticket-flow:build-milestone`, "Closing the ticket". |
| `requirements.md` has a `## Closed` section | Check this first, and look at the newest of `## Closed` and `## Reopened`: if `## Reopened` is lower in the file, the ticket is open again, so take the next row that fits. Else the ticket is closed. Say so. If the engineer says something broke or needs a small change ("reopen: <what broke>"), the next step is `ticket-flow:plan-milestones`, "Reopening the ticket". A new wish is a new ticket with its own folder: the engineer makes it (the dashboard's **+ New project** does it), and this skill starts there. Else stop. Reading the ticket and answering questions about it is always fine: only writing is limited. |
| No `requirements.md`, or it holds only empty template text | Step 1 |
| `**Status:** WAITING FOR CREATOR` and a `## The contract for version 1` section | Step 8 (the real issue went out: ask for the creator's answer to it) |
| `**Status:** WAITING FOR CREATOR` | Step 6 (ask for the creator's reply) |
| `**Status:** CONFIRMED BY CREATOR` | This skill is done. Say so, and say the next step is planning the milestones, in a new session (or `/clear`). |
| Real content but no Status line (a ticket started before this skill) | Ask once, in ONE message, and wait for one answer: 1. "Did the creator confirm what this ticket is about?" 2. "Did they add any "but" or extra wish?" 3. "What is the creator's name?" If the file also has milestone lines and no `Plan approved by` line, the same message asks 4. "Do you approve these milestones as the plan?", with the price said before it (the price, and what to do with that answer: `ticket-flow:plan-milestones`, Step 0). If the answer leaves a question out (often the "but", or the name), ask that one again, once, before anything is written in the file: the proof says only what the engineer answered. Still not answered after that: write nothing in the file, say which answer is missing, and stop there. Yes and no "but": every question is answered by now, so do not ask any of them a second time (Step 8's "but" question is asked), add the CONFIRMED Status line and the proof (Step 8: `Told by <engineer>:`, the creator's name, and the `Asked about a "but":` line with their answer), and change nothing else in the file. A "but": not a yes, see the table in Step 8. No: go to Step 1. With a "but" or a no, the answer to question 4 does not count: no `Plan approved by` line is written, and the milestones stay a draft until the creator's yes. A reply the creator sends later is a new reply: Step 8 asks its "but" question again, for that reply. What the file says counts as the engineer's notes: keep it, and add the new sections around it. |

Then set up the folder: run the starter script ("Starter files", end of this skill). It makes
what is missing: in the repo `CLAUDE.md` (with the line that names the brain folder),
`.gitignore` and the empty folders `script/`, `queries/` and `data/`; in the brain the project's
folder `projects/<TICKET-KEY>/` with `overview.md`, `handoff.md` (the dashboard card is filled
from them) and the empty folders `meetings/` and `drafts/` ("Folder layout"). It never overwrites a file, and it makes no folders when code already sits in the top
folder: that is an old ticket, and `ticket-flow:plan-milestones` offers to tidy it ("Tidy an old ticket").
A ticket pasted in chat then goes into the brain folder's `requirements.md` (Step 1, item 1).
A folder that still holds an old handoff, from before the brain, gets no starter `handoff.md`:
the script's line names the notes move that makes it from the old one. Give that line to the
engineer and write no `handoff.md` by hand, because the move never writes over a page that is there.
One line to the engineer is enough: "I set up the folder.", plus any line the script printed
about the second brain.

## Step 1: read before you ask

1. The ticket. If the user pasted it and `requirements.md` has no pasted part yet, add it as
   the last part of `requirements.md`, in the layout of `at-requirements.md`, next to this file (everything else you write in
   `requirements.md` goes above it). Keep the `##` heading exactly as it is, wherever the ticket
   came from: the dashboard card takes its Goal from the text under it. Leave `Created by:`
   empty if the ticket does not name its creator.

   ```markdown
   ## The ticket, as pasted (never change)
   Created by: <name>

   <the pasted text, unchanged>
   ```

   No ticket key in the text: ask for it, never invent one. A pasted part that is already
   there is never rewritten. An older folder may still have `ticket.md`: read it the same way.
   If this is the engineer's own idea and there is no ticket, see "No ticket" at the end.
2. What exists today. Look for scripts or notes in the folder that already do part of the job.
   If there are any, tell the engineer in a few plain sentences what they do now. People often
   ask for something that half exists.
3. `MY_DEFAULTS.md`, if the project folder or the folder above it has one. It holds what is
   usually true for this engineer's team. Use a line from it only where the ticket is silent,
   and label it **Guess (team default)**. Step 4 checks all of them with the engineer in one
   message. No such file, or it cannot be read: carry on and do not mention it. The file is
   optional.
4. `GLOSSARY.md` at the top of the second brain, if there is one (session start names it on its
   `Team words:` line): the team's word list. Use its
   words, and a fog word it already settles is not asked again.

Then say you have read it, and that four questions come first, one at a time, and that
"I don't know" is a good answer.

## Step 2: the engineer goes first

Ask these four, in this order, one per message. Do not give your own view yet, and do not hint.
Give each answer a label.

1. **The pain.** Who is hurting, and what do they do by hand today?
2. **The fog words.** Which words in the ticket could mean two things?
3. **The stakes.** What happens if nobody does this for two weeks?
4. **The smallest first version.** What is the least we can build that proves the idea?

Why the engineer goes first: they own the ticket. If you answer first they will agree with
you, and what they did not know stays hidden. What they cannot answer is exactly what the
creator must be asked.

## Step 3: add what was missed

Now give your own reading, next to theirs. Go through the three checks below. The goals are
fixed. The questions are yours to write so they fit this ticket. If a check does not fit, skip
it and say which one and why, in one line.

**Check 1, clear the fog.** Goal: no word in the ticket can mean two things.
Things that are often foggy: what starts the job and when; where the true data lives; how one
record is matched to another; what is in and what is out; what comes out at the end and who
gets it.

**Check 2, set the fence.** Goal: everyone agrees what the work touches and what it leaves alone.
Does it only read, or does it change things? Does it run once, on a schedule, or when someone
starts it? Does it cover old records too, or only new ones from now on?

**Check 3, try to break it.** Goal: know what should happen when things go wrong.
What if it runs twice? What if there are far more records than expected? What if the source is
down? What if the data is wrong or half empty?

**Risky work.** If the job would change, delete, close or send anything in a live system, say
so plainly, and note the line `RISKY: <what it changes>`: Step 5 writes it as the first line of
`requirements.md`, when that file is first written. The first version is then a dry run: it lists what it would do and changes nothing. Add two questions:
how do we undo a change, and who must approve it. This rule is only for risky work. A job that
only reads does not need a dry run.

Give each new point a label, the same way as the engineer's answers.

## Step 4: every Guess and Unknown goes to someone who knows

Sort them by who can answer:

- **The creator**: what they want, why, what counts as done, what is in and out.
- **A senior colleague**: how things work here. Where it runs, which login, who gets told when
  it fails.
- **The engineer**: what they can decide or look up themselves.

For the creator and the senior colleague there are two kinds. People answer three questions
and skim fifteen, so ask only what must be asked:

- **A real question**: a wrong guess here does harm or changes what is built. Wrong data
  changed, sent or deleted, the wrong person told, a different script built. Anything a risky
  job would change is always a real question.
- **An assumption**: a wrong guess is cheap to put right later (a column name, a file name,
  the wording of a mail). These go in one list under the line
  "I will assume these unless you say no:".

An Unknown with no sensible guess has nothing to assume: it is a real question.

**The grill.** Then grill the engineer with the `ticket-flow:grilling` skill. Write your
questions from the ticket and their four answers. The team defaults you used and your checks
from Step 3 go in ONE numbered message, each with your recommended answer and a one-line
reason: "1. Team default: it runs every morning at 6. Same here?" A "yes" takes them all; they
can also answer by number ("2: no, it runs at night"). Answers that open new questions are the
next round, asked the same way, until nothing is open. A team default the engineer leaves alone
becomes **Known** `(team default, <date>)`. Why one message here: these are quick checks of your
recommendations, not open questions like Step 2.

- A fact the code or the second brain holds: look it up and give it a label with its source.
  Ask nobody for it.
- What only the creator knows gets no recommended answer: it goes to the creator's message.
  A recommended answer there would be a guess.

Write the creator's message, ready to paste. It is the first of two messages to the creator:
the questions now, the contract (Step 7) only after the answers. A question fills a gap; the
contract is never written on guesses.

- the real questions first: numbered, the most blocking first
- plain words, and each one answerable in one line
- a Guess is asked as a check: "Is it right that ...?"
- then the assumptions, under "I will assume these unless you say no:", with letters
  (a, b, c), so the creator can answer "b is wrong"
- more than about seven real questions: suggest a 15-minute call instead and give the list as the agenda
- under the questions: "I don't know" is a fine answer.
- last line: "Anything we did not ask?"

For the senior colleague, the same, shorter, with one context paragraph on top: the ticket and
what it is for, in two or three plain sentences. They did not read the ticket; the creator
wrote it. The same "I don't know" is a fine answer line and the same "Anything we did not ask?"
last line.

Check before you go on: every Guess and every Unknown is a real question or on an assume list.
Nothing is left out because it seemed small.

## Step 5: write it down, then wait

Write `requirements.md` in the project's brain folder. Its layout: `at-requirements.md`, next to
this file: read it before the first `requirements.md` edit. A risky job (Step 3):
`RISKY: <what it changes>` is the first line of the file, above the title.

In `handoff.md`, set `## Now working on` to one line that starts like this, so the
dashboard card shows the ticket as waiting, and for what:

`PENDING (creator, YYYY-MM-DD): waiting for <name> to answer <N> questions.`

<N> counts the real questions only: an assumption needs no answer.
Keep that line true as things move, so the card always says where the ticket stands:
`... to answer <N> more questions.` after a partial reply, and `... to confirm the real issue.`
in Step 7.

Save each message in the brain folder's `drafts/` (`drafts/YYYY-MM-DD-questions-<who>.md`) and show it in chat,
ready to copy. Then stop. Tell the engineer to send them and to
come back with the reply. No other work on this ticket happens while it waits.

## Step 6: the creator replies

Ask the engineer what the creator answered. How they bring it is their call:

- **A long or complex answer:** paste it as it is. That is quicker than retelling it, and
  nothing gets lost.
- **A short or simple answer:** they can say it in their own words.

Never insist on a paste, and never ask for a written recap of a call.

With the answer:

1. Match each answer to its question. Replies are often rough ("2: close, never delete").
2. Change the label to **Known** and add who said it, how it reached you, and the date. Only
   two labels say how: `(Maria, pasted from Slack, 2026-11-15)` for pasted words,
   `(Maria, told by Sam, 2026-11-15)` when the engineer retold it. Copy the answer into
   "Answers so far". Use quote marks only for pasted words.
3. An assumption they left alone in their reply becomes
   `[Known] <fact> (assumed, <name> did not object, <date>)`. One they correct is an answer
   like any other. No reply yet means nothing was left alone: it stays a Guess.
4. Look for anything new: a new rule, a new wish, a "you missed X". New things open new
   questions. Add them and go back to Step 4.
5. An answer you cannot read clearly stays open. Ask again, do not guess what they meant.
6. An answer settles what a word the whole team uses means: run `ticket-flow:domain-modeling`
   to save it in the glossary. A word that means something only in this ticket stays in
   `requirements.md`, under "What we know", as a Known fact.

Replies from a senior colleague are handled the same way.

Repeat until no creator question is open. Senior questions still open at that point do not
block the creator: list them under `## Still open for the plan`. The plan deals with them
first.

## Step 7: say the real issue back

When nothing for the creator is open, write three things and add them to `requirements.md`:

```markdown
## The real issue
<two to four plain sentences: who has the problem, what it costs them today, what they want instead>

## The fence
- **Version 1:** <the smallest first version>
- **Later:** <what waits>
- **Not included:** <what this work never touches>

## The contract for version 1
- **Given** <the starting situation>
- **When** <what happens or runs>
- **Then** <what must be true afterwards, something a person or a test can check>
- **And** <what happens when it goes wrong>
```

Use more than one Given / When / Then block if version 1 does more than one thing.
Whatever was assumed and shapes version 1 must show in these three parts, in plain words: the
creator's yes then covers it too.

This is the second message to the creator. Give the engineer a message to paste that holds
these three parts and ends with:
"Is this right? Reply yes, or tell me what is wrong." The Status stays WAITING FOR CREATOR,
and the PENDING line in `handoff.md` now says `waiting for <name> to confirm the real issue.`

## Step 8: is it a real yes?

The engineer brings the creator's reply, pasted or in their own words (their call, as in
Step 6). Read it strictly.

If it was not pasted, ask one short question before you accept a yes: "Did they add any 'but'
or any extra wish?" A retold yes often drops the "but". Then wait. The file can say there was
no "but" only when you asked and the engineer answered. The engineer's own idea (see
"No ticket"): skip this question. Nobody retold the yes: they say it themselves, in this chat.

| The creator says | What it is | What to do |
|---|---|---|
| "Yes", "Approved", "Correct, go ahead" | A real yes | Save it (below). |
| "Looks good, but can it also ..." | Not a yes. It asks for something new. | Two ways out: add it to the contract and send it again, or the creator agrees in writing that it waits for a later version. The creator picks, not the engineer: write a short message that asks them which. |
| "You missed X" / "No, it's about Y" | Not a yes | Back to Step 4 with the new facts. |
| A thumbs-up from someone else, or "I think she's fine with it" | Not the creator's answer. Nobody has it yet. | Ask the engineer to get the creator's own answer. |
| Nothing yet | Still waiting | Stay in WAITING. |

There is no way around this step. If the engineer asks to go ahead on guesses or to skip the
confirmation, say no kindly and say why: the yes is the only proof that the work solves the
creator's problem, and one message costs less than building the wrong thing. Then help with
what does move things: a shorter message, a call, or a reminder to the creator.

If the creator is gone or cannot be reached for long, ask the engineer who owns the ticket
now. That person takes the creator's place, and their name goes in the file.

On a real yes:

1. In `requirements.md`, change the Status line and add the proof:

   ```markdown
   **Status:** CONFIRMED BY CREATOR (YYYY-MM-DD)

   ## The creator's yes
   Pasted:
   > <their exact words>
   (<name>, <where: Slack, Jira comment, email, call>, <date>)
   ```

   Write `CONFIRMED BY CREATOR` only with one of the three proof shapes under
   `## The creator's yes`: `Pasted:` with the quote and the `(<name>, <where>, <date>)` line,
   `Told by <engineer>:`, or `Said in this chat:` (see "No ticket").
   No paste: in place of the first two lines write `Told by <engineer>: <what the creator said>`.
   `Pasted:` and `Told by <engineer>:` are the only two labels for a reply the engineer
   brings (their own idea: see "No ticket"), and the proof says only what really happened.
   Never write that something was checked or ruled out ("confirmed, no but") unless you asked
   it in this chat and the engineer answered. Then add their answer as a line of its own:
   `Asked about a "but": <the engineer's answer>`.

2. In `handoff.md`: remove the PENDING line, write
   `Plan the milestones` under `## Now working on`, and add under `## Last update`:
   `YYYY-MM-DD — real issue confirmed by <name>`.
3. Tell the engineer: this part is done, and planning the milestones starts in a new session (or `/clear`).
   Then stop. Do not start the plan here.

## No ticket (the engineer's own idea)

The engineer is the creator. Run the same steps: they still answer the four questions, and the
three checks still apply. In Step 8 they confirm the real issue themselves, in this chat.
Nobody pasted or retold a reply, so neither `Pasted:` nor `Told by <engineer>:` is true here.
In place of those lines write `Said in this chat: <the engineer's own words>`, and under it
`(own project, <name>, <date>)`.

## Starter files

Step 0 runs this one command, with the ticket folder and its key (no key in the ticket: ask for
it, never invent one):

```bash
python3 "${CLAUDE_SKILL_DIR}/../../scripts/run_ticket_start.py" "<ticket folder>" --key <TICKET-KEY>
```

Windows: `python "${CLAUDE_SKILL_DIR}\..\..\scripts\run_ticket_start.py" "<ticket folder>" --key <TICKET-KEY>`.
If that path does not open: the script is
`scripts/run_ticket_start.py` two folders up from this skill's base directory. It writes the
repo's `CLAUDE.md` and `.gitignore`, and the brain folder's `overview.md` and `handoff.md`, from
the shapes in `STARTER-FILES.md`, next to this file. Exit 1 = nothing was made: tell the engineer its one sentence, which says what to
do.

## Folder layout

Which folder a file goes in, in the repo and in the brain: read `at-new-folder.md`, next to
this file, when a session starts in a new ticket folder.

## Common mistakes

| Mistake | Do this instead |
|---|---|
| Asking the four questions of Step 2 in one message | One per message |
| Answering a question for the engineer "to save time" | Wait for their answer. "I don't know" is fine. |
| Treating a Guess as settled because it sounds right | It goes to someone who knows: a real question, or the assume list |
| Sending the creator a long list of small questions | Real questions only where a wrong guess does harm or changes what is built. The rest: one assume list. |
| Asking the creator about servers, logins or how to undo a change | Those go to a senior colleague |
| Running every check when one does not fit | Skip it and say which and why |
| Writing a plan, milestones or pseudo-code "while we wait" | Nothing until the creator's yes |
| Taking "looks good, but ..." as a yes | It is a new ask. Settle it first. |
| Insisting on a paste, or on a written recap of a call | Paste or tell is the engineer's call |
| Writing a retold answer as if it were a quote | Say which it was: `Pasted:`, or `Told by <engineer>:` |
| Writing "confirmed, no but" when nobody asked | Only what happened. A check goes in the file only if you asked it and the engineer answered. |
| Asking about team defaults, or your own Step 4 questions, one by one | One grill message that lists them all, a recommended answer on each |
| Sending the creator the contract with the questions | Questions first. The contract goes after the answers (Step 7). |
| Writing starter files by hand | Run the starter script ("Starter files") |
