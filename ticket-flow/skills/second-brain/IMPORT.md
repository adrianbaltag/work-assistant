# Bringing in an old notes folder

The user names a folder of older notes (an old notes repo, a docs folder) to bring into the
second brain. Every rule in `SKILL.md` still holds: no secret, dated lines, files only by the
Write and Edit tools, one index line per page.

**Never delete or change the old folder.** Only read it. The user deletes it later, if they want.

## Steps

1. **Read every file** in the folder, subfolders too. Notes are text files (`.md`, `.txt`);
   code is scripts (`.py`, `.ps1`, `.sh`, `.sql` and the like). Other files (images, Office
   files) are not read: they go on the list as "not read". More than 30 notes: say how many and
   ask whether to go through them in parts (each note read costs tokens).
   Done: you have read each note and code file once.
2. **Show ONE list**, one line per file, then wait for the user's yes:

   ```text
   servers.md      -> servers/report-server.md (new page), paths/config-files.md (adds a line)
   setup-steps.txt -> utils/laptop-setup.md (new page)
   sync_files.py   -> utils/sync-files.md (a note: what it does, where the file is)
   ticket-41.md    -> skipped: about one old ticket only
   db.md           -> servers/db1.md; a password left out, only the steps saved
   misc.md         -> not understood: no lasting fact found
   logo.png        -> not read
   ```

   The user asks for changes: show the changed lines and wait for the yes again.
3. **Write. Notes move, code stays.**
   - A note: its lasting facts go into the pages, by steps 3 to 5 of Save in `SKILL.md`. The date
     on each line is the date in the note, or else the file's last-changed date, plus where it
     came from: `- 2025-03-02 (old notes, servers.md): "the config files are in folder X".`
   - A code file is not moved or copied. It gets a page under `utils/`: what it does, where the
     file is (its full path), how it is run.
4. **The index.** Fix every problem the hook reports after the writes.
5. **Files that still point at the old folder.** Search for the old folder's path (both `\` and
   `/`). Search only these, in the `.claude` folder in the user's home folder and in the work
   folder (its `CLAUDE.md` and its `.claude` folder): the rules files (`CLAUDE.md`, `rules`), the
   skills (`skills`) and the permission lines (`settings.json`, `settings.local.json`). Never search
   the session transcripts, history or plugin caches there: they always name the old folder.
   Show the list, file and line, and ask before changing any. Nothing found: say so.
6. **Tell the user** in one line:
   `Saved: <n> pages from <folder>; <n> not understood; the old folder is unchanged.`
