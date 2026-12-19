---
name: domain-modeling
description: Build and sharpen a project's domain model. Use when discussing codebase terminology, writing or editing a GLOSSARY.md, or recording or editing a decision record.
---
<!-- Based on github.com/mattpocock/skills (skills/engineering/domain-modeling, commit dc4eb4d), MIT: see ticket-flow/LICENSE-mattpocock-skills.txt. Ours: decision records named so, in the brain (redesign M5: GLOSSARY.md at the top of the brain, decisions/ in the project's brain folder), the line on where the glossary is, the line on names, the link to at-new-decision.md. -->

# Domain Modeling

Actively build and sharpen the project's domain model as you design. This is the *active* discipline: challenging terms, inventing edge-case scenarios, and writing the glossary and decisions down the moment they crystallise. (Merely *reading* `GLOSSARY.md` for vocabulary is not this skill: that's a one-line habit any skill can do. This skill is for when you're changing the model, not just consuming it.)

## File structure

The notes live in the second brain (its path is in the session-start message), not in the repo, because the
brain is the one home of every note:

```
_2nd_brain/
├── GLOSSARY.md                         ← the one word list, for every project
└── projects/
    └── NAME/                           ← the project's brain folder, named in the repo's CLAUDE.md
        └── decisions/
            ├── 0001-csv-not-database.md
            └── 0002-postgres-for-write-model.md
```

`GLOSSARY.md` sits at the top of the brain, for every project. Decision records go in the project's brain
folder, `decisions/`. Create files lazily: only when you have something to write. If no `GLOSSARY.md` exists,
create one when the first term is resolved. If no `decisions/` exists, create it when the first decision
record is needed. Both are project pages, written with the Write and Edit tools. When a new record lands,
read `at-new-decision.md`, next to this file.

## During the session

### Challenge against the glossary

When the user uses a term that conflicts with the existing language in `GLOSSARY.md`, call it out immediately. "Your glossary defines 'cancellation' as X, but you seem to mean Y. Which is it?"

### Sharpen fuzzy language

When the user uses vague or overloaded terms, propose a precise canonical term. "You're saying 'account': do you mean the Customer or the User? Those are different things."

### Discuss concrete scenarios

When domain relationships are being discussed, stress-test them with specific scenarios. Invent scenarios that probe edge cases and force the user to be precise about the boundaries between concepts.

### Cross-reference with code

When the user states how something works, check whether the code agrees. If you find a contradiction, surface it: "Your code cancels entire Orders, but you just said partial cancellation is possible. Which is right?"

### Update GLOSSARY.md inline

When a term is resolved, update `GLOSSARY.md` right there. Don't batch these up: capture them as they happen. Use the format in [GLOSSARY-FORMAT.md](./GLOSSARY-FORMAT.md).

`GLOSSARY.md` should be totally devoid of implementation details. Do not treat `GLOSSARY.md` as a spec, a scratch pad, or a repository for implementation decisions. It is a glossary and nothing else.

Never put people's names or IDs in the glossary.

### Offer decision records sparingly

Only offer to create a decision record when all three are true:

1. **Hard to reverse**: the cost of changing your mind later is meaningful
2. **Surprising without context**: a future reader will wonder "why did they do it this way?"
3. **The result of a real trade-off**: there were genuine alternatives and you picked one for specific reasons

If any of the three is missing, skip the decision record. Use the format in [DECISION-FORMAT.md](./DECISION-FORMAT.md).
