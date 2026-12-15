"""fan_out.py - one fresh Claude run per item of a long list. Personal Mac only.

    python fan_out.py <list file> <instruction file> [--out results] [--tools "Read,Grep"]
                      [--parts "Summary:|Mood:"] [--judges 2]

The list file: one item per line, or a JSON list. The instruction file: what to do with ONE item.
Each item gets its own `claude -p` run that sees only the instruction and that item. The loop is Python,
so no item is skipped and item 37 gets the same care as item 1.

- One item at a time. Each result is saved to its own file in the results folder as soon as it is done.
- Stopped halfway: run it again and it skips the items that already have a result file.
- A failed run is tried one more time, then the item goes to failed.txt in the results folder. The run goes on.
- The end: one count line, "40 in, 39 done, 1 failed: video 17". Never silent about a missing item.
- --parts: every answer must hold each part (text between |). An answer missing one counts as failed.
- --judges N: N fresh runs of the same item. A file <item>.differ.md shows where they differ. N times the tokens.
- No tools by default (text in, text out). --tools names the ones a run may use.

Practice script, error email off (his answer, 2026-12-14). Log: logs/fan_out.log in the folder it runs from.
Lives in ~/PYTHON_UTILS next to job_kit.py; other scripts import fan_out() from it.
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from job_kit import JobKit

FAILED_FILE = "failed.txt"
TRIES = 2                        # the first run and one more
CLAUDE_TIMEOUT = 15 * 60         # seconds for one run


class Report:
    """What happened to each item of one fan-out run."""

    def __init__(self, items):
        self.items = list(items)
        self.done, self.failed = [], []

    def count_line(self):
        line = f"{len(self.items)} in, {len(self.done)} done"
        if self.failed:
            line += f", {len(self.failed)} failed: " + ", ".join(self.failed)
        return line


def read_items(path):
    """The list: a JSON list of texts, or one item per non-empty line."""
    text = Path(path).read_text(encoding="utf-8")
    if text.lstrip().startswith("["):
        return [str(item) for item in json.loads(text)]
    return [line.strip() for line in text.splitlines() if line.strip()]


def file_name(number, item):
    """A safe, stable file name for one item: its place in the list and its first words."""
    slug = re.sub(r"[^a-z0-9]+", "-", item.lower()).strip("-")[:40] or "item"
    return f"{number:03d}-{slug}"


def claude_once(prompt, tools):
    """One fresh `claude -p` run. Returns its answer text, or raises RuntimeError with Claude's words."""
    env = dict(os.environ, ENABLE_CLAUDEAI_MCP_SERVERS="false")   # claude.ai connectors cost ~$9 a run when on
    command = ["claude", "-p", "--output-format", "json", "--tools", tools, "--strict-mcp-config"]
    done = subprocess.run(command, input=prompt, capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=CLAUDE_TIMEOUT, check=False)
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        raise RuntimeError(f"claude -p gave no JSON answer (exit {done.returncode}): {done.stderr.strip()[:300]}")
    if done.returncode != 0 or answer.get("is_error"):
        raise RuntimeError(f"claude -p failed (exit {done.returncode}): {str(answer.get('result'))[:300]}")
    return answer.get("result") or ""


def missing_parts(answer, parts):
    return [part for part in parts if part.lower() not in answer.lower()]


def one_answer(prompt, tools, parts, run, log, item):
    """The answer for one item, tried at most TRIES times. Returns None when every try failed."""
    for attempt in range(1, TRIES + 1):
        try:
            answer = run(prompt, tools)
        except Exception as error:   # noqa: BLE001 - any failed run counts as a failed try, the list goes on
            log.warning("Item %r, try %d: the run failed: %s", item, attempt, error)
            continue
        missing = missing_parts(answer, parts)
        if not missing:
            return answer
        log.warning("Item %r, try %d: the answer has no %s", item, attempt, ", ".join(missing))
    return None


def differences(answers):
    """Where the judges' answers differ from the first one, as one text; empty when all agree."""
    blocks = []
    for number, other in enumerate(answers[1:], start=2):
        diff = list(difflib.unified_diff(answers[0].splitlines(), other.splitlines(),
                                         "judge 1", f"judge {number}", lineterm=""))
        if diff:
            blocks.append("\n".join(diff))
    return "\n\n".join(blocks)


def fan_out(items, instruction, out_folder, run=claude_once, log=None, tools="", parts=(), judges=1):
    """Run the instruction on each item, one fresh run each. Returns a Report. run is swapped in by tests."""
    log = log or JobKit("fan_out", email_on_error=False).log
    out = Path(out_folder)
    out.mkdir(parents=True, exist_ok=True)
    report = Report(items)
    for number, item in enumerate(report.items, start=1):
        name = file_name(number, item)
        result = out / f"{name}.md"
        if result.exists():
            log.info("Item %d already done: %s", number, result.name)
            report.done.append(item)
            continue
        prompt = f"{instruction.strip()}\n\n---\n\n{item}"
        answers = [one_answer(prompt, tools, parts, run, log, item) for _ in range(max(judges, 1))]
        if any(answer is None for answer in answers):
            report.failed.append(item)
            continue
        if len(answers) > 1:
            differ = differences(answers)
            for judge, answer in enumerate(answers[1:], start=2):
                (out / f"{name}.judge{judge}.txt").write_text(answer, encoding="utf-8")
            if differ:
                (out / f"{name}.differ.md").write_text(differ + "\n", encoding="utf-8")
                log.info("Item %d: the judges differ, see %s.differ.md", number, name)
        result.write_text(answers[0], encoding="utf-8")
        report.done.append(item)
        log.info("Item %d done: %s", number, result.name)
    failed_file = out / FAILED_FILE
    if report.failed:
        failed_file.write_text("\n".join(report.failed) + "\n", encoding="utf-8")
    elif failed_file.exists():
        failed_file.unlink()
    log.info("%s", report.count_line())
    return report


def parse(argv):
    top = argparse.ArgumentParser(prog="fan_out.py", description="One fresh Claude run per item of a list.")
    top.add_argument("list_file")
    top.add_argument("instruction_file")
    top.add_argument("--out", default="results")
    top.add_argument("--tools", default="")
    top.add_argument("--parts", default="")
    top.add_argument("--judges", type=int, default=1)
    return top.parse_args(argv)


def main(argv=None):
    args = parse(sys.argv[1:] if argv is None else argv)
    kit = JobKit("fan_out", email_on_error=False)

    def job():
        report = fan_out(read_items(args.list_file), Path(args.instruction_file).read_text(encoding="utf-8"),
                         args.out, log=kit.log, tools=args.tools,
                         parts=[part for part in args.parts.split("|") if part], judges=args.judges)
        if report.failed:
            raise SystemExit(1)

    kit.run(job)


if __name__ == "__main__":
    main()
