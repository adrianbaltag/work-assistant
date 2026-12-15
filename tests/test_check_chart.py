"""check_chart.py (setup rethink M24a): the 7 checks on a flowchart page. Each failure names the box or arrow.

The good chart is the skill's own template: it must pass. Each bad chart is the template with one thing broken.
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "ticket-flow" / "skills" / "flowchart" / "scripts" / "check_chart.py"
TEMPLATE = (ROOT / "ticket-flow" / "skills" / "flowchart" / "template.html").read_text(encoding="utf-8")
spec = importlib.util.spec_from_file_location("check_chart", SCRIPT)
check_chart = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_chart)


def problems(text):
    return check_chart.problems(text)


def lines_of(found, check):
    return [line for line in found if line.startswith(f"check {check} ")]


def test_the_template_passes():
    assert problems(TEMPLATE) == []


# ---------- check 1: the chart map = the drawing ----------

def test_a_box_drawn_but_not_in_the_map():
    found = lines_of(problems(TEMPLATE.replace("  log     | step     | col 2, row 1 | Write to the log\n", "")), 1)
    assert any("'log'" in line and "not in the chart map" in line for line in found)


def test_a_box_in_the_map_but_not_drawn():
    text = TEMPLATE.replace("Arrows:", "  spare   | step     | col 0, row 3 | Spare box\nArrows:", 1)
    found = lines_of(problems(text), 1)
    assert any("'spare'" in line and "not drawn" in line for line in found)


def test_an_arrow_drawn_but_not_in_the_map():
    found = lines_of(problems(TEMPLATE.replace("  log -> done\n", "")), 1)
    assert any("log -> done" in line and "not in the chart map" in line for line in found)


def test_a_box_with_other_words_than_the_map():
    found = lines_of(problems(TEMPLATE.replace(">Open a ticket</text>", ">Open a case</text>")), 1)
    assert any("'ticket'" in line and "Open a case" in line for line in found)


def test_an_arrow_label_missing_from_the_drawing():
    found = lines_of(problems(TEMPLATE.replace('y="186">No</text>', 'y="186"></text>')), 1)
    assert any("crit -> log" in line and "'No'" in line for line in found)


def test_no_chart_map_at_all():
    found = lines_of(problems(TEMPLATE.replace("CHART MAP.", "NOTES.")), 1)
    assert found and "no CHART MAP" in found[0]


# ---------- check 2: no two boxes overlap ----------

def test_two_boxes_overlap():
    text = TEMPLATE.replace('<rect x="500" y="170"', '<rect x="400" y="170"')
    found = lines_of(problems(text), 2)
    assert any("'crit'" in line and "'log'" in line for line in found)


# ---------- check 3: no arrow through a box ----------

def test_an_arrow_through_two_boxes():
    text = TEMPLATE.replace('d="M600 226V478H464"', 'd="M500 198H360V446"')
    found = lines_of(problems(text), 3)
    assert any("log -> done" in line and "'crit'" in line for line in found)
    assert any("log -> done" in line and "'ticket'" in line for line in found)


def test_an_arrow_touching_its_own_boxes_passes():
    assert lines_of(problems(TEMPLATE), 3) == []


# ---------- check 4: the legend ----------

def test_a_legend_role_no_box_uses():
    text = TEMPLATE.replace('<li><span class="swatch step"></span>Step</li>',
                            '<li><span class="swatch step"></span>Step</li><li><span class="swatch wait"></span>Wait</li>')
    found = lines_of(problems(text), 4)
    assert any("'wait'" in line for line in found)


def test_a_used_role_missing_from_the_legend():
    found = lines_of(problems(TEMPLATE.replace('<li><span class="swatch decision"></span>Decision</li>', "")), 4)
    assert any("'decision'" in line and "crit" in line for line in found)


def test_more_than_4_roles():
    text = (TEMPLATE.replace('class="node step" id="n-log"', 'class="node wait" id="n-log"')
            .replace('class="node step" id="n-ticket"', 'class="node error" id="n-ticket"')
            .replace('class="node ends" id="n-done"', 'class="node data" id="n-done"'))
    found = lines_of(problems(text), 4)
    assert any("5 roles" in line for line in found)


# ---------- check 5: words ----------

def test_too_many_words_in_a_box():
    text = TEMPLATE.replace("Alarm comes in", "When a new alarm comes in here")
    found = lines_of(problems(text), 5)
    assert any("'start'" in line and "7 words" in line for line in found)


def test_too_many_words_on_an_arrow():
    text = TEMPLATE.replace("crit -> ticket | Yes", "crit -> ticket | Yes it is critical")
    text = text.replace('y="272">Yes</text>', 'y="272">Yes it is critical</text>')
    found = lines_of(problems(text), 5)
    assert any("crit -> ticket" in line and "4 words" in line for line in found)


def test_an_empty_box():
    text = TEMPLATE.replace("start   | ends     | col 1, row 0 | Alarm comes in", "start   | ends     | col 1, row 0 |")
    found = lines_of(problems(text.replace(">Alarm comes in</text>", "></text>")), 5)
    assert any("'start'" in line and "0 words" in line for line in found)


# ---------- check 6: no link outside the file ----------

def test_a_stylesheet_from_outside():
    text = TEMPLATE.replace("<style>", '<link rel="stylesheet" href="https://example.com/look.css">\n<style>', 1)
    found = lines_of(problems(text), 6)
    assert any("https://example.com/look.css" in line for line in found)


def test_a_picture_from_outside_in_css():
    text = TEMPLATE.replace("body{margin:0;", "body{background-image:url('pics/bg.png');margin:0;", 1)
    found = lines_of(problems(text), 6)
    assert any("pics/bg.png" in line for line in found)


def test_the_arrow_marker_inside_the_file_passes():
    assert 'url(#arrow)' in TEMPLATE
    assert lines_of(problems(TEMPLATE), 6) == []


# ---------- check 7: no secret shapes ----------

def test_a_token_in_a_box_is_named():
    token = "ghp_" + "abcdefghij" * 3
    text = TEMPLATE.replace(">Done</text>", f">{token}</text>").replace("| Done\n", f"| {token}\n")
    found = lines_of(problems(text), 7)
    assert found and "'done'" in found[0] and "a token" in found[0]
    assert token not in found[0]                       # the secret itself is never repeated


def test_a_token_elsewhere_in_the_file():
    token = "xoxp-" + "1234567890" * 2
    text = TEMPLATE.replace("<footer>", f"<footer>{token} ", 1)
    found = lines_of(problems(text), 7)
    assert found and "a token" in found[0]


# ---------- the command ----------

def test_command_on_a_good_chart(tmp_path, capsys):
    chart = tmp_path / "good.html"
    chart.write_text(TEMPLATE, encoding="utf-8")
    assert check_chart.main([str(chart)]) == 0
    assert "all 7 checks passed" in capsys.readouterr().out


def test_command_on_a_bad_chart(tmp_path, capsys):
    chart = tmp_path / "bad.html"
    chart.write_text(TEMPLATE.replace("Alarm comes in", "When a new alarm comes in here"), encoding="utf-8")
    assert check_chart.main([str(chart)]) == 1
    out = capsys.readouterr().out
    assert "check 5 " in out and "'start'" in out


def test_command_on_a_missing_file(tmp_path, capsys):
    assert check_chart.main([str(tmp_path / "nope.html")]) == 1
    assert "not found" in capsys.readouterr().out


def test_picture_without_playwright_says_look_yourself(tmp_path, capsys, monkeypatch):
    chart = tmp_path / "good.html"
    chart.write_text(TEMPLATE, encoding="utf-8")
    monkeypatch.setattr(check_chart, "load_playwright", lambda: None)
    assert check_chart.main([str(chart), "--picture"]) == 0
    assert "ask the engineer to open" in capsys.readouterr().out
