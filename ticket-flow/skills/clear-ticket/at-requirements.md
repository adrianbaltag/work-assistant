# Before you write requirements.md

Write `requirements.md` in the project folder with this layout. Keep the Status line and the
`##` headings exactly in this form: other tools read them, and a hook refuses a
`requirements.md` without them. A risky job (Step 3): `RISKY: <what it changes>` is the first
line of the file, above the title.

```markdown
# <TICKET-KEY> — requirements

**Status:** WAITING FOR CREATOR (since YYYY-MM-DD)

## What the ticket says
<the ticket in one or two plain sentences>

## What exists today
<what is already there, or "Nothing yet">

## What we know
- [Known] <fact> (<source>, <date>)
- [Guess] <fact>
- [Unknown] <what nobody knows>

## Questions for the creator (<name>)
1. <question>

## Questions for a senior colleague
1. <question>

## Assumed unless someone says no
- <what we assume> (for <name>)

## Answers so far
<empty until a reply is pasted>
```
