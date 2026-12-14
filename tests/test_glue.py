"""glue.py: script/src becomes one file in script/standalone (setup rethink M30).

Every test builds a made-up ticket folder with a made-up script/src (two modules, job_kit.py and main.py) and
its tests in script/tests. job_kit.py and test_job_kit.py are the project's own copies (tools/). Made-up names only.
"""
import importlib.util
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "ticket-flow" / "scripts"
TODAY = date(2026, 12, 14)
HEADER = ("# Made by glue.py from script/src on 2026-12-14. "
          "Do not edit by hand: change src, then glue again.")


def load():
    """Import glue.py from its file (Claude runs it as a script, it is not on the import path)."""
    spec = importlib.util.spec_from_file_location("glue", SCRIPTS / "glue.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


glue = load()

SUMS = '''"""Small sums."""
import math


def total(values):
    return math.fsum(values)
'''

REPORT = '''from __future__ import annotations

import csv
from pathlib import Path

from sums import total


def read_amounts(path: Path) -> list[float]:
    with open(path, newline="", encoding="utf-8") as handle:
        return [float(row["amount"]) for row in csv.DictReader(handle)]


def summary(path: Path) -> str:
    return f"total={total(read_amounts(path)):.2f}"


if __name__ == "__main__":
    raise SystemExit("report.py is not run on its own")
'''

MAIN = '''import sys
from pathlib import Path

from job_kit import JobKit
from report import summary

kit = JobKit("demo_sums")
log = kit.log


def main():
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.write_text(summary(source) + "\\n", encoding="utf-8")
    log.info("wrote %s", out)


if __name__ == "__main__":
    kit.run(main)
'''

TEST_REPORT = '''from report import summary


def test_summary_adds_the_amounts(tmp_path):
    source = tmp_path / "amounts.csv"
    source.write_text("amount\\n1.5\\n2\\n", encoding="utf-8")
    assert summary(source) == "total=3.50"
'''

TEST_MAIN = '''import sys

import main


def test_main_writes_the_summary(tmp_path, monkeypatch):
    source, out = tmp_path / "in.csv", tmp_path / "out.txt"
    source.write_text("amount\\n4\\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", str(source), str(out)])
    main.main()
    assert out.read_text(encoding="utf-8") == "total=4.00\\n"
'''


def make_ticket(tmp_path, name="DEMO-7", **extra):
    """A made-up ticket folder: script/src, script/tests, script/pytest.ini. extra = more src files."""
    folder = tmp_path / name
    src, tests = folder / "script" / "src", folder / "script" / "tests"
    src.mkdir(parents=True)
    tests.mkdir()
    files = {"sums.py": SUMS, "report.py": REPORT, "main.py": MAIN}
    files.update(extra)
    for file_name, text in files.items():
        if text is not None:
            (src / file_name).write_text(text, encoding="utf-8")
    (src / "job_kit.py").write_text((ROOT / "tools" / "job_kit.py").read_text(encoding="utf-8"), encoding="utf-8")
    (tests / "test_job_kit.py").write_text((ROOT / "tools" / "test_job_kit.py").read_text(encoding="utf-8"),
                                           encoding="utf-8")
    (tests / "test_report.py").write_text(TEST_REPORT, encoding="utf-8")
    (tests / "test_main.py").write_text(TEST_MAIN, encoding="utf-8")
    (folder / "script" / "pytest.ini").write_text("[pytest]\npythonpath = src\n", encoding="utf-8")
    return folder


# ---------- the glued file ----------

def test_glue_writes_one_file_named_after_the_ticket_folder(tmp_path):
    folder = make_ticket(tmp_path)
    out = glue.write_glued(folder, today=TODAY)
    assert out == folder / "script" / "standalone" / "demo_7.py"
    assert out.is_file()
    assert sorted(p.name for p in out.parent.iterdir()) == ["demo_7.py"]


def test_the_glued_file_starts_with_the_header_then_future_imports(tmp_path):
    lines = glue.write_glued(make_ticket(tmp_path), today=TODAY).read_text(encoding="utf-8").splitlines()
    assert lines[0] == HEADER
    first_code = next(line for line in lines[1:] if line.strip() and not line.startswith("#"))
    assert first_code == "from __future__ import annotations"


def test_imports_are_hoisted_once_each_and_local_ones_dropped(tmp_path):
    text = glue.write_glued(make_ticket(tmp_path), today=TODAY).read_text(encoding="utf-8")
    lines = text.splitlines()
    for line in ("import sys", "import math", "import csv", "from pathlib import Path", "import logging"):
        assert lines.count(line) == 1, line
    for local in ("from sums import", "from report import", "from job_kit import"):
        assert not [line for line in lines if line.startswith(local)], local     # job_kit's docstring has one
    assert text.count("from __future__") == 1


def test_modules_come_in_dependency_order_main_last(tmp_path):
    text = glue.write_glued(make_ticket(tmp_path), today=TODAY).read_text(encoding="utf-8")
    places = [text.index(f"# ---- from {name}.py ----") for name in ("sums", "report", "main")]
    assert places == sorted(places)
    assert text.index("# ---- from job_kit.py ----") < text.index("# ---- from main.py ----")
    assert text.rstrip().endswith("kit.run(main)")


def test_only_mains_run_block_is_kept(tmp_path):
    text = glue.write_glued(make_ticket(tmp_path), today=TODAY).read_text(encoding="utf-8")
    assert text.splitlines().count('if __name__ == "__main__":') == 1             # job_kit's docstring has one
    assert "report.py is not run on its own" not in text


def test_a_second_glue_gives_the_same_file(tmp_path):
    folder = make_ticket(tmp_path)
    first = glue.write_glued(folder, today=TODAY).read_bytes()
    second = glue.write_glued(folder, today=TODAY).read_bytes()
    assert first == second


def test_test_files_in_src_are_not_glued(tmp_path):
    folder = make_ticket(tmp_path, **{"test_sums.py": "from sums import total\n\n\ndef test_x():\n"
                                                     "    assert total([1]) == 1\n",
                                      "conftest.py": "import pytest\n"})
    text = glue.write_glued(folder, today=TODAY).read_text(encoding="utf-8")
    assert "def test_x" not in text
    assert "# ---- from conftest.py ----" not in text


def test_the_glued_file_runs_alone_on_a_made_up_input(tmp_path):
    out = glue.write_glued(make_ticket(tmp_path), today=TODAY)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "in.csv").write_text("amount\n1.25\n2.75\n", encoding="utf-8")
    done = subprocess.run([sys.executable, str(out), "in.csv", "out.txt"], cwd=elsewhere,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert (elsewhere / "out.txt").read_text(encoding="utf-8") == "total=4.00\n"
    assert (elsewhere / "logs" / "demo_sums.log").is_file()


# ---------- refusals: one plain line, nothing written ----------

def refused(folder, *words):
    with pytest.raises(glue.GlueError) as caught:
        glue.write_glued(folder, today=TODAY)
    message = str(caught.value)
    for word in words:
        assert word in message, message
    assert not (folder / "script" / "standalone").exists()
    return message


def test_import_of_a_local_module_is_refused(tmp_path):
    folder = make_ticket(tmp_path, **{"main.py": MAIN.replace("from report import summary", "import report")
                                      .replace("summary(source)", "report.summary(source)")})
    refused(folder, "main.py", "import report", "from report import <name>")


def test_a_relative_import_is_refused(tmp_path):
    folder = make_ticket(tmp_path, **{"report.py": REPORT.replace("from sums import total",
                                                                  "from .sums import total")})
    refused(folder, "report.py", "relative", "from sums import <name>")


def test_the_same_top_level_name_in_two_modules_is_refused(tmp_path):
    folder = make_ticket(tmp_path, **{"report.py": REPORT + "\n\ndef total(values):\n    return 0\n"})
    refused(folder, "total", "report.py", "sums.py")


def test_an_import_cycle_is_refused(tmp_path):
    folder = make_ticket(tmp_path, **{"sums.py": SUMS.replace("import math", "import math\n\nfrom report "
                                                                             "import summary")})
    refused(folder, "cycle", "report", "sums")


def test_no_main_py_is_refused(tmp_path):
    refused(make_ticket(tmp_path, **{"main.py": None}), "main.py")


def test_a_name_that_main_py_does_not_have_is_refused(tmp_path):
    folder = make_ticket(tmp_path, **{"main.py": MAIN.replace("from report import summary",
                                                              "from report import summary, missing")})
    refused(folder, "missing", "report.py")


def test_a_renamed_local_import_is_refused(tmp_path):
    folder = make_ticket(tmp_path, **{"main.py": MAIN.replace("from report import summary",
                                                              "from report import summary as make")
                                      .replace("summary(source)", "make(source)")})
    refused(folder, "summary as make", "main.py")


def test_a_local_module_named_like_a_python_module_is_refused(tmp_path):
    folder = make_ticket(tmp_path, **{"json.py": "VALUE = 1\n"})
    refused(folder, "json.py", "rename")


def test_a_local_import_inside_a_function_is_refused(tmp_path):
    folder = make_ticket(tmp_path, **{"main.py": MAIN.replace("def main():\n",
                                                              "def main():\n    from sums import total\n")})
    refused(folder, "main.py", "top")


def test_a_missing_ticket_folder_is_a_plain_error(tmp_path):
    with pytest.raises(glue.GlueError) as caught:
        glue.write_glued(tmp_path / "NOPE-1", today=TODAY)
    assert "NOPE-1" in str(caught.value)
    assert not (tmp_path / "NOPE-1").exists()


def test_a_ticket_without_script_src_is_a_plain_error(tmp_path):
    folder = tmp_path / "DEMO-8"
    (folder / "script").mkdir(parents=True)
    with pytest.raises(glue.GlueError) as caught:
        glue.write_glued(folder, today=TODAY)
    assert "script/src" in str(caught.value)
    assert not (folder / "script" / "standalone").exists()


def test_a_locked_target_keeps_the_old_file_and_leaves_nothing_half_written(tmp_path, monkeypatch):
    folder = make_ticket(tmp_path)
    out = glue.write_glued(folder, today=TODAY)
    out.write_text("old glued file\n", encoding="utf-8")

    def locked(*args):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(glue.os, "replace", locked)
    with pytest.raises(glue.GlueError) as caught:
        glue.write_glued(folder, today=TODAY)
    assert "demo_7.py" in str(caught.value) and "close" in str(caught.value).lower()
    assert out.read_text(encoding="utf-8") == "old glued file\n"
    assert sorted(p.name for p in out.parent.iterdir()) == ["demo_7.py"]


# ---------- the command line ----------

def test_main_glues_and_says_where(tmp_path, capsys):
    folder = make_ticket(tmp_path)
    assert glue.main([str(folder)], today=TODAY) == 0
    assert "demo_7.py" in capsys.readouterr().out


def test_main_refusal_is_exit_1_with_the_reason(tmp_path, capsys):
    assert glue.main([str(tmp_path / "NOPE-1")], today=TODAY) == 1
    assert "NOPE-1" in capsys.readouterr().err


# ---------- the same tests on the glued file ----------

def counts(text):
    return [line for line in text.splitlines() if line.startswith(("src:", "glued:"))]


def test_check_runs_the_same_tests_on_src_and_on_the_glued_file(tmp_path, capsys):
    folder = make_ticket(tmp_path)
    assert glue.main([str(folder), "--check"], today=TODAY) == 0
    shown = counts(capsys.readouterr().out)
    assert shown == ["src: 9 passed", "glued: 9 passed"]      # 7 job_kit + report + main


def test_a_glued_file_with_a_broken_function_makes_the_glued_run_red(tmp_path, capsys):
    folder = make_ticket(tmp_path)
    out = glue.write_glued(folder, today=TODAY)
    broken = out.parent / "broken.py"
    broken.write_text(out.read_text(encoding="utf-8").replace("return math.fsum(values)", "return 0.0"),
                      encoding="utf-8")
    assert glue.check(folder, broken) == 1
    shown = counts(capsys.readouterr().out)
    assert shown[0] == "src: 9 passed"
    assert shown[1].startswith("glued: ") and "failed" in shown[1]


def test_the_glued_run_reaches_the_glued_code_not_src(tmp_path, capsys):
    """A src module broken AFTER the glue: src run red, glued run still green (it never imports src)."""
    folder = make_ticket(tmp_path)
    out = glue.write_glued(folder, today=TODAY)
    (folder / "script" / "src" / "sums.py").write_text(SUMS.replace("math.fsum(values)", "-1"), encoding="utf-8")
    assert glue.check(folder, out) == 1
    shown = counts(capsys.readouterr().out)
    assert shown[0].startswith("src: ") and "failed" in shown[0]
    assert shown[1] == "glued: 9 passed"


# ---------- review round 1 ----------

def test_a_package_folder_in_src_is_refused(tmp_path):
    """A folder of modules in src would be left out of the glued file, and the glued run would still find it."""
    folder = make_ticket(tmp_path, **{"report.py": REPORT.replace("from sums import total",
                                                                  "from sums import total\nfrom helpers import parse")})
    (folder / "script" / "src" / "helpers").mkdir()
    (folder / "script" / "src" / "helpers" / "__init__.py").write_text("def parse(x):\n    return x\n",
                                                                         encoding="utf-8")
    refused(folder, "helpers", "folder")


def test_a_pycache_folder_in_src_is_not_a_package(tmp_path):
    folder = make_ticket(tmp_path)
    (folder / "script" / "src" / "__pycache__").mkdir()
    (folder / "script" / "src" / "__pycache__" / "sums.cpython-310.pyc").write_bytes(b"made up")
    assert glue.write_glued(folder, today=TODAY).name == "demo_7.py"


def test_a_dot_for_the_ticket_folder_still_names_the_file_after_it(tmp_path, monkeypatch):
    folder = make_ticket(tmp_path)
    monkeypatch.chdir(folder)
    assert glue.main(["."], today=TODAY) == 0
    assert sorted(p.name for p in (folder / "script" / "standalone").iterdir()) == ["demo_7.py"]


class Done:
    def __init__(self, returncode, stdout):
        self.returncode, self.stdout, self.stderr = returncode, stdout, ""


def test_a_python_without_pytest_says_which_python_to_use(tmp_path, caplog):
    folder = make_ticket(tmp_path)
    out = glue.write_glued(folder, today=TODAY)

    def no_pytest(command, **kwargs):
        return Done(1, f"{command[0]}: No module named pytest\n")

    assert glue.check(folder, out, run=no_pytest) == 1
    said = caplog.text
    assert "pytest" in said and sys.executable in said
    assert "fix src first" not in said


def test_a_red_check_logs_the_reason(tmp_path, caplog):
    folder = make_ticket(tmp_path)
    out = glue.write_glued(folder, today=TODAY)
    broken = out.parent / "broken.py"
    broken.write_text(out.read_text(encoding="utf-8").replace("return math.fsum(values)", "return 0.0"),
                      encoding="utf-8")
    assert glue.check(folder, broken) == 1
    assert [r for r in caplog.records if r.levelname == "ERROR" and "glued file fails" in r.getMessage()]


def test_a_check_with_no_tests_says_so_on_stderr(tmp_path, capsys):
    folder = make_ticket(tmp_path)
    for test_file in (folder / "script" / "tests").iterdir():
        test_file.unlink()
    assert glue.main([str(folder), "--check"], today=TODAY) == 1
    assert "no tests" in capsys.readouterr().err.lower()


def test_a_test_run_that_hangs_stops_with_a_plain_line(tmp_path, caplog):
    folder = make_ticket(tmp_path)
    out = glue.write_glued(folder, today=TODAY)

    def hangs(command, **kwargs):
        assert kwargs.get("timeout"), "the test run has no time limit"
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    assert glue.check(folder, out, run=hangs) == 1
    assert "minutes" in caplog.text and "input" in caplog.text


# ---------- review round 2 ----------

def test_a_python_without_a_package_the_script_uses_says_which_python_to_use(tmp_path, caplog):
    folder = make_ticket(tmp_path)
    out = glue.write_glued(folder, today=TODAY)

    def no_package(command, **kwargs):
        return Done(2, "E   ModuleNotFoundError: No module named 'madeuplib'\n1 error in 0.10s\n")

    assert glue.check(folder, out, run=no_package) == 1
    said = caplog.text
    assert "madeuplib" in said and sys.executable in said
    assert "fix src first" not in said


def test_the_reason_comes_after_the_counts_when_piped(tmp_path):
    folder = make_ticket(tmp_path, **{"sums.py": SUMS.replace("math.fsum(values)", "-1")})
    done = subprocess.run([sys.executable, str(SCRIPTS / "glue.py"), str(folder), "--check"],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
    assert done.returncode == 1
    assert done.stdout.index("src: ") < done.stdout.index("fix src first")
