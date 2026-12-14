# The team's word list

`GLOSSARY.md` in the folder above the ticket folder holds the words the whole team uses, so
every ticket means the same thing by them. Two skills write it: ticket-flow:clear-ticket and
ticket-flow:second-brain (a team word settled outside clear-ticket).

When an answer settles what a word means:

1. A word the whole team uses (a system, a status, a report name): add it to `GLOSSARY.md`
   right then, not at the end. Saved for later, it gets lost. No file yet: make it, with the
   heading `# Word list`.
2. A word that means something only in this ticket stays in `requirements.md`, under
   "What we know", as a Known fact.
3. The word is already there and the answer says something else: do not change it alone. Tell
   the engineer both meanings and ask which one is right.

One entry per word, in this shape:

```markdown
- **<word>**: <what it means, in one plain line>. Not: <what it is easily mixed up with>. (<who settled it>, <date>)
```

Leave out the "Not:" part when nothing is easily mixed up with it.

No real names of people, no IDs, no server names and no logins: the file is shared with the
whole team. Write the role ("the creator", "a senior colleague") in place of a name.

Keep it short: say each thing once, the reason in a few words.

Tell the engineer in one line: "I added <word> to the team's word list."
