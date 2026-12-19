---
name: to-questionnaire
description: Turn something the user cannot answer alone into a short question sheet for the one person who can. Use when a question comes up that neither the user nor Claude can answer and someone else must be asked.
---
<!-- Based on github.com/mattpocock/skills (skills/productivity/to-questionnaire, commit dc4eb4d), MIT: see LICENSE-mattpocock-skills.txt at the plugin's top. -->
<!-- improvement: plain words, no real IDs; from his text: a "done when" for each step.
     Redesign M5: the sheet goes to the brain folder's drafts/. -->

Write a question sheet I can send to one person, or fill in with them in a meeting.

Not in a ticket folder run by the ticket-flow plugin: there `clear-ticket` writes the questions.

## Ask me only two things first

1. **Who gets it?** Their role, what they know, how they relate to me.
   Done when you know who gets it and what they know that I do not.
2. **What do I need back?** The exact facts or decisions I cannot settle alone.
   Done when you have the list of facts or decisions I must walk away with.

Do not question me about the subject itself. I am asking because I do not know.

## Then write the sheet

Save it in the second brain, as `drafts/to-questionnaire-<short-topic>.md` in the project's brain folder
(`projects/NAME/`, named in the repo's `CLAUDE.md`), or in the brain's own `drafts/` outside a repo. A draft
lives there and not in the repo, because notes are kept in the brain. Write it with the Write tool, then tell
me the path. Done when the file exists and every item from step 2 has a question.

```md
# <Title>

**Purpose:** why this sheet exists and what decision waits on it.
**From:** <me>  **To:** <them>  **Your answers will be used for:** <where they go>

## Context
One paragraph for someone who was not in the chat.

## How to answer
The deadline and rough effort. "I don't know" is a useful answer.

## <Theme>
### <One question, one idea>
_Why this matters: <one line, only where the question could be misread>_

>

## Anything else?
Anything we did not ask that we should know?
```

- Most important questions first. The person may only answer once.
- Plain, simple English. No real IDs, logins or company addresses.
