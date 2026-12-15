"""compare_mockup.py (setup rethink M23c): the mock-up and the real page at 1440x900, side by side, a difference
picture, the share of pixels that differ, 3 rounds at most; no Playwright = compare by eye."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "ticket-flow" / "skills" / "ui-standards" / "scripts" / "compare_mockup.py"
spec = importlib.util.spec_from_file_location("compare_mockup", SCRIPT)
compare_mockup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare_mockup)

PAGE = """<!doctype html><html><head><style>
:root {{ --bg: #101820; --box: #F2AA4C; }}
body {{ margin: 0; background: var(--bg); }}
.box {{ position: absolute; left: {left}px; top: 100px; width: 200px; height: 120px; background: var(--box); }}
</style></head><body><div class="box"></div></body></html>"""


def page(folder, name, left=100):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(PAGE.format(left=left), encoding="utf-8")
    return path


def has_browser():
    """Its own process: the e2e tests' event loop must not meet Playwright's sync API."""
    check = "from playwright.sync_api import sync_playwright as p\nwith p() as r: r.chromium.launch().close()"
    return subprocess.run([sys.executable, "-c", check], capture_output=True, timeout=120).returncode == 0


def run_script(*args):
    """The script as a command, the way Claude runs it (and away from the e2e tests' event loop)."""
    done = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          timeout=120)
    return done.returncode, done.stdout


needs_browser = pytest.mark.skipif(not has_browser(), reason="Playwright's Chromium is not installed here")


@needs_browser
def test_two_same_pages_differ_by_nothing(tmp_path):
    mockup = page(tmp_path, "design-system/mockup-home.html")
    real = page(tmp_path, "templates/home.html")
    code, out = run_script(mockup, real)
    assert code == 0
    assert "Round 1 of 3: 0.00% of the pixels differ." in out
    assert (tmp_path / "design-system" / "mockup-home-side-by-side.png").stat().st_size > 0
    assert (tmp_path / "design-system" / "mockup-home-difference.png").stat().st_size > 0


@needs_browser
def test_a_moved_box_differs(tmp_path):
    mockup = page(tmp_path, "design-system/mockup-home.html")
    real = page(tmp_path, "templates/home.html", left=400)
    code, out = run_script(mockup, real)
    assert code == 0
    share = float(out.split(": ", 1)[1].split("%", 1)[0])
    assert share > 0


def test_no_playwright_is_the_by_eye_line(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(compare_mockup, "load_playwright", lambda: None)
    mockup = page(tmp_path, "design-system/mockup-home.html")
    real = page(tmp_path, "templates/home.html")
    assert compare_mockup.main([str(mockup), str(real)]) == 0
    assert ("Compare by eye: open both files side by side and tell Claude what to change"
            in capsys.readouterr().out)
    assert not compare_mockup.rounds_file(mockup).exists()      # no round used


def test_a_browser_that_will_not_start_is_the_by_eye_line(tmp_path, capsys, monkeypatch):
    def broken(*_args):
        raise RuntimeError("Executable doesn't exist")
    monkeypatch.setattr(compare_mockup, "shoot_and_compare", broken)
    monkeypatch.setattr(compare_mockup, "load_playwright", lambda: object())
    mockup = page(tmp_path, "design-system/mockup-home.html")
    assert compare_mockup.main([str(mockup), str(page(tmp_path, "home.html"))]) == 0
    out = capsys.readouterr().out
    assert "Executable doesn't exist" in out
    assert "Compare by eye" in out
    assert not compare_mockup.rounds_file(mockup).exists()


def test_the_fourth_round_is_refused(tmp_path, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr(compare_mockup, "load_playwright", lambda: object())
    monkeypatch.setattr(compare_mockup, "shoot_and_compare",
                        lambda *args: calls.append(args) or (0.5, b"side", b"diff"))
    mockup = page(tmp_path, "design-system/mockup-home.html")
    real = page(tmp_path, "home.html")
    for round_number in (1, 2, 3):
        assert compare_mockup.main([str(mockup), str(real)]) == 0
        assert f"Round {round_number} of 3: 50.00% of the pixels differ." in capsys.readouterr().out
    assert compare_mockup.main([str(mockup), str(real)]) == 1
    out = capsys.readouterr().out
    assert "3 compare rounds are done" in out
    assert len(calls) == 3


def test_a_missing_file_is_named(tmp_path, capsys):
    mockup = page(tmp_path, "design-system/mockup-home.html")
    assert compare_mockup.main([str(mockup), str(tmp_path / "nope.html")]) == 1
    assert "nope.html" in capsys.readouterr().out


def test_an_address_is_kept_as_it_is(tmp_path):
    assert compare_mockup.page_address("http://127.0.0.1:5050/") == "http://127.0.0.1:5050/"
    file = page(tmp_path, "home.html")
    assert compare_mockup.page_address(str(file)) == file.resolve().as_uri()


def test_the_round_file_sits_next_to_the_mockup(tmp_path):
    mockup = tmp_path / "design-system" / "mockup-home.html"
    assert compare_mockup.rounds_file(mockup).parent == mockup.parent
