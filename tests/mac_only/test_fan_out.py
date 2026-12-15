"""fan_out.py: one fresh `claude -p` per item. The runner is always a fake here: no test starts Claude."""
import json
import logging
from pathlib import Path

import pytest

import fan_out

ROOT = Path(__file__).resolve().parents[2]
LOG = logging.getLogger("fan_out_test")


class FakeClaude:
    """Stands in for one `claude -p` run. answers: item text -> list of answers, one per call (an Exception fails)."""

    def __init__(self, answers=None, default="Summary: fine. Mood: calm."):
        self.answers = {key: list(value) for key, value in (answers or {}).items()}
        self.default = default
        self.calls = []

    def __call__(self, prompt, tools):
        self.calls.append((prompt, tools))
        for item, queue in self.answers.items():
            if item in prompt and queue:
                answer = queue.pop(0)
                if isinstance(answer, Exception):
                    raise answer
                return answer
        return self.default


def items(n):
    return [f"made-up note number {i}" for i in range(1, n + 1)]


def test_every_item_gets_its_own_result_file_and_the_count_line(tmp_path):
    claude = FakeClaude()
    report = fan_out.fan_out(items(5), "Sum up this note.", tmp_path / "results", run=claude, log=LOG)
    assert report.count_line() == "5 in, 5 done"
    assert len(list((tmp_path / "results").glob("*.md"))) == 5
    assert len(claude.calls) == 5
    for prompt, _tools in claude.calls:                      # each run sees one item only
        assert sum(item in prompt for item in items(5)) == 1


def test_a_rerun_skips_the_items_already_done(tmp_path):
    out = tmp_path / "results"
    fan_out.fan_out(items(3), "Sum up this note.", out, run=FakeClaude(), log=LOG)
    claude = FakeClaude()
    report = fan_out.fan_out(items(5), "Sum up this note.", out, run=claude, log=LOG)
    assert len(claude.calls) == 2
    assert report.count_line() == "5 in, 5 done"


def test_a_failed_item_is_tried_once_more_then_listed(tmp_path):
    claude = FakeClaude({"number 2": [RuntimeError("crashed"), "Summary: ok"],
                         "number 4": [RuntimeError("crashed"), RuntimeError("crashed again")]})
    report = fan_out.fan_out(items(5), "Sum up this note.", tmp_path / "results", run=claude, log=LOG)
    assert report.count_line() == "5 in, 4 done, 1 failed: made-up note number 4"
    assert (tmp_path / "results" / "failed.txt").read_text(encoding="utf-8").splitlines() == ["made-up note number 4"]
    assert len(claude.calls) == 7                            # 5 + one more try for each failure


def test_an_answer_missing_a_part_counts_as_failed(tmp_path):
    claude = FakeClaude({"number 1": ["Summary: only half", "Summary: still half"]})
    report = fan_out.fan_out(items(2), "Sum up this note.", tmp_path / "results", run=claude, log=LOG,
                             parts=["Summary:", "Mood:"])
    assert report.count_line() == "2 in, 1 done, 1 failed: made-up note number 1"


def test_no_tools_by_default_and_the_named_ones_otherwise(tmp_path):
    claude = FakeClaude()
    fan_out.fan_out(items(1), "Sum up.", tmp_path / "a", run=claude, log=LOG)
    fan_out.fan_out(items(1), "Sum up.", tmp_path / "b", run=claude, log=LOG, tools="Read")
    assert [tools for _prompt, tools in claude.calls] == ["", "Read"]


def test_judges_run_fresh_and_show_where_they_differ(tmp_path):
    claude = FakeClaude({"number 1": ["Mood: calm", "Mood: calm", "Mood: tense"]})
    report = fan_out.fan_out(items(1), "Judge.", tmp_path / "results", run=claude, log=LOG, judges=3)
    assert len(claude.calls) == 3
    differ = list((tmp_path / "results").glob("*.differ.md"))
    assert len(differ) == 1 and "Mood: tense" in differ[0].read_text(encoding="utf-8")
    assert report.count_line() == "1 in, 1 done"


def test_items_come_from_lines_or_a_json_list(tmp_path):
    lines = tmp_path / "list.txt"
    lines.write_text("first\n\nsecond\n", encoding="utf-8")
    listed = tmp_path / "list.json"
    listed.write_text(json.dumps(["one", "two", "three"]), encoding="utf-8")
    assert fan_out.read_items(lines) == ["first", "second"]
    assert fan_out.read_items(listed) == ["one", "two", "three"]


def test_the_real_runner_asks_claude_with_no_tools_and_no_connectors(monkeypatch):
    seen = {}

    class Done:
        returncode, stdout, stderr = 0, json.dumps({"result": "an answer", "is_error": False}), ""

    def fake_run(command, **kwargs):
        seen["command"], seen["env"], seen["input"] = command, kwargs["env"], kwargs["input"]
        return Done()

    monkeypatch.setattr(fan_out.subprocess, "run", fake_run)
    assert fan_out.claude_once("the prompt", "") == "an answer"
    assert seen["command"][:2] == ["claude", "-p"] and seen["command"][seen["command"].index("--tools") + 1] == ""
    assert seen["env"]["ENABLE_CLAUDEAI_MCP_SERVERS"] == "false"
    assert seen["input"] == "the prompt"


def test_the_real_runner_raises_on_an_error_answer(monkeypatch):
    class Failed:
        returncode, stdout, stderr = 1, json.dumps({"result": "usage limit", "is_error": True}), ""

    monkeypatch.setattr(fan_out.subprocess, "run", lambda *a, **k: Failed())
    with pytest.raises(RuntimeError, match="usage limit"):
        fan_out.claude_once("the prompt", "")


def test_job_kit_copy_is_the_tested_one():
    """job_kit.py is copied unchanged (project-standards.md); its tests run in tools/test_job_kit.py."""
    assert (ROOT / "mac-only" / "PYTHON_UTILS" / "job_kit.py").read_bytes() == (ROOT / "tools" / "job_kit.py").read_bytes()
