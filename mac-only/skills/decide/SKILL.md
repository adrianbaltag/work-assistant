---
name: decide
description: A big decision, weighed by three helper agents in turn (options, contrarian, verdict) and saved as a decision note after the user's yes. Use when the user types /decide.
disable-model-invocation: true
---
<!-- Ours (brief 1.7, 2026-12-09). Mac only: about 3x the tokens of a normal chat. Starts only when he types /decide. -->

The script is `python3 "${CLAUDE_SKILL_DIR}/scripts/decide.py"`. It keeps the draft and refuses a note with a
section missing, or a verdict before the contrarian.

## Steps

1. **The question.** A grilling happened earlier in this chat: use its answers and ask only what is still
   missing. Else ask one question at a time until you know the choice, what matters to him, and the limits.
   Done when you can say the decision in one line and he agrees with that line.
2. **Start**: `start "<topic>"`. The note goes to the git repo this session runs in (`docs/decisions/`).
   A personal decision (car, laptop: no project): `start "<topic>" --personal`. Its `Started:` line says where.
3. **Options.** Start one helper agent with [agents/options.md](agents/options.md) and the facts from step 1.
   Save its answer: `add options "<answer>"`.
4. **Contrarian.** A fresh helper with [agents/contrarian.md](agents/contrarian.md), the facts and the options.
   Save: `add contrarian "<answer>"`.
5. **Verdict.** A fresh helper with [agents/verdict.md](agents/verdict.md), the facts, the options and the
   contrarian points. Save: `add verdict "<answer>"`.
6. **His yes.** Show him the verdict word for word and ask: this pick, or another? His answer is the choice.
   Save `add choice`, `add why` and `add turned-down` in his words.
7. **Save**: `save`, only after his yes in step 6. Tell him the file the `Saved:` line names.

Past decisions: `list` (add `--project <repo top folder>` for a repo's too).
