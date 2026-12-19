"""The one script that writes to the second brain. Claude runs it, never a Write or Edit on a brain file.

    brain_save.py add <category>/<page> "<fact>" [--from-code <path>] [--replaces "<old line>"] [--under "<section>"]
                    (--under: the fact goes last in that `## <section>` of the page, made at the end if missing)
    brain_save.py new-page <category>/<page> "<title>" "<index line>" [--names "a|b"]
                    (a page name with the word NOW, like retro_issues/retro-NOW, gets the time stamp there)
    brain_save.py new-category <name> "<holds>"
                    (a subfolder: <parent>/<name>, like utils/network; at most MAX_DEPTH folders deep; its heading goes
                    right after its parent's block in index.md, so the index reads as a tree)
    brain_save.py move <folder>/<page> <new folder>
                    the page and its index line go to the new folder; the page gets a `moved here from` line;
                    pages that still name the old path are listed (to split a folder that grew too big)
    brain_save.py holds <folder> "<holds>"
                    the folder's Holds: line, said better (Claude picks a folder by that line alone)
    brain_save.py map
                    read only: the folder tree, each folder's Holds: line and page count (where to look, where to save)
    brain_save.py add-name <category>/<page> "<name>"
    brain_save.py remove <category>/<page> "<line>"
    brain_save.py open-item add "<title>"
                    outside a repo, after his yes to "Should I add this to the OPEN ITEMS?": one line in
                    OPEN_ITEMS.md; Claude then writes the handoff file this names (O.I._HANDOFFS/<slug>.md)
    brain_save.py open-item close "<title>"
                    after his yes to "Is <title> finished?", every box ticked: the line leaves OPEN_ITEMS.md,
                    the handoff moves to COMPLETED_HANDOFFS/<slug>-YYYYMMDD-HHMM.md
    brain_save.py story ask <name>
                    project-summary, before he sees the story: checks 1 and 2 (below), then asks his yes to it
    brain_save.py story save <name> "<index line>" [--rewrite]
                    after his yes: the story (.drafts/<name>.md) becomes completed_projects/<name>.md with its index
                    line, and both drafts (<name>.md, <name>.notes.md) are removed. --rewrite: the page is there.
                    It refuses and names the check that failed: (1) both helper checks (summary-checker,
                    summary-reader) stopped in this session after the drafts last changed (helper_checks.py: the
                    hook stamps the session of this command); (2) the story is one
                    plain paragraph: no heading, list, file name or date; (3) both drafts gone after the save.

The brain folder comes only from brain_folder= in the Work Assistant folder's settings.ini. That folder is found
the way the hooks find it (run_hook.find_home), and its second_brain.py does the stamp, the secret check, the
usage log and the index check.

open-item needs his yes, typed by him in this session after the hook asked (his_yes.py). OPEN_ITEMS.md is the one
file whose lines go: it lists only what is open (setup rethink M13).

Each action: refuses any text shaped like a secret, never deletes a line (an old fact is marked
`(replaced <stamp>)`, a taken-back one `(removed <stamp>)`, and stays; a story page is the one page rewritten whole, to match
the code), keeps index.md in step, adds a `saved` line to usage.log, then shows what the
index check finds. A refusal = one sentence on stderr, exit 1, nothing written. Success = one line on stdout, exit 0.
"""
import argparse
import logging
import os
import re
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))     # run_hook.py sits next to this file

import run_hook  # noqa: E402

log = logging.getLogger("brain_save")

LOG_NAME = "brain-save.log"            # in Claude Code's folder, state/ (next to door.py's crash log)
LOG_BYTES = 1_000_000
MAX_DEPTH = 3                          # folders a page may sit under (second_brain.MAX_DEPTH says the same)
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")      # a category or page name: letters, digits, - and _
NOW_WORD = re.compile(r"(?<![A-Za-z0-9])NOW(?![A-Za-z0-9])")   # retro-NOW -> retro-12-14-2026_0912_EST
ISSUES = "retro_issues"                # its lines read `- <stamp> | open | <the finding>` (SH L901-916)
TITLE_MARKS = "[]()|"                  # these would break the index line's shape
UNEXPECTED = ("Nothing was saved: something went wrong while saving ({why}); check you can open the second brain "
              "folder and its files, then try again.")
NOT_FOUND = ("Nothing was saved: ticket-flow cannot find the Work Assistant folder; run check_setup.py in that "
             "folder, then try again.")


class Refusal(Exception):
    """One sentence for the person: what is wrong and what to do. Nothing has been written."""


class Parser(argparse.ArgumentParser):
    """argparse that refuses with one sentence instead of printing its usage text and exiting with 2."""

    def error(self, message):
        log.warning("Brain save refused: the command was not understood (%s)", message)   # argv has no secret: checked first
        raise Refusal(f"Nothing was saved: the command was not understood ({message}); use one of add, new-page, "
                      "new-category, add-name, remove, move, holds, map, open-item or story, as the top of brain_save.py shows.")


def parser():
    top = Parser(prog="brain_save.py", add_help=False)
    actions = top.add_subparsers(dest="action", parser_class=Parser)
    actions.required = True
    add = actions.add_parser("add", add_help=False)
    add.add_argument("page")
    add.add_argument("fact")
    add.add_argument("--from-code", dest="from_code")
    add.add_argument("--replaces")
    add.add_argument("--under")
    new_page = actions.add_parser("new-page", add_help=False)
    new_page.add_argument("page")
    new_page.add_argument("title")
    new_page.add_argument("line")
    new_page.add_argument("--names", default="")
    new_category = actions.add_parser("new-category", add_help=False)
    new_category.add_argument("name")
    new_category.add_argument("holds")
    add_name = actions.add_parser("add-name", add_help=False)
    add_name.add_argument("page")
    add_name.add_argument("name")
    remove = actions.add_parser("remove", add_help=False)
    remove.add_argument("page")
    remove.add_argument("line")
    move = actions.add_parser("move", add_help=False)
    move.add_argument("page")
    move.add_argument("to")
    actions.add_parser("map", add_help=False)
    holds = actions.add_parser("holds", add_help=False)
    holds.add_argument("folder")
    holds.add_argument("holds")
    item = actions.add_parser("open-item", add_help=False)
    item.add_argument("what", choices=("add", "close"))
    item.add_argument("title")
    story = actions.add_parser("story", add_help=False)
    story.add_argument("what", choices=("ask", "save"))
    story.add_argument("name")
    story.add_argument("line", nargs="?")
    story.add_argument("--rewrite", action="store_true")
    return top


# ---------- checks on the words given ----------

def no_secret(sb, *texts):
    for text in texts:
        kind = sb.find_secret(text or "")
        if kind:
            log.warning("Brain save refused: the text holds what looks like %s", kind)
            raise Refusal(f"Nothing was saved: the text looks like it holds {kind}; save where it is kept or who "
                          "to ask, never the secret itself.")


def one_line(text, what):
    if not text.strip() or "\n" in text or "\r" in text:
        log.warning("Brain save refused: %s is empty or more than one line", what)
        raise Refusal(f"Nothing was saved: {what} must be one line with words in it; give it again as one line.")
    return text.strip()


def no_marks(text, what):
    if any(mark in text for mark in TITLE_MARKS):
        log.warning("Brain save refused: %s %r has one of %s", what, text, TITLE_MARKS)
        raise Refusal(f"Nothing was saved: {what} may not hold any of {' '.join(TITLE_MARKS)}; give it without them.")
    return text


def folder_name(text, what="folder"):
    """`utils/network` from `utils/network`, `utils\\network` or `utils/network/`. Refusal otherwise."""
    parts = text.strip().replace("\\", "/").strip("/").split("/")
    if not all(NAME.match(part) for part in parts):
        log.warning("Brain save refused: a %s name is not letters, digits, - and _", what)
        raise Refusal(f"Nothing was saved: {text} is not a {what} name; use letters, digits, - and _ only, with / "
                      "between folders, for example utils/network.")
    if len(parts) > MAX_DEPTH:
        log.warning("Brain save refused: %s is more than %d folders deep", text, MAX_DEPTH)
        raise Refusal(f"Nothing was saved: {text} is more than {MAX_DEPTH} folders deep; a deep path is hard to "
                      "find, so use a folder higher up.")
    return "/".join(parts)


def page_name(text):
    """(folder, page) from `servers/report-server`, `utils/network/router-a.md` or `servers\\report-server`."""
    parts = text.strip().replace("\\", "/").removesuffix(".md").split("/")
    if not 2 <= len(parts) <= MAX_DEPTH + 1 or not all(NAME.match(part) for part in parts):
        log.warning("Brain save refused: a page name is not <folder>/<page>")    # the name itself may hold a secret
        raise Refusal(f"Nothing was saved: {text} is not a page name; write it as <category>/<page>, for example "
                      f"servers/report-server or utils/network/router-a (letters, digits, - and _ only; at most "
                      f"{MAX_DEPTH} folders).")
    return "/".join(parts[:-1]), parts[-1]


# ---------- the brain folder ----------

def find_brain(home, sb, notes):
    """The brain folder named by brain_folder= in home/settings.ini, with a readable index. Refusal otherwise."""
    settings_file = Path(home) / "settings.ini"
    if not settings_file.is_file():
        log.warning("Brain save refused: %s is missing", settings_file)
        raise Refusal(f"Nothing was saved: there is no settings.ini in {home}; copy settings.ini.example to "
                      "settings.ini there and add a brain_folder= line, then try again.")
    try:
        settings = notes.load_settings(settings_file)
    except SystemExit as err:
        log.warning("Brain save refused: %s not read: %s", settings_file, err)
        raise Refusal(f"Nothing was saved: {err}") from None
    folder, why = sb.brain_folder(settings)
    if folder is None:
        log.warning("Brain save refused: %s", why)
        raise Refusal(f"Nothing was saved: {why}")
    if not folder.is_dir():
        log.warning("Brain save refused: brain folder %s is missing", folder)
        raise Refusal(f"Nothing was saved: the second brain folder {folder} is not there yet; start a new Claude "
                      "Code session (it makes the folder), then try again.")
    return folder


def read_index(sb, brain):
    try:
        return sb.read_text(brain), sb.read_index(brain)
    except sb.BrainError as err:
        log.warning("Brain save refused: index of %s not read: %s", brain, err)
        raise Refusal(f"Nothing was saved: {err}") from None


def category_of(index, name):
    """The category's name as index.md spells it, or None."""
    for heading in index["categories"]:
        if heading.casefold() == name.casefold():
            return heading
    return None


def page_line(index, link):
    for category in index["categories"].values():
        for page in category["pages"]:
            if page["link"].casefold() == link.casefold():
                return page
    return None


# ---------- writing: nothing half-written ----------

def can_write(path):
    """Refusal when the file cannot be written (read-only, or locked by another program). Writes nothing."""
    try:
        with open(path, "a", encoding="utf-8"):
            pass
    except OSError as err:
        log.warning("Brain save refused: %s cannot be written: %s", path, err)
        raise Refusal(f"Nothing was saved: {path.name} cannot be written ({err.strerror or err}); close it in "
                      "other programs or make it writable, then try again.") from None


def write_whole(path, text):
    """Write the file whole or not at all: a side file first, then one swap. OSError when it fails."""
    side = path.with_name(path.name + ".saving")
    try:
        with open(side, "w", encoding="utf-8", newline="\n") as file:
            file.write(text)
        os.replace(side, path)
    except OSError:
        try:
            side.unlink()
        except OSError as err:
            log.warning("Brain save side file %s not removed: %s", side, err)
        raise


def write_failed(path, err):
    log.warning("Brain save failed: %s not written: %s", path, err)
    return Refusal(f"Nothing was saved: {path.name} could not be written ({err.strerror or err}); close it in other "
                   "programs or make it writable, then try again.")


def joined(lines):
    return "\n".join(lines) + "\n"


# ---------- the 5 actions: each returns (what was saved, the page for usage.log) ----------

def same_quotes(text):
    """The skill writes a quote inside a fact as ', older lines hold ": both find the same old line."""
    return text.replace('"', "'")


def full_path(text):
    """The code path as a full path: the hook checks that file later, from any folder (milestone 7b)."""
    return str(Path(text).expanduser().resolve())


def page_text(category, name, page, what):
    """The page's lines. Refusal when it is missing or cannot be read."""
    if not page.is_file():
        log.warning("Brain save refused: page %s is missing", page)
        raise Refusal(f"Nothing was saved: {category}/{name}.md is not there; make it first with new-page, then "
                      f"{what}.")
    try:
        return page.read_bytes().decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Brain save refused: %s not read: %s", page, err)
        raise Refusal(f"Nothing was saved: {page.name} could not be read; close it in other programs, or save it "
                      "as UTF-8, then try again.") from None


def old_line(sb, lines, given, category, name, page):
    """The number of the one live line the old line given names (quotes " and ' match). Refusal otherwise."""
    old = same_quotes(one_line(given, "the old line"))
    found = [number for number, line in enumerate(lines)
             if line.startswith("- ") and same_quotes(line.rstrip()) in (old, f"- {old}")]
    if len(found) != 1:
        log.warning("Brain save refused: %d lines in %s match the old line %r", len(found), page, old)
        raise Refusal(f"Nothing was saved: {'no line' if not found else 'more than one line'} in "
                      f"{category}/{name}.md is the old line given; copy the old line whole, exactly as the "
                      "page has it.")
    marked = sb.MARKED.search(lines[found[0]])
    if marked:
        log.warning("Brain save refused: the old line in %s is already %s", page, marked.group(1))
        raise Refusal(f"Nothing was saved: that line in {category}/{name}.md is already marked {marked.group(1)}; "
                      "give a line that is not marked.")
    return found[0]


def save_lines(page, lines):
    can_write(page)
    try:
        write_whole(page, joined(lines))
    except OSError as err:
        raise write_failed(page, err) from None


def section_name(text):
    """A `## <section>` name: one line of words, no # in it. Refusal otherwise."""
    name = one_line(text, "the section name")
    if "#" in name:
        log.warning("Brain save refused: the section name %r holds #", name)
        raise Refusal("Nothing was saved: the section name may not hold #; give the words only, like Key facts.")
    return name


def with_section_line(lines, name, entry):
    """The page's lines with the entry last in its `## name` section; a missing section is made at the end."""
    heading = next((number for number, line in enumerate(lines)
                    if line.strip().casefold() == f"## {name}".casefold()), None)
    if heading is None:
        while lines and not lines[-1].strip():
            lines = lines[:-1]
        return [*lines, "", f"## {name}", entry]
    end = next((number for number in range(heading + 1, len(lines)) if lines[number].startswith("#")), len(lines))
    last = max([heading, *(number for number in range(heading + 1, end) if lines[number].strip())])
    return [*lines[:last + 1], entry, *lines[last + 1:]]


def add(args, sb, brain, now):
    category, name = page_name(args.page)
    no_secret(sb, args.fact, args.from_code, args.replaces)
    fact = one_line(args.fact, "the fact")
    page = brain / category / f"{name}.md"
    lines = page_text(category, name, page, "add the fact")
    when = sb.stamp(now)
    if args.replaces is not None:
        number = old_line(sb, lines, args.replaces, category, name, page)
        lines[number] = f"{lines[number].rstrip()} (replaced {when})"
    source = f", read from the code ({full_path(one_line(args.from_code, 'the code path'))})" if args.from_code else ""
    entry = f"- {when}{source}{' |' if category == ISSUES else ':'} {fact}"
    if args.under is None:
        lines.append(entry)
    else:
        lines = with_section_line(lines, section_name(args.under), entry)
    save_lines(page, lines)
    return f"one fact, in {category}/{name}.md", f"{category}/{name}.md"


def remove(args, sb, brain, now):
    """Mark one line `(removed <stamp>)`: it stays (history), and the session start no longer hands it."""
    category, name = page_name(args.page)
    no_secret(sb, args.line)
    page = brain / category / f"{name}.md"
    lines = page_text(category, name, page, "add facts to it")
    number = old_line(sb, lines, args.line, category, name, page)
    lines[number] = f"{lines[number].rstrip()} (removed {sb.stamp(now)})"
    save_lines(page, lines)
    return f"one line marked removed, in {category}/{name}.md", f"{category}/{name}.md"


def with_index_line(text, index, heading, entry):
    """index.md's lines with the entry added as the last line under its category."""
    lines = text.splitlines()
    start = index["categories"][heading]["line"] - 1
    later = [c["line"] - 1 for c in index["categories"].values() if c["line"] - 1 > start]
    end = min(later) if later else len(lines)
    last = max(number for number in range(start, end) if lines[number].strip())
    lines.insert(last + 1, entry)
    return lines


def new_page(args, sb, brain, now):
    category, name = page_name(args.page)
    name = NOW_WORD.sub(sb.file_stamp(now), name)
    names = [part.strip() for part in args.names.split("|")] if args.names.strip() else []
    no_secret(sb, args.title, args.line, *names)
    title = no_marks(one_line(args.title, "the title"), "the title")
    summary = one_line(args.line, "the index line")
    for each in names:
        no_marks(one_line(each, "each name"), "a name")
    text, index = read_index(sb, brain)
    heading = category_of(index, category)
    if heading is None or not (brain / heading).is_dir():
        log.warning("Brain save refused: category %s is not in %s", category, brain)
        raise Refusal(f"Nothing was saved: there is no category {category}; make it first with new-category, "
                      "or pick a category from index.md.")
    link = f"{heading}/{name}.md"
    page = brain / heading / f"{name}.md"
    if page.exists() or page_line(index, link):
        log.warning("Brain save refused: page %s is already there", link)
        raise Refusal(f"Nothing was saved: {link} is already there; add facts to it with add, or pick another "
                      "page name.")
    index_file = brain / sb.INDEX
    can_write(index_file)
    lines = with_index_line(text, index, heading, f"- [{' | '.join([title, *names])}]({link}): {summary}")
    try:
        with open(page, "x", encoding="utf-8", newline="\n") as file:
            file.write(f"# {title}\n")
    except OSError as err:
        raise write_failed(page, err) from None
    try:
        write_whole(index_file, joined(lines))
    except OSError as err:
        try:
            page.unlink()                       # the page made a moment ago: no index line, so it goes too
        except OSError as gone:
            log.warning("Brain save: new page %s left without its index line: %s", page, gone)
        raise write_failed(index_file, err) from None
    return f"the new page {title}, in {link}", link


def after_parent(text, index, parent):
    """The line number (0-based) just after the parent's block and its subfolders' blocks in index.md."""
    lines = text.splitlines()
    family = [c["line"] - 1 for name, c in index["categories"].items()
              if name.casefold() == parent.casefold() or name.casefold().startswith(parent.casefold() + "/")]
    later = [c["line"] - 1 for c in index["categories"].values() if c["line"] - 1 > max(family)]
    end = min(later) if later else len(lines)
    return max(number for number in range(max(family), end) if lines[number].strip()) + 1


def new_category(args, sb, brain, now):
    no_secret(sb, args.name, args.holds)
    name = folder_name(args.name, "category")
    holds = one_line(args.holds, "the Holds line")
    text, index = read_index(sb, brain)
    if category_of(index, name):
        log.warning("Brain save refused: category %s is already there", name)
        raise Refusal(f"Nothing was saved: the category {category_of(index, name)} is already there; add pages to "
                      "it with new-page.")
    parent = name.rsplit("/", 1)[0] if "/" in name else None
    if parent is not None:
        spelled = category_of(index, parent)
        if spelled is None or not (brain / spelled).is_dir():
            log.warning("Brain save refused: parent %s of %s is not there", parent, name)
            raise Refusal(f"Nothing was saved: there is no folder {parent}; make it first with new-category "
                          f"{parent}, or pick a parent from the map.")
        name = f"{spelled}/{name.rsplit('/', 1)[1]}"       # the parent as index.md spells it
    index_file = brain / sb.INDEX
    can_write(index_file)
    folder = brain / name
    made = not folder.exists()
    try:
        folder.mkdir(exist_ok=True)
    except OSError as err:
        raise write_failed(folder, err) from None
    if parent is None:
        new_text = text.rstrip("\n") + f"\n\n## {name}\nHolds: {holds}\n"
    else:                                          # right after the parent's family: the index reads as a tree
        lines = text.splitlines()
        at = after_parent(text, index, spelled)
        lines[at:at] = ["", f"## {name}", f"Holds: {holds}"]
        new_text = joined(lines)
    try:
        write_whole(index_file, new_text)
    except OSError as err:
        if made:
            try:
                folder.rmdir()                  # the empty folder made a moment ago
            except OSError as gone:
                log.warning("Brain save: new folder %s left without its heading: %s", folder, gone)
        raise write_failed(index_file, err) from None
    return f"the new category {name}, in {sb.INDEX}", f"{name}/"


def add_name(args, sb, brain, now):
    category, name = page_name(args.page)
    no_secret(sb, args.name)
    new = no_marks(one_line(args.name, "the name"), "the name")
    text, index = read_index(sb, brain)
    found = page_line(index, f"{category}/{name}.md")
    if found is None:
        log.warning("Brain save refused: %s/%s.md has no index line", category, name)
        raise Refusal(f"Nothing was saved: {category}/{name}.md has no line in {sb.INDEX}; make the page with "
                      "new-page first.")
    parts = [part.strip() for part in found["title"].split("|")]
    if new.casefold() in (part.casefold() for part in parts):
        log.warning("Brain save refused: %s already has the name %r", found["link"], new)
        raise Refusal(f"Nothing was saved: {found['link']} already has the name {new}; nothing to add.")
    index_file = brain / sb.INDEX
    can_write(index_file)
    lines = text.splitlines()
    lines[found["line"] - 1] = f"- [{' | '.join([*parts, new])}]({found['link']}): {found['summary']}"
    try:
        write_whole(index_file, joined(lines))
    except OSError as err:
        raise write_failed(index_file, err) from None
    return f"the name {new}, in {sb.INDEX} for {found['link']}", found["link"]


# ---------- move and map: a folder that grew too big is split; Claude sees the folder tree ----------

def pages_naming(brain, sb, link):
    """Brain pages (not index.md, not dot folders) whose text holds the link: they still name the old place."""
    found = []
    for other in sorted(brain.rglob("*.md")):
        where = other.relative_to(brain)
        if where.as_posix() == sb.INDEX or any(part.startswith(".") for part in where.parts):
            continue
        try:
            if link in other.read_bytes().decode("utf-8"):
                found.append(where.as_posix())
        except (OSError, UnicodeDecodeError):
            continue
    return found


def move(args, sb, brain, now):
    """The page goes to another folder with its index line; a stamped `moved here from` line keeps the history."""
    category, name = page_name(args.page)
    target = folder_name(args.to)
    text, index = read_index(sb, brain)
    found = page_line(index, f"{category}/{name}.md")
    if found is None or not (brain / found["link"]).is_file():
        log.warning("Brain save refused: %s/%s.md to move is not there", category, name)
        raise Refusal(f"Nothing was saved: {category}/{name}.md is not there with its index line; give a page "
                      "from index.md.")
    heading = category_of(index, target)
    if heading is None or not (brain / heading).is_dir():
        log.warning("Brain save refused: move target %s is not there", target)
        raise Refusal(f"Nothing was saved: there is no folder {target}; make it first with new-category, then "
                      "move the page.")
    old_link = found["link"]
    if heading.casefold() == sb.folder_of(old_link).casefold():
        log.warning("Brain save refused: %s is already in %s", old_link, heading)
        raise Refusal(f"Nothing was saved: {old_link} is already in {heading}; nothing to move.")
    new_link = f"{heading}/{old_link.rsplit('/', 1)[1]}"
    page, there = brain / old_link, brain / new_link
    if there.exists() or page_line(index, new_link):
        log.warning("Brain save refused: %s is already there", new_link)
        raise Refusal(f"Nothing was saved: {new_link} is already there; pick another folder, or add the facts to "
                      "that page.")
    lines = page_text(category, name, page, "move it")
    index_file = brain / sb.INDEX
    can_write(index_file)
    can_write(page)
    old_entry = text.splitlines()[found["line"] - 1]
    index_lines = with_index_line(text, index, heading, f"- [{found['title']}]({new_link}): {found['summary']}")
    del index_lines[index_lines.index(old_entry)]
    try:
        write_whole(page, joined([*lines, f"- {sb.stamp(now)}: moved here from {old_link}"]))
    except OSError as err:
        raise write_failed(page, err) from None
    try:
        os.replace(page, there)
    except OSError as err:
        save_lines(page, lines)                  # the page stays where it was, as it was
        raise write_failed(there, err) from None
    try:
        write_whole(index_file, joined(index_lines))
    except OSError as err:
        try:
            os.replace(there, page)              # put it back: index.md still names the old place
            write_whole(page, joined(lines))
        except OSError as gone:
            log.warning("Brain save: moved page %s not put back: %s", there, gone)
        raise write_failed(index_file, err) from None
    said = f"{old_link} moved to {new_link}, with its index line"
    still = [other for other in pages_naming(brain, sb, old_link) if other.casefold() != new_link.casefold()]
    if still:
        said += f"; these pages still name {old_link}, add a fact to each that it moved: {', '.join(still)}"
    return said, new_link


def new_holds(args, sb, brain, now):
    """The folder's Holds: line, said better. The old words are kept in usage.log's line, not in index.md."""
    no_secret(sb, args.holds)
    name = folder_name(args.folder)
    holds = one_line(args.holds, "the Holds line")
    text, index = read_index(sb, brain)
    heading = category_of(index, name)
    if heading is None:
        log.warning("Brain save refused: no folder %s for a Holds line", name)
        raise Refusal(f"Nothing was saved: there is no folder {name} in {sb.INDEX}; pick one from the map.")
    lines = text.splitlines()
    at = index["categories"][heading]["line"]        # the line after the heading (0-based)
    if not (at < len(lines) and sb.HOLDS.match(lines[at])):
        lines.insert(at, "")
    lines[at] = f"Holds: {holds}"
    index_file = brain / sb.INDEX
    can_write(index_file)
    try:
        write_whole(index_file, joined(lines))
    except OSError as err:
        raise write_failed(index_file, err) from None
    return f"the Holds: line of {heading}, in {sb.INDEX}", f"{heading}/"


def show_map(args, sb, brain, now):
    """Read only: the folder tree (where to look, where a new page goes). Nothing is written or logged."""
    _, index = read_index(sb, brain)
    return "The brain's folders (indent = subfolder):\n" + "\n".join(sb.brain_map(brain, index)), None


# ---------- open-item: the OPEN ITEMS list, outside a repo (setup rethink M13) ----------

SLUG_LONG = 60


def slug_of(title):
    """`Garden pump plan!` -> `garden-pump-plan`: letters and digits, the rest one -."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")[:SLUG_LONG].strip("-")
    return slug or "topic"


def his_yes_to(what, question):
    """His yes to this ask, typed by him (used up here). Refusal when it is missing. Call it after every other check:
    a refusal after it would waste his yes."""
    import his_yes
    if not his_yes.given(None, what):
        log.warning("Brain save refused: his yes to %r is missing", what)
        raise Refusal(f"Nothing was saved: his yes is missing; ask him, word for word, {question} and run this again "
                      "after he replies yes.")


def item_lines(sb, brain):
    """OPEN_ITEMS.md's lines and its topics. Refusal when it can't be read."""
    file = brain / sb.OPEN_ITEMS
    try:
        text = file.read_bytes().decode("utf-8") if file.is_file() else ""
        return text.splitlines(), sb.open_items(brain)
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Brain save refused: %s not read: %s", file, err)
        raise Refusal(f"Nothing was saved: {sb.OPEN_ITEMS} could not be read; close it in other programs, or save it "
                      "as UTF-8, then try again.") from None


def open_item(args, sb, brain, now):
    no_secret(sb, args.title)
    title = no_marks(one_line(args.title, "the title"), "the title")
    if "->" in title:
        log.warning("Brain save refused: the title %r holds ->", title)
        raise Refusal("Nothing was saved: the title may not hold ->; give it without.")
    return (add_item if args.what == "add" else close_item)(title, sb, brain, now)


def add_item(title, sb, brain, now):
    import handoff
    lines, items = item_lines(sb, brain)
    if any(item["title"].casefold() == title.casefold() for item in items):
        log.warning("Brain save refused: the open item %r is already listed", title)
        raise Refusal(f"Nothing was saved: {title} is already in {sb.OPEN_ITEMS}; pick another title, or resume that "
                      "topic.")
    taken = {item["link"].casefold() for item in items}
    slug, count = slug_of(title), 1
    link = f"{sb.OI_FOLDER}/{slug}.md"
    while link.casefold() in taken or (brain / link).exists():
        count += 1
        link = f"{sb.OI_FOLDER}/{slug}-{count}.md"
    file = brain / sb.OPEN_ITEMS
    if file.exists():
        can_write(file)
    his_yes_to(handoff.ADD_ASK, handoff.ADD_QUESTION)
    try:
        (brain / sb.OI_FOLDER).mkdir(exist_ok=True)
        write_whole(file, joined((lines or ["# OPEN ITEMS", ""]) + [f"- {title} -> {link}"]))
    except OSError as err:
        raise write_failed(file, err) from None
    return (f"the open item {title}, in {sb.OPEN_ITEMS}. Now write its handoff, in the handoff skill's shape: "
            f"{(brain / link).as_posix()}", sb.OPEN_ITEMS)


def close_item(title, sb, brain, now):
    import handoff
    lines, items = item_lines(sb, brain)
    item = next((item for item in items if item["title"].casefold() == title.casefold()), None)
    if item is None:
        log.warning("Brain save refused: no open item %r", title)
        raise Refusal(f"Nothing was saved: there is no open item {title} in {sb.OPEN_ITEMS}; copy the title as the "
                      "list has it.")
    source = brain / item["link"]
    if source.is_file():
        try:
            still_open = handoff.boxes(handoff.read_text(source))[0]
        except (OSError, UnicodeDecodeError) as err:
            log.warning("Brain save refused: %s not read: %s", source, err)
            raise Refusal(f"Nothing was saved: {item['link']} could not be read; close it in other programs, then try "
                          "again.") from None
        if still_open:
            log.warning("Brain save refused: %d boxes of %s are open", len(still_open), source)
            raise Refusal(f"Nothing was saved: {len(still_open)} box(es) in {item['link']} are still open; the topic "
                          "closes only when every box is ticked.")
    file = brain / sb.OPEN_ITEMS
    can_write(file)
    his_yes_to(handoff.close_ask(item["title"]), f"Is {item['title']} finished?")
    when = now or datetime.now()
    target = brain / sb.DONE_FOLDER / f"{source.stem}-{when:%Y%m%d-%H%M}.md"
    count = 1
    while target.exists():
        count += 1
        target = brain / sb.DONE_FOLDER / f"{source.stem}-{when:%Y%m%d-%H%M}-{count}.md"
    kept = [line for line in lines if not is_item_line(sb, line, item)]
    moved = False
    try:
        if source.is_file():
            target.parent.mkdir(exist_ok=True)
            os.replace(source, target)
            moved = True
        write_whole(file, joined(kept))
    except OSError as err:
        if moved:
            try:
                os.replace(target, source)          # put the handoff back: nothing changed
            except OSError as back:
                log.warning("Brain save: %s left in %s after a failed close: %s", source.name, target.parent, back)
        raise write_failed(file, err) from None
    where = f"; its handoff is {sb.DONE_FOLDER}/{target.name}" if moved else ""
    return f"the open item {item['title']} is closed{where}", sb.OPEN_ITEMS


def is_item_line(sb, line, item):
    found = sb.OPEN_ITEM.match(line)
    return bool(found) and found["title"] == item["title"] and found["link"] == item["link"]


# ---------- story: the project-summary's page (setup rethink M24c) ----------

SUMMARIES = "completed_projects"
DRAFTS = ".drafts"
STORY_CHECKS = {1: "both helper checks ran", 2: "one plain paragraph", 3: "drafts gone after the save"}
FILE_NAME = re.compile(r"\b[\w-]+\.(?:py|md|txt|json|jsonl|csv|ini|cfg|conf|ya?ml|toml|html?|js|css|sh|ps1|bat|cmd"
                       r"|log|xlsx?|sql|xml|exe)\b", re.I)
MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December"
          "|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec")
DATE = re.compile(rf"\b\d{{4}}-\d{{1,2}}-\d{{1,2}}\b|\b\d{{1,2}}/\d{{1,2}}/\d{{2,4}}\b"
                  rf"|\b(?:{MONTHS})\.?\s+\d{{1,2}}\b|\b\d{{1,2}}\s+(?:{MONTHS})\b")
LIST_LINE = re.compile(r"(?:[-*+]|\d+[.)])\s")
STORY_QUESTION = "\"Here is the story. Is it accurate? Type yes to save it, or say what is not accurate.\""


class Afterwards(Exception):
    """Saved, but a check after the save failed: the Saved line, then the problem."""

    def __init__(self, saved, page, problem):
        super().__init__(problem)
        self.saved, self.page, self.problem = saved, page, problem


def story_refusal(check, what, fix):
    log.warning("Brain save refused: story check %d failed: %s", check, what)
    return Refusal(f"Nothing was saved: check {check} ({STORY_CHECKS[check]}) failed: {what}; {fix}.")


def not_one_paragraph(text):
    """What makes the story more than one plain paragraph, or None."""
    lines = text.strip().splitlines()
    if not lines:
        return "the story is empty"
    if any(not line.strip() for line in lines):
        return "more than one paragraph"
    for line in lines:
        if line.strip().startswith("#"):
            return f"a heading ({line.strip()[:40]})"
        if LIST_LINE.match(line.strip()):
            return f"a list line ({line.strip()[:40]})"
    for shape, what in ((FILE_NAME, "a file name"), (DATE, "a date")):
        found = shape.search(text)
        if found:
            return f"{what} ({found.group(0)})"
    return None


def story_drafts(brain, name):
    """The story and code notes drafts, both read. Refusal when the name is bad or a draft is missing."""
    if not NAME.match(name):
        log.warning("Brain save refused: the summary name is not letters, digits, - and _")
        raise Refusal(f"Nothing was saved: {name} is not a summary name; use letters, digits, - and _ only, "
                      "starting with a letter or digit.")
    folder = brain / DRAFTS
    files = (folder / f"{name}.md", folder / f"{name}.notes.md")
    for file in files:
        if not file.is_file():
            log.warning("Brain save refused: draft %s is missing", file)
            raise Refusal(f"Nothing was saved: the draft {DRAFTS}/{file.name} is not there; write the story to "
                          f"{DRAFTS}/{name}.md and the code notes to {DRAFTS}/{name}.notes.md first.")
    try:
        return files, files[0].read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Brain save refused: %s not read: %s", files[0], err)
        raise Refusal(f"Nothing was saved: {files[0].name} could not be read; save it as UTF-8, then try "
                      "again.") from None


def checked_story(sb, brain, name):
    """Checks 2 and 1 on the drafts, and the secret check. Returns (draft files, story, the ask his yes answers)."""
    import hashlib

    import helper_checks
    files, story = story_drafts(brain, name)
    problem = not_one_paragraph(story)
    if problem:
        raise story_refusal(2, problem, "write the story as one plain paragraph, run both helper checks again, "
                                        "then ask again")
    no_secret(sb, story, files[1].read_text(encoding="utf-8", errors="replace"))
    session = helper_checks.this_session()
    if session is None:
        raise story_refusal(1, "this session is not known, so no helper check can count (the ticket-flow hook "
                               "did not see this command)",
                            "run the command from Claude Code with the ticket-flow plugin on, as the "
                            "project-summary skill says")
    missing = helper_checks.missing_since(max(file.stat().st_mtime for file in files), session)
    if missing:
        raise story_refusal(1, f"no {' and no '.join(missing)} in this session since the drafts last changed",
                            "run the summary-checker and the summary-reader on these drafts, fix what they find, "
                            "then ask again")
    digest = hashlib.sha256(story.encode("utf-8")).hexdigest()[:16]
    return files, story.strip(), f"story {name} {digest}"


def drafts_removable(files):
    """Check 3, before his yes is used: both drafts can be removed. Refusal otherwise."""
    folder = files[0].parent
    if not os.access(folder, os.W_OK):
        raise story_refusal(3, f"{folder} can't be changed, so the drafts could not be removed",
                            "make that folder writable, then save again (his yes is kept)")


def story_yes(what, name):
    """His yes to this exact story, typed by him (used up here). Refusal saying where the yes stands otherwise:
    nothing asked, still waiting, or a yes not typed by him (live try 2026-12-14: Claude blamed its own wording)."""
    import his_yes
    if his_yes.given(None, what):
        return
    asked = his_yes.read_ask(his_yes.ask_file(None))
    if asked is None or asked["what"] != what:
        why = (f"no ask is waiting for this story as it is now: run story ask {name}, show the engineer the story, "
               "then they type yes")
    elif isinstance(asked.get("yes"), dict):
        why = ("a yes came, but it is not marked as typed by the engineer (a script's or a `claude -p` yes never "
               "counts): ask the engineer to type yes in this chat themselves")
    else:
        why = ("the ask is waiting for the engineer's yes: show them the story word for word and wait until they "
               "type yes")
    log.warning("Brain save refused: his yes to %r is missing", what)
    raise Refusal(f"Nothing was saved: {why}.")


def story(args, sb, brain, now):
    import his_yes
    files, text, what = checked_story(sb, brain, args.name)
    if args.what == "ask":
        his_yes.ask(None, what)
        return (f"Asked. Show the engineer the story word for word ({DRAFTS}/{args.name}.md, nothing else), then "
                f"ask {STORY_QUESTION} Yes: run story save {args.name} \"<index line>\". Not accurate: redo the "
                "story and both helper checks, then ask again."), None
    index_text, index = read_index(sb, brain)
    heading = category_of(index, SUMMARIES)
    if heading is None or not (brain / heading).is_dir():
        log.warning("Brain save refused: category %s is not in %s", SUMMARIES, brain)
        raise Refusal(f"Nothing was saved: there is no category {SUMMARIES}; make it first with new-category.")
    link = f"{heading}/{args.name}.md"
    page = brain / heading / f"{args.name}.md"
    listed = page_line(index, link) is not None
    if (page.exists() or listed) and not args.rewrite:
        log.warning("Brain save refused: summary %s is already there", link)
        raise Refusal(f"Nothing was saved: {link} is already there; same project = run it again with --rewrite, "
                      "another project = pick another name.")
    entry = None
    if not listed:
        no_secret(sb, args.line)
        entry = f"- [{args.name}]({link}): {one_line(args.line or '', 'the index line')}"
        can_write(brain / sb.INDEX)
    if page.exists():
        can_write(page)
    drafts_removable(files)
    story_yes(what, args.name)
    try:
        write_whole(page, text + "\n")
    except OSError as err:
        raise write_failed(page, err) from None
    saved = f"summary of {args.name}, in {link}"
    if entry:
        try:
            write_whole(brain / sb.INDEX, joined(with_index_line(index_text, index, heading, entry)))
        except OSError as err:                  # the page is there and his yes used: say so, keep the drafts
            log.warning("Brain save: summary %s saved, but its index line was not: %s", link, err)
            raise Afterwards(saved, link, f"but its index line was not: {sb.INDEX} could not be written "
                                          f"({err.strerror or err}); the drafts are kept. Close {sb.INDEX} in other "
                                          f"programs or make it writable, then run story ask {args.name}, get the "
                                          f"engineer's yes again, and run story save {args.name} \"<index line>\" "
                                          "--rewrite.") from None
    for file in files:
        try:
            file.unlink()
        except OSError as err:
            log.warning("Brain save: draft %s not removed after the save: %s", file, err)
    left = [file.name for file in files if file.exists()]
    if left:
        raise Afterwards(saved, link, f"check 3 ({STORY_CHECKS[3]}) failed: {', '.join(left)} is still in "
                                      f"{DRAFTS}/; delete it by hand.")
    return saved, link


ACTIONS = {"add": add, "new-page": new_page, "new-category": new_category, "add-name": add_name, "remove": remove,
           "move": move, "holds": new_holds, "map": show_map, "open-item": open_item, "story": story}


def main(argv, home=None, now=None, claude=None, plugin_root=None):
    """Returns 0 when saved, 1 when refused. home = the Work Assistant folder (None: found like the hooks find it),
    now = the clock (None: this laptop's), claude = Claude Code's folder (None: ~/.claude or CLAUDE_CONFIG_DIR)."""
    try:
        if home is None:
            plugin_root = plugin_root or Path(__file__).resolve().parent.parent
            home = run_hook.find_home(plugin_root, claude or run_hook.claude_folder(os.environ))
            if home is None:
                log.warning("Brain save refused: Work Assistant folder not found")
                raise Refusal(NOT_FOUND)
        if str(home) not in sys.path:
            sys.path.insert(0, str(home))
        import notes
        import second_brain as sb
        no_secret(sb, *argv)                    # first: page names and bad commands are logged and echoed below
        args = parser().parse_args(argv)
        brain = find_brain(home, sb, notes)
        saved, page = ACTIONS[args.action](args, sb, brain, now)
    except Refusal as refusal:
        sys.stderr.write(f"{refusal}\n")
        return 1
    except Afterwards as late:
        sb.log_use(brain, "saved", late.page, now)
        sys.stdout.write(f"Saved: {late.saved}.\n")
        sys.stderr.write(f"{late.problem}\n")
        return 1
    except Exception as err:                    # a folder with no access, a broken import: one sentence, logged
        log.warning("Brain save failed: %s: %s", type(err).__name__, err)
        sys.stderr.write(UNEXPECTED.format(why=getattr(err, "strerror", None) or err) + "\n")
        return 1
    if page is None:                            # story ask: nothing written yet
        sys.stdout.write(f"{saved}\n")
        return 0
    sb.log_use(brain, "removed" if args.action == "remove" else "saved", page, now)
    sys.stdout.write(f"Saved: {saved}.\n")
    problems = sb.check_index(brain)
    if problems:
        sys.stdout.write("The index check found these; fix them with this script:\n")
        sys.stdout.write("".join(f"- {problem}\n" for problem in problems))
    return 0


def log_to_file(claude):
    """Warnings go to <Claude folder>/state/brain-save.log, never to the screen (stderr is the one sentence)."""
    root = logging.getLogger()                  # second_brain.py logs too
    try:
        folder = Path(claude) / "state"
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(folder / LOG_NAME, maxBytes=LOG_BYTES, backupCount=1, encoding="utf-8")
    except OSError:
        root.addHandler(logging.NullHandler())  # nowhere to log: the refusal on stderr still says what is wrong
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root.addHandler(handler)


if __name__ == "__main__":
    log_to_file(run_hook.claude_folder(os.environ))
    sys.exit(main(sys.argv[1:]))
