"""Checks that a fresh install of the ticket-flow plugin has everything (milestone 31).

    python tools/check_pack.py                          # this repo, its current branch
    python tools/check_pack.py --source <GitHub URL>    # what GitHub has (after a push)

What it does, one printed line per step:
1. Clones the source into an empty temp folder (a clone only gets what git tracks, like GitHub).
2. Points Claude Code at an empty scratch folder (CLAUDE_CONFIG_DIR), so your own setup is never touched.
3. `claude plugin validate`, `marketplace add`, `install`, `details` on the clone.
4. Looks for every PACK file in the installed copy.
5. Sends one made-up session start to the installed door.py: it must answer with no error.
Then OK, or what is missing. The temp folders are deleted. No login is needed.
"""

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

log = logging.getLogger("check_pack")

REPO = Path(__file__).resolve().parent.parent
PLUGIN_ID = "ticket-flow@work-assistant"
MARKETPLACE = ".claude-plugin/marketplace.json"           # in the repo, next to the plugin folder
TIMEOUT = 180                                             # seconds for one claude command

# The one list of what the plugin must hold, as paths inside the plugin folder.
PACK = (
    ".claude-plugin/plugin.json",
    "hooks/hooks.json",
    "scripts/door.py",
    "scripts/run_hook.py",
    "scripts/brain_save.py",
    "scripts/statusline.py",
    "scripts/run_bring_in.py",
    "scripts/run_ticket_start.py",
    "scripts/swap_handoff.py",
    "scripts/his_yes.py",
    "scripts/set_test_command.py",
    "scripts/small_helpers.py",
    "scripts/doctor_due.py",
    "scripts/glue.py",
    "scripts/glue_shim.py",
    "scripts/helper_checks.py",
    "scripts/gates/gates.py",
    "scripts/gates/gate_core.py",
    "scripts/gates/gate_edit.py",
    "scripts/gates/gate_milestones.py",
    "scripts/gates/gate_proof.py",
    "scripts/gates/gate_run.py",
    "scripts/gates/gate_git.py",
    "scripts/gates/gate_hand.py",
    "scripts/gates/gate_handoff.py",
    "scripts/gates/gate_ui.py",
    "scripts/gates/gate_bring_in.py",
    "scripts/gates/gate_review.py",
    "scripts/gates/gate_laptop.py",
    "scripts/gates/gate_words.py",
    "scripts/gates/gate_chart.py",
    "scripts/gates/setup_logging.py",
    "skills/bring-in-repo/SKILL.md",
    "skills/build-milestone/SKILL.md",
    "skills/caveman/SKILL.md",
    "skills/clear-ticket/SKILL.md",
    "skills/domain-modeling/SKILL.md",
    "skills/flowchart/SKILL.md",
    "skills/grill-me/SKILL.md",
    "skills/grilling/SKILL.md",
    "skills/handoff/SKILL.md",
    "skills/plan-milestones/SKILL.md",
    "skills/project-summary/SKILL.md",
    "skills/research/SKILL.md",
    "skills/retro/SKILL.md",
    "skills/second-brain/SKILL.md",
    "skills/systematic-debugging/SKILL.md",
    "skills/tdd/SKILL.md",
    "skills/to-questionnaire/SKILL.md",
    "skills/ui-standards/SKILL.md",
    "skills/wait-what/SKILL.md",
    "skills/writing-for-agents/SKILL.md",
    "agents/code-reviewer.md",
    "agents/summary-checker.md",
    "agents/summary-reader.md",
    "output-styles/plain-short.md",
    "startup-note.md",
    "LICENSE-mattpocock-skills.txt",
    "LICENSE-superpowers.txt",
    "skills/ui-standards/LICENSE-ui-ux-pro-max.txt",
    "skills/ui-standards/LICENSE-daymade-claude-code-skills.txt",
    "skills/ui-standards/LICENSE-grasmash-drupal-claude-skills.txt",
    "skills/ui-standards/LICENSE-simota-agent-skills.txt",
    "skills/writing-for-agents/LICENSE",
    "skills/caveman/LICENSE",
    "skills/caveman/NOTICE",
)

# Agreed pieces a waiting milestone still owes: path -> milestone. Not checked until it lands.
# Empty: the handoff skill (milestone 10) landed and is in PACK.
OWED = {}


def missing(plugin_folder):
    """The PACK entries that are not a file in plugin_folder, in PACK order."""
    folder = Path(plugin_folder)
    return [entry for entry in PACK if not (folder / entry).is_file()]


def current_branch():
    """This repo's current branch name."""
    done = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=REPO,
                          capture_output=True, text=True, check=True)
    return done.stdout.strip()


def run(step, command, env, cwd=None, stdin=None):
    """Run one command. Prints the step, returns its output; raises RuntimeError with the reason when it fails."""
    print(f"- {step}")
    try:
        done = subprocess.run(command, env=env, cwd=cwd, input=stdin, capture_output=True, text=True,
                              timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"{step}: could not run it ({error})") from error
    if done.returncode != 0:
        raise RuntimeError(f"{step}: exit {done.returncode}\n{(done.stderr or done.stdout).strip()}")
    return done.stdout


def installed_path(listing):
    """installPath of the ticket-flow plugin in `claude plugin list --json` output, or None."""
    try:
        plugins = json.loads(listing)
    except ValueError:
        return None
    for plugin in plugins if isinstance(plugins, list) else []:
        if isinstance(plugin, dict) and plugin.get("id") == PLUGIN_ID:
            return plugin.get("installPath")
    return None


def scratch_env(environ, scratch):
    """The settings every claude command and the door get: Claude's folder = the scratch folder, and no
    CLAUDE_PROJECT_DIR, so a run from inside a Claude session never points the door at the real repo."""
    env = {name: value for name, value in environ.items() if name != "CLAUDE_PROJECT_DIR"}
    return {**env, "CLAUDE_CONFIG_DIR": str(scratch)}


def prepare_home(clone, scratch, made_up):
    """Set the clone up like a set-up laptop: a made-up settings.ini (its folders under made_up, never your
    real ones) and the pointer file in the scratch Claude folder, as check_setup.py writes it."""
    projects, work_repos = Path(made_up) / "projects", Path(made_up) / "work_repos"
    projects.mkdir(parents=True)
    work_repos.mkdir()
    (Path(clone) / "settings.ini").write_text(
        f"projects_folder={projects}\nwork_repos_folder={work_repos}\n"
        f"brain_folder={Path(made_up) / '_2nd_brain'}\n", encoding="utf-8")
    (Path(scratch) / "ticket-flow-home.txt").write_text(str(clone), encoding="utf-8")


def check(source, branch, claude):
    """Clone, install into a scratch Claude folder, check. Returns a list of problems (empty = OK)."""
    with tempfile.TemporaryDirectory(prefix="check-pack-", ignore_cleanup_errors=True) as temp:
        clone, scratch, empty = Path(temp) / "clone", Path(temp) / "claude", Path(temp) / "session"
        scratch.mkdir()
        empty.mkdir()
        env = scratch_env(os.environ, scratch)
        where = f"{source} ({branch})" if branch else source
        command = ["git", "clone", "--quiet", "--depth", "1"] + (["--branch", branch] if branch else [])
        run(f"clone {where}", command + [source, str(clone)], env)
        run("claude plugin validate", [claude, "plugin", "validate", str(clone / "ticket-flow")], env)
        run("claude plugin marketplace add", [claude, "plugin", "marketplace", "add", str(clone)], env)
        run("claude plugin install", [claude, "plugin", "install", PLUGIN_ID], env)
        print(run("claude plugin details", [claude, "plugin", "details", PLUGIN_ID], env).rstrip())
        path = installed_path(run("claude plugin list --json", [claude, "plugin", "list", "--json"], env))
        if not path:
            return [f"{PLUGIN_ID} is not in `claude plugin list --json`"]
        print(f"- installed at {path}")
        problems = [f"missing in the installed copy: {entry}" for entry in missing(path)]
        prepare_home(clone, scratch, Path(temp) / "made-up")
        event = {"hook_event_name": "SessionStart", "session_id": "check-pack", "cwd": str(empty),
                 "source": "startup"}
        door = Path(path) / "scripts" / "door.py"
        answer = run("the installed door.py answers a session start", [sys.executable, str(door)], env,
                     cwd=empty, stdin=json.dumps(event))
        if answer.strip():
            try:
                json.loads(answer)
            except ValueError:
                problems.append(f"door.py answered with text that is not JSON: {answer.strip()[:200]}")
        return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check that a fresh install of ticket-flow has everything.")
    parser.add_argument("--source", help="git URL or folder to clone (default: this repo)")
    parser.add_argument("--branch", help="branch to clone (default: this repo's current branch; with "
                                         "--source: the source's default branch)")
    args = parser.parse_args(argv)
    claude = shutil.which("claude")
    if not claude:
        print("Claude Code (`claude`) is not on this laptop's PATH. Install it, then run this again.")
        return 1
    source = args.source or str(REPO)
    branch = args.branch or (None if args.source else current_branch())
    try:
        problems = check(source, branch, claude)
    except RuntimeError as error:
        log.error("The pack check stopped: %s", error)
        print("NOT OK: the step above failed. Fix what it says, then run this again.")
        return 1
    if problems:
        for problem in problems:
            log.error("%s", problem)
        print(f"NOT OK: {len(problems)} problem(s) above.")
        return 1
    print(f"OK: a fresh install has all {len(PACK)} files and its door answers.")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sys.exit(main())
