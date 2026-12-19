# A library or tool new to this ticket

A plan built on what Claude remembers about a library can name a function that changed or never
existed. One short note from the official docs fixes that, and later tickets can reuse it.

1. **The version.** Find the version the ticket will use: `python -m pip show <name>` (the
   `Version:` line), run in the ticket's Python. Not installed yet: ask the engineer which
   version they will install.
2. **A note is there.** Look for `libraries/<name>.md` in the engineer's second brain
   (its path is in the session-start message). It names the same version as step 1: use it, and skip the
   rest. Another version, or no note: go on.
3. **Ask first.** One message: "<name> <version> is new to this ticket. A background agent can
   read its official docs and write a short note for your second brain: extra tokens. OK?"
4. **Yes.** Start a background agent with the Agent tool. Tell it the name, the version, what
   the plan needs from the library, and these rules: first-hand docs only (the official site,
   the project's own repo), never blogs or memory; a link next to each fact; the note is
   under one page. It writes the brain only through `brain_save.py` (`<brain_save.py>` = the full path of
   `${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py`; Windows: `python`), never with the Write or Edit tool:
   - A new note: `python3 "<brain_save.py>" new-page libraries/<name> "<name>" "<what it is for>"` makes the
     page and its index line (a page name takes only letters, digits, `_` and `-`: `ruamel.yaml` ->
     `ruamel-yaml`).
   - Then one `python3 "<brain_save.py>" add libraries/<name> "<line>" --under "<section>"` per line;
     the script dates each one and keeps each section's lines together. The page it makes:

     ```markdown
     # <name>

     ## Answer
     - <date>: Version <version>, read for <TICKET-KEY>
     - <date>: <what the plan needs, in one plain line>

     ## Key facts
     - <date>: <fact> (<link>)

     ## Gotchas
     - <date>: <what trips people up> (<link>)

     ## Not confirmed
     - <date>: <what the docs did not say>
     ```

   - A note for another version is there: it is never written over: a new dated block for this
     version. Add the new `Version` line under Answer, then each fact that changed with `add ... --under "<section>" --replaces "<old line>"`
     (the old line stays, marked `(replaced <date>)`), and each new fact with `add ... --under`. The page keeps its one line in `index.md`.

   Keep it short: say each thing once, the reason in a few words. No real names, IDs, server
   names or logins in it: a note may be shared. Plan with the note's facts once it is back.
   No note comes back (no web access, an error): tell the engineer in one line that the docs
   could not be read, then go on as for a no.
5. **No.** The plan goes on. Every fact about the library in `plan.md` gets `(unchecked)` after
   it, so the build session tries it before it relies on it.
