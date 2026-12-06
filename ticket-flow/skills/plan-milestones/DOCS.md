# A library or tool new to this ticket

A plan built on what Claude remembers about a library can name a function that changed or never
existed. One short note from the official docs fixes that, and the whole team can reuse it.

1. **The version.** Find the version the ticket will use: `python -m pip show <name>` (the
   `Version:` line), run in the ticket's Python. Not installed yet: ask the engineer which
   version they will install.
2. **A note is there.** Look for `_docs/<name>.md` in the folder above this one (the team's
   shared notes; the `_` keeps it off the dashboard). It names the same version as step 1: use
   it, and skip the rest. Another version, or no note: go on.
3. **Ask first.** One message: "<name> <version> is new to this ticket. A background agent can
   read its official docs and write a short note for the team: extra tokens. OK?"
4. **Yes.** Start a background agent with the Agent tool. Tell it the name, the version, what
   the plan needs from the library, and these rules: first-hand docs only (the official site,
   the project's own repo), never blogs or memory; a link next to each fact; the note is
   under one page. It writes `_docs/<name>.md` in the folder above this one, in this shape:

   ```markdown
   # <name> <version>
   Read: <date>, for <TICKET-KEY>

   ## Answer
   <what the plan needs, in two or three plain lines>

   ## Key facts
   - <fact> (<link>)

   ## Gotchas
   - <what trips people up> (<link>)

   ## Not confirmed
   - <what the docs did not say>
   ```

   Keep it short: say each thing once, the reason in a few words. No real names, IDs, server
   names or logins in it: the whole team reads it. Plan with the note's facts once it is back.
   No note comes back (no web access, an error): tell the engineer in one line that the docs
   could not be read, then go on as for a no.
5. **No.** The plan goes on. Every fact about the library in `PLAN.md` gets `(unchecked)` after
   it, so the build session tries it before it relies on it.
