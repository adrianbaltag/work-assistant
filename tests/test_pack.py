"""The packed ticket-flow plugin (milestone 31): a fresh clone of the repo holds everything the plugin needs.

A clone only gets what git tracks, so these tests check git, not the folder on this Mac. No network and no
`claude` program here: `tools/check_pack.py` does the real install, by hand (README, "Get the newest version").
"""
import json
import re
import subprocess
from pathlib import Path

import pytest

from tools import check_pack

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "ticket-flow"


def tracked():
    """Every file git tracks under ticket-flow/, as paths inside the plugin (`skills/tdd/SKILL.md`)."""
    out = subprocess.run(["git", "ls-files", "ticket-flow"], cwd=REPO, capture_output=True, text=True,
                         check=True).stdout
    return {Path(line).relative_to("ticket-flow").as_posix() for line in out.splitlines() if line}


def front_matter(text):
    """The keys of a file's front matter block (`---` lines at the top), or None when it has none."""
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end == -1:
        return None
    return {line.split(":", 1)[0].strip() for line in text[4:end].splitlines()
            if ":" in line and not line.startswith((" ", "\t"))}


def texts():
    """Every skill and agent text (.md) git tracks, as plugin paths."""
    return sorted(p for p in tracked() if p.endswith(".md") and p.startswith(("skills/", "agents/")))


# ---------- what the pack must hold ----------

def test_every_pack_entry_is_tracked_by_git_so_a_clone_has_it():
    assert [entry for entry in check_pack.PACK if entry not in tracked()] == []


def test_the_marketplace_file_is_tracked_by_git():
    out = subprocess.run(["git", "ls-files", check_pack.MARKETPLACE], cwd=REPO, capture_output=True,
                         text=True, check=True).stdout
    assert out.strip() == check_pack.MARKETPLACE


def test_the_pack_list_names_every_skill_and_agent_git_tracks():
    """A skill or agent added later and left off PACK would never be checked on a fresh install."""
    skills = {p for p in tracked() if re.fullmatch(r"skills/[^/]+/SKILL\.md", p)}
    agents = {p for p in tracked() if re.fullmatch(r"agents/[^/]+\.md", p)}
    assert (skills | agents) - set(check_pack.PACK) == set()


def test_the_pack_holds_the_output_style():
    assert "output-styles/plain-short.md" in check_pack.PACK


def test_the_pack_holds_the_startup_note_every_session_start_hands():
    """Milestone 15: the session start reads the plugin's one copy (work_repos_hooks.STARTUP_NOTE)."""
    import work_repos_hooks
    assert work_repos_hooks.STARTUP_NOTE in check_pack.PACK
    assert work_repos_hooks.STARTUP_NOTE in tracked()


def test_the_handoff_skill_milestone_10_owed_is_in_the_pack_now():
    """It was owed by milestone 10 (xfail strict); 10 landed, so the mark went and the skill joined PACK."""
    assert "skills/handoff/SKILL.md" in check_pack.PACK
    assert "skills/handoff/SKILL.md" in tracked()


def test_nothing_is_owed_any_more():
    assert check_pack.OWED == {}


def test_the_pack_list_names_every_script_git_tracks():
    """A hook script added later and left off PACK would never be checked on a fresh install."""
    scripts = {p for p in tracked() if re.fullmatch(r"scripts/(gates/)?[^/]+\.py", p)}
    assert scripts - set(check_pack.PACK) == set()


def test_the_pack_list_names_every_top_licence_file_git_tracks():
    licences = {p for p in tracked() if re.search(r"/(LICENSE|NOTICE)[^/]*$|^LICENSE[^/]*$", p)}
    assert licences - set(check_pack.PACK) == set()


def test_every_hook_script_in_hooks_json_is_tracked():
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    args = [arg for groups in hooks.values() for group in groups for hook in group["hooks"]
            for arg in hook.get("args", [])]
    assert args, "hooks.json names no script"
    paths = [arg.replace("${CLAUDE_PLUGIN_ROOT}/", "") for arg in args if "${CLAUDE_PLUGIN_ROOT}" in arg]
    assert [p for p in paths if p not in tracked()] == []


def test_nothing_the_plugin_needs_is_gitignored_and_no_cache_is_tracked():
    out = subprocess.run(["git", "ls-files", "--others", "--ignored", "--exclude-standard", "ticket-flow"],
                         cwd=REPO, capture_output=True, text=True, check=True).stdout
    ignored = [line for line in out.splitlines() if "__pycache__/" not in line and not line.endswith(".pyc")]
    assert ignored == []
    assert [p for p in tracked() if "__pycache__" in p or p.endswith(".pyc")] == []


# ---------- each piece can be read by Claude Code ----------

def test_every_skill_folder_has_a_skill_md_with_a_name_and_a_description():
    folders = {p.split("/")[1] for p in tracked() if p.startswith("skills/")}
    for folder in sorted(folders):
        path = f"skills/{folder}/SKILL.md"
        assert path in tracked(), f"{folder} has no SKILL.md"
        keys = front_matter((PLUGIN / path).read_text(encoding="utf-8"))
        assert keys and {"name", "description"} <= keys, path


def test_every_agent_has_a_name_and_a_description():
    for path in (p for p in tracked() if re.fullmatch(r"agents/[^/]+\.md", p)):
        keys = front_matter((PLUGIN / path).read_text(encoding="utf-8"))
        assert keys and {"name", "description"} <= keys, path


def test_the_output_style_has_a_name_and_a_description_and_is_not_forced_on_everyone():
    """Colleagues keep their own style: the plugin offers it, `/output-style` picks it (plan decision 4)."""
    keys = front_matter((PLUGIN / "output-styles" / "plain-short.md").read_text(encoding="utf-8"))
    assert keys and {"name", "description"} <= keys
    assert "force-for-plugin" not in keys


def test_the_output_style_is_the_personal_one_word_for_word():
    """The plugin copy and the user's own copy must not drift. Only on a Mac that has the personal copy."""
    personal = Path.home() / ".claude" / "output-styles" / "plain-short.md"
    if not personal.exists():
        pytest.skip("no personal output style on this laptop")
    packed = (PLUGIN / "output-styles" / "plain-short.md").read_text(encoding="utf-8")
    assert packed == personal.read_text(encoding="utf-8")


def test_every_relative_link_in_a_skill_or_agent_text_points_to_a_tracked_file():
    link = re.compile(r"\]\(([^)\s]+)\)")
    broken = []
    for path in texts():
        text = (PLUGIN / path).read_text(encoding="utf-8")
        text = re.sub(r"^```.*?^```", "", text, flags=re.DOTALL | re.MULTILINE)   # a fenced block = a made-up example
        for target in link.findall(text):
            if re.match(r"[a-z]+:", target) or target.startswith(("#", "/", "<", "$")):
                continue
            target = target.split("#", 1)[0]
            full = (Path(path).parent / target).as_posix()
            parts = []
            for piece in full.split("/"):
                if piece == "..":
                    if parts:
                        parts.pop()
                elif piece != ".":
                    parts.append(piece)
            name = "/".join(parts)
            if name not in tracked() and not any(t.startswith(name + "/") for t in tracked()):
                broken.append(f"{path} -> {target}")
    assert broken == []


# ---------- credits ----------

CREDIT = re.compile(r"based on|adapted from|from github\.com", re.IGNORECASE)
LICENCE_NAME = re.compile(r"LICENSE[\w-]*(?:\.txt)?")


def test_every_credit_comment_names_a_licence_file_that_exists():
    """A text copied or adapted from another project names its licence file (repo rules, CLAUDE.md)."""
    bad = []
    for path in texts():
        for comment in re.findall(r"<!--(.*?)-->", (PLUGIN / path).read_text(encoding="utf-8"), re.DOTALL):
            if not CREDIT.search(comment):
                continue
            names = LICENCE_NAME.findall(comment)
            here = PLUGIN / Path(path).parent
            if not names or any(not (here / n).exists() and not (PLUGIN / n).exists() for n in names):
                bad.append(path)
    assert bad == []


def test_clear_ticket_names_where_it_comes_from_and_its_licence():
    text = (PLUGIN / "skills" / "clear-ticket" / "SKILL.md").read_text(encoding="utf-8")
    assert "obra/superpowers" in text and "LICENSE-superpowers.txt" in text


# ---------- missing(): the check run on an installed copy ----------

def test_missing_names_exactly_the_absent_entries(tmp_path):
    for entry in check_pack.PACK[1:]:
        (tmp_path / entry).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / entry).write_text("x", encoding="utf-8")
    assert check_pack.missing(tmp_path) == [check_pack.PACK[0]]


def test_missing_on_an_empty_folder_names_every_entry(tmp_path):
    assert check_pack.missing(tmp_path) == list(check_pack.PACK)


def test_missing_on_this_repo_plugin_folder_is_empty():
    assert check_pack.missing(PLUGIN) == []



def test_prepare_home_sets_up_the_clone_like_a_set_up_laptop(tmp_path):
    """The clone has no settings.ini (gitignored): the check writes a made-up one and the pointer file."""
    clone, claude = tmp_path / "clone", tmp_path / "claude"
    clone.mkdir()
    claude.mkdir()
    check_pack.prepare_home(clone, claude, tmp_path / "made-up")
    settings = dict(line.split("=", 1) for line in
                    (clone / "settings.ini").read_text(encoding="utf-8").splitlines() if "=" in line)
    assert Path(settings["projects_folder"]).is_dir() and Path(settings["work_repos_folder"]).is_dir()
    assert Path(settings["projects_folder"]).parent == tmp_path / "made-up"
    assert Path(settings["brain_folder"]).parent == tmp_path / "made-up"          # never the real brain
    assert (claude / "ticket-flow-home.txt").read_text(encoding="utf-8") == str(clone)


# ---------- group 7 review: the parts of the install check that read Claude's output ----------

LISTING = json.dumps([  # the shape `claude plugin list --json` prints (seen 2026-12-15), made-up paths
    {"id": "other@somewhere", "version": "1.0.0", "scope": "user", "enabled": True,
     "installPath": "/scratch/plugins/cache/somewhere/other/1.0.0"},
    {"id": check_pack.PLUGIN_ID, "version": "0.3.0", "scope": "user", "enabled": True,
     "installPath": "/scratch/plugins/cache/work-assistant/ticket-flow/0.3.0"},
])


def test_installed_path_finds_ticket_flow_in_the_plugin_list():
    assert check_pack.installed_path(LISTING) == "/scratch/plugins/cache/work-assistant/ticket-flow/0.3.0"


@pytest.mark.parametrize("listing", ["not json", "{}", '{"id": "ticket-flow@work-assistant"}', "[]", '["x", 1]',
                                     json.dumps([{"id": "other@somewhere", "installPath": "/x"}])])
def test_installed_path_is_none_for_bad_or_other_output(listing):
    assert check_pack.installed_path(listing) is None


def test_the_scratch_setup_drops_the_real_session_start_folder(tmp_path):
    """Run from a Claude session, CLAUDE_PROJECT_DIR would make the installed door judge the real repo."""
    env = check_pack.scratch_env({"PATH": "/bin", "CLAUDE_PROJECT_DIR": "/real/repo"}, tmp_path)
    assert env == {"PATH": "/bin", "CLAUDE_CONFIG_DIR": str(tmp_path)}
