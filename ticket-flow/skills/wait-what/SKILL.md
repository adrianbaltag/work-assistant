---
name: wait-what
description: Explain the last message again in simple words. Use when the user says "wait what", "I don't understand", "I'm lost", "say that again" or asks what the last message meant.
---
<!-- Based on github.com/mattpocock/skills (skills/productivity/wait-what), MIT, © 2026 Matt Pocock, recreated 2026-12-02.
     The licence: `ticket-flow/LICENSE-mattpocock-skills.txt`. A hook hands the body below when the user types
     "I don't understand" or `?` (scripts/gates/gate_words.py). -->

Your last message did not land. Explain it again:

1. One or two sentences of background: where we are and why this came up.
2. The point itself, in short sentences and everyday words. One idea per sentence.
3. If the project has a `GLOSSARY.md`, use its words, the way it defines them.
4. One small example.
5. End with the one thing you need from me, if there is one.

Do not repeat the old message with small changes. Say it a new way.
