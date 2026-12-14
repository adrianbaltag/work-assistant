"""check_labels.py - checks the label (the frontmatter, above all the description) of every skill. It only reads.

    python3 check_labels.py [folder ...]    every <folder>/<skill>/SKILL.md, one level deep
                                            (no folder = this plugin's skills and the personal skills/ in Claude Code's folder)
    python3 check_labels.py --file <SKILL.md>   one skill, compared with the others for near-identical labels

Checks per skill (Claude Code skills docs, read 2026-11-11 and 2026-12-09):
- the file starts with a frontmatter block (between two --- lines);
- description is not empty, at most 1,024 characters, has no XML tags, and has a "when" part ("Use when",
  "Use before" ...); a skill only he can start (disable-model-invocation: true) needs no "when" part;
- description + when_to_use at most 1,536 characters (the skill list cuts the rest);
- name = the folder name; lowercase letters, numbers and hyphens, at most 64 characters;
- every field name is one Claude Code knows (a misspelled field is ignored with no error);
- no two skills have near-identical labels.
Skipped: the `synced` folder (skills from claude.ai) and hidden folders (.trash ...). Other plugins' folders are
never read.
Output: one line per skill, "OK <name>" or "PROBLEM <name>: <what>; <what>". Exit 1 if any skill has a problem.
"""
import argparse
import difflib
import logging
import os
import re
import sys
from pathlib import Path

log = logging.getLogger("check_labels")

PLUGIN_SKILLS = Path(__file__).resolve().parents[2]
KNOWN_FIELDS = {"name", "description", "when_to_use", "argument-hint", "arguments", "disable-model-invocation",
                "user-invocable", "allowed-tools", "disallowed-tools", "model", "effort", "context", "agent",
                "background", "hooks", "paths", "shell", "metadata", "license", "compatibility", "version"}
SKIPPED = {"synced"}
MAX_DESCRIPTION = 1024
MAX_LISTED = 1536
MAX_NAME = 64
NAME_RULE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
WHEN_PART = re.compile(r"\b(when|whenever|before|after)\b|\buse (for|on|at|once|if)\b", re.I)
XML_TAG = re.compile(r"</?[A-Za-z][^<>]*>")
FIELD = re.compile(r"^([A-Za-z_][\w-]*):\s?(.*)$")
NEAR_IDENTICAL = 0.9


class Result:
    def __init__(self, name, path, problems=None, fields=None):
        self.name, self.path, self.problems, self.fields = name, Path(path), problems or [], fields or {}

    def line(self):
        if not self.problems:
            return f"OK {self.name}"
        return f"PROBLEM {self.name}: " + "; ".join(self.problems)


def personal_skills(env=os.environ):
    return Path((env.get("CLAUDE_CONFIG_DIR") or "").strip() or Path.home() / ".claude") / "skills"


def frontmatter(text):
    """The top block's fields as {name: value}, or None when there is no top block. Folded values (> or |) are
    joined into one line."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(number for number, line in enumerate(lines[1:], start=1) if line.strip() == "---")
    except StopIteration:
        return None
    fields, current = {}, None
    for line in lines[1:end]:
        match = FIELD.match(line)
        if match and not line[:1].isspace():
            current = match.group(1)
            value = match.group(2).strip()
            fields[current] = "" if value in (">", "|", ">-", "|-") else value.strip("\"'")
        elif current and line.strip():
            fields[current] = (fields[current] + " " + line.strip()).strip()
    return fields


def own_problems(folder_name, fields):
    """What is wrong with one skill's label alone."""
    if fields is None:
        return ["no frontmatter block at the top (two --- lines with name and description)"]
    problems = []
    description = fields.get("description", "")
    name = fields.get("name", folder_name)
    if not description:
        problems.append("the description is empty")
    if len(description) > MAX_DESCRIPTION:
        problems.append(f"the description has {len(description)} characters (at most 1,024)")
    if len(description) + len(fields.get("when_to_use", "")) > MAX_LISTED:
        problems.append("description + when_to_use is over 1,536 characters: the skill list cuts the rest")
    if XML_TAG.search(description):
        problems.append("the description has an XML tag (not allowed)")
    typed_only = fields.get("disable-model-invocation", "").lower() == "true"
    if description and not typed_only and not WHEN_PART.search(description + " " + fields.get("when_to_use", "")):
        problems.append('the description has no "when" part (for example "Use when ...")')
    if name != folder_name:
        problems.append(f"the name {name!r} is not the folder name {folder_name!r}")
    if not NAME_RULE.match(name) or len(name) > MAX_NAME:
        problems.append("the name must be lowercase letters, numbers and hyphens, at most 64 characters")
    for field in sorted(set(fields) - KNOWN_FIELDS):
        problems.append(f"unknown field {field!r} (a misspelling? Claude Code ignores it)")
    return problems


def read_skill(path):
    path = Path(path)
    try:
        fields = frontmatter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        log.warning("Could not read %s: %s", path, error)
        return Result(path.parent.name, path, [f"could not be read ({error})"])
    return Result(path.parent.name, path, own_problems(path.parent.name, fields), fields or {})


def skill_files(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(path / "SKILL.md" for path in folder.iterdir()
                  if path.is_dir() and not path.name.startswith(".") and path.name not in SKIPPED
                  and (path / "SKILL.md").is_file())


def add_near_identical(results, others=None):
    """Flag each result whose description is near-identical to another skill's."""
    others = results if others is None else others
    for result in results:
        mine = result.fields.get("description", "").lower()
        if not mine:
            continue
        for other in others:
            theirs = other.fields.get("description", "").lower()
            if other.path == result.path or not theirs:
                continue
            if difflib.SequenceMatcher(None, mine, theirs).ratio() >= NEAR_IDENTICAL:
                where = "" if other.path.parent.parent == result.path.parent.parent else f" in {other.path.parent.parent}"
                result.problems.append(f"its label is near-identical to {other.name}{where}")


def check_folders(folders):
    results = [read_skill(path) for folder in folders for path in skill_files(folder)]
    add_near_identical(results)
    return results


def check_one(path, folders):
    """One SKILL.md, compared with every skill in the folders (itself left out)."""
    result = read_skill(path)
    others = [read_skill(other) for folder in folders for other in skill_files(folder)
              if other.resolve() != Path(path).resolve()]
    add_near_identical([result], others)
    return result


def main(argv=None):
    top = argparse.ArgumentParser(prog="check_labels.py", description="Check every skill's label.")
    top.add_argument("folders", nargs="*")
    top.add_argument("--file")
    args = top.parse_args(sys.argv[1:] if argv is None else argv)
    folders = [Path(folder) for folder in args.folders] or [PLUGIN_SKILLS, personal_skills()]
    results = [check_one(args.file, folders)] if args.file else check_folders(folders)
    for result in results:
        print(result.line())
    bad = [result.name for result in results if result.problems]
    if bad:
        log.info("Label problems in: %s", ", ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
