# New folders

A folder is only as useful as its `Holds:` line, because Claude picks a folder by that line alone.
Every rule in `SKILL.md` still holds: every write goes through `brain_save.py`.

## When

- **The user asks for one** ("add a category for queues"): make it in the same turn.
- **A subfolder, made by Claude:** when the map says a folder is over 20 pages, or when 3 or more
  pages in one folder share a topic the user names (routers, a client, a project). Make it, `move`
  those pages into it, and tell the user in one line. It needs no yes, because `move` loses nothing
  and keeps the history.
- **A new top-level folder:** when no `Holds:` line fits. Ask the user's yes first, because the top
  level is the map every session reads.

## How

- **The name:** lowercase, the plain noun the user would say for what it holds (`routers`,
  `vendors`, `switches`), `_` or `-` between words. A specific name tells Claude what is inside.
- **The `Holds:` line:** what goes in, in a few words. When a near folder could hold it too, say
  which goes where: `router configs and quirks; switches go in network/switches.` A page saved that
  the line does not cover: fix the line with `holds`.
- **Depth:** at most 3 folders, because a deep path is hard to find. The script refuses deeper ones.

Done: the folder is in the map with a `Holds:` line, its pages are moved in, and the index check
after the save lists nothing.

```bash
... new-category queues "message queues: names, what reads them, who owns them."
... new-category utils/network "network tools, one page each; laptop setup stays in utils."
... move utils/ping-sweep utils/network
```
