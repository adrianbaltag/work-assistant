"""Small text on the page must be easy to read: WCAG AA, at least 4.5:1 against what is behind it.

The colours are the new look's (redesign M8): the approved mock-up, design-system/mockup-index.html.

The test reads static/app.css itself, so it checks the colours the page really uses. Each case names
the text's rule and the backgrounds under it, bottom first. A see-through background (8-digit hex)
is mixed with the one under it, the way the browser does.
"""
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CSS = (REPO / "static" / "app.css").read_text(encoding="utf-8")
AA = 4.5


def parse_rules(css):
    """Map each selector to its declarations. Later rules win, like in the browser."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules = {}
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        decls = {}
        for part in body.split(";"):
            if ":" in part:
                prop, val = part.split(":", 1)
                decls[prop.strip()] = val.strip()
        for sel in selectors.split(","):
            rules.setdefault(sel.strip(), {}).update(decls)
    return rules


RULES = parse_rules(CSS)
ROOT = RULES[":root"]


def value(selector, prop):
    """The colour (hex) a rule sets for prop. var(--x) is looked up in the rule first, then in :root."""
    own = RULES[selector]
    text = own[prop]
    for _ in range(5):                                  # a token may point to another token
        text = re.sub(r"var\((--[\w-]+)\)", lambda m: own.get(m.group(1), ROOT[m.group(1)]), text)
    found = re.search(r"#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?\b", text)
    assert found, f"{selector} {prop} has no hex colour: {text}"
    return found.group(0)


def mix(top, under):
    """A see-through colour (#RRGGBBAA) painted over a solid one."""
    if len(top) == 7:
        return top
    alpha = int(top[7:9], 16) / 255
    return "#" + "".join(
        f"{round(int(top[i:i + 2], 16) * alpha + int(under[i:i + 2], 16) * (1 - alpha)):02X}" for i in (1, 3, 5))


def luminance(hex_colour):
    def channel(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a, b):
    light, dark = sorted([luminance(a), luminance(b)], reverse=True)
    return (light + 0.05) / (dark + 0.05)


def behind(*layers):
    """The colour you see after painting each background over the one before it."""
    colour = value(*layers[0])
    for layer in layers[1:]:
        colour = mix(value(*layer), colour)
    return colour


def winner(*candidates):
    """The first (selector, prop) that the CSS really has: a specific hover rule beats the general one."""
    for selector, prop in candidates:
        if prop in RULES.get(selector, {}):
            return selector, prop
    raise AssertionError(f"none of these rules exist: {candidates}")


ROW, HOVERED_ROW = (".plist", "background"), (".prow-wrap:hover", "background")
BOX, CARD = (".box", "background"), (".modal", "background")
SLACK_LIST, SLACK_HOVER = (".slack-dd", "background"), (".dd-item:hover", "background")
PAGE, SIDE = ("body", "background"), (".side", "background")
TODO_CARD, TODO_HEAD = (".tcard", "background"), (".thead", "background")
ON_A_ROW = [("on a row", [ROW]), ("on a hovered row", [ROW, HOVERED_ROW])]


def on_rows(name, text, *over):
    """The same words on a row and on a hovered row. over = see-through fills between the row and the words."""
    return [(f"{name} {where}", text, [*under, *over]) for where, under in ON_A_ROW]


CASES = [
    # the dashboard list
    *on_rows("active status", (".st-active", "--c"), (".st-active", "--c-bg")),
    *on_rows("pending status", (".st-pending", "--c"), (".st-pending", "--c-bg")),
    *on_rows("idea status", (".st-idea", "--c"), (".st-idea", "--c-bg")),
    *on_rows("priority word", (".prio", "color")),
    *on_rows("critical priority", (".pr-critical", "color")),
    *on_rows("Jira key and git line", (".pjira", "color")),
    *on_rows("notes are behind label", (".behind", "color"), (".behind", "background")),
    *on_rows("milestone number", (".mnum", "color")),
    *on_rows("blocker tag", (".by", "color")),
    *on_rows("updated time", (".ago", "color")),
    *on_rows("gone-quiet time", (".ago.q", "color")),
    *on_rows("In progress label", (".wait", "color")),
    *on_rows("Complete button", (".go", "color"), (".go", "background")),
    ("Complete button on a row, hovered", ("button.pend:hover .go", "color"), [("button.pend:hover .go", "background")]),
    ("list footer", (".pfoot", "color"), [ROW]),
    ("header label of the list", (".lbl", "color"), [(".prow.head", "background")]),
    # the line under the page title
    ("critical count in the summary", (".summary .s-critical", "color"), [PAGE]),
    ("pending count in the summary", (".summary .s-pending", "color"), [PAGE]),
    ("gone quiet count in the summary", (".summary .s-quiet", "color"), [PAGE]),
    ("ready count in the summary", (".summary .s-active", "color"), [PAGE]),
    ("date above the page title", (".date", "color"), [PAGE]),
    # buttons
    ("main button", (".btn.primary", "color"), [(".btn.primary", "background")]),
    ("main button, hovered", (".btn.primary", "color"), [(".btn.primary:where(:not([disabled])):hover", "background")]),
    ("Ask Claude button", (".btn.claude", "color"), [PAGE, (".btn.claude", "background")]),
    ("Delete button", (".btn.danger", "color"), [CARD, (".btn", "background")]),
    ("Delete button, hovered", (".btn.danger", "color"), [CARD, (".btn.danger:where(:not([disabled])):hover", "background")]),
    ("Move to Completed button", (".btn.complete", "color"), [(".btn.complete", "background")]),
    ("Move to Completed button, hovered", (".btn.complete", "color"),
     [(".btn.complete:where(:not([disabled])):hover", "background")]),
    ("Yes, delete button", (".btn.danger.solid", "color"), [(".btn.danger.solid", "background")]),
    ("Yes, delete button, hovered", (".btn.danger.solid", "color"),
     [(".btn.danger.solid:where(:not([disabled])):hover", "background")]),
    ("link button", (".linkbtn", "color"), [BOX]),
    # the card
    ("error in the Note box", (".err", "color"), [BOX]),
    ("hint under a field", (".hint", "color"), [CARD]),
    ("hint in the Note box", (".hint", "color"), [BOX]),
    ("blocker tag in the card", (".by", "color"), [BOX]),
    ("History date", (".who", "color"), [BOX]),
    ("idea status in a card box", (".st-idea", "--c"), [BOX, (".st-idea", "--c-bg")]),
    ("title of a red warning", (".alert.bad", "--c"), [CARD, (".alert.bad", "--c-bg")]),
    ("title of an amber warning", (".alert.warn", "--c"), [CARD, (".alert.warn", "--c-bg")]),
    ("file name in the tree", (".item", "color"), [("#m-tree", "background")]),
    ("folder name in the tree", (".folder", "color"), [("#m-tree", "background")]),
    ("path above the card's title", (".m-head .path", "color"), [CARD]),
    # Ask Claude
    ("ready question", (".chip", "color"), [CARD, (".chip", "background")]),
    ("field name in Claude's proposal", (".proposal .k", "color"), [CARD, (".proposal", "background")]),
    ("title of Claude's proposal", (".proposal b", "color"), [CARD, (".proposal", "background")]),
    ("note under the ready questions", (".c-note", "color"), [CARD]),
    # the side bar and Slack
    ("side bar item", (".nav", "color"), [SIDE]),
    ("current page in the sidebar", ('.nav[aria-current="page"]', "color"), [SIDE, ('.nav[aria-current="page"]', "background")]),
    ("side bar label", (".lbl", "color"), [SIDE]),
    ("To do count", (".nbadge", "color"), [(".nbadge", "background")]),
    ("To do count, something is high", (".nbadge.high", "color"), [SIDE, (".nbadge.high", "background")]),
    ("Slack count", (".badge", "color"), [SIDE, (".badge", "background")]),
    ("Slack initials", (".av", "color"), [SLACK_LIST, (".av", "background")]),
    ("Slack initials on a hovered row", (".av", "color"), [SLACK_LIST, SLACK_HOVER, (".av", "background")]),
    ("Slack channel name, hovered", (".dd-where", "color"), [SLACK_LIST, SLACK_HOVER]),
    ("Slack time, hovered", (".dd-ago", "color"), [SLACK_LIST, SLACK_HOVER]),
    ("Slack tag, hovered", (".dd-tag", "color"), [SLACK_LIST, SLACK_HOVER, (".dd-tag", "background")]),
    ("Slack message, hovered", (".dd-msg", "color"), [SLACK_LIST, SLACK_HOVER]),
    # To do and Ideas
    ("High label of the To do card", (".lbl.crit", "color"), [TODO_HEAD]),
    ("Edit on a todo", (".tedit", "color"), [TODO_CARD]),
    ("Edit on a hovered todo", (".tedit", "color"), [TODO_CARD, (".trow:hover", "background")]),
    ("delete question in the Done head", (".tconfirm .q", "color"), [TODO_HEAD]),
    ("delete question on an idea", (".tconfirm .q", "color"), [TODO_CARD, (".irow.asking", "background")]),
    ("idea date", (".idate", "color"), [TODO_CARD]),
    ("idea details", (".idetails", "color"), [TODO_CARD]),
    ("empty-text message under a todo", (".terr", "color"), [(".trow.editing", "background")]),
]


@pytest.mark.parametrize("name, text, layers", CASES, ids=[c[0] for c in CASES])
def test_small_text_is_easy_to_read(name, text, layers):
    ratio = contrast(value(*text), behind(*layers))
    assert ratio >= AA, f"{name}: {ratio:.2f}:1, needs {AA}:1"


# ---------- colours are tokens ----------

HEX_OR_FUNCTION = r"#[0-9A-Fa-f]{3,8}\b|\b(?:rgba?|hsla?|color-mix)\("
COLOUR_NAMES = r"\b(?:white|black|red|green|blue|gr[ae]y|orange|yellow|purple|pink)\b"
COLOUR_PROPS = r"(?:color|background|border[\w-]*|outline|fill|stroke|box-shadow|text-shadow|accent-color)"


def test_colours_are_hex_values_in_root_only():
    """ui-standards: every colour is a hex token in the one :root block. No raw colour in a rule, in a script or
    in the template: they all say var(--token)."""
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    assert len(re.findall(r":root\s*\{", css)) == 1, "one :root block holds every token"
    root = re.search(r":root\s*\{(.*?)\}", css, re.S)
    rules = css[:root.start()] + css[root.end():]
    assert not re.findall(HEX_OR_FUNCTION, rules), "a raw colour in a rule: make it a token in :root"
    named = re.findall(COLOUR_PROPS + r"\s*:[^;{}]*" + COLOUR_NAMES, rules)
    assert not named, f"a colour by name in a rule: {named}"
    assert not re.findall(r"\b(?:rgba?|hsla?|color-mix)\(", root.group(1)), "a colour in :root that is not hex"
    for token, text in ROOT.items():
        for colour in re.findall(r"#\w+", text):
            assert re.fullmatch(r"#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?", colour), f"{token}: {colour} is not 6 or 8 digit hex"
    pages = [REPO / "templates" / "index.html", *sorted((REPO / "static").glob("*.js"))]
    for file in pages:
        text = file.read_text(encoding="utf-8")
        assert not re.findall(HEX_OR_FUNCTION, text), f"{file.name} names a raw colour: use a class from app.css"
        assert not re.findall(r'style="[^"]*' + COLOUR_NAMES, text), f"{file.name} names a colour"


def test_the_scripts_colour_words_with_classes_only():
    # A colour set inline by a script (style="color:...") is out of sight of the contrast cases above.
    for js in sorted((REPO / "static").glob("*.js")):
        found = re.findall(r'style="[^"]*(?<![\w-])color:', js.read_text(encoding="utf-8"))
        assert not found, f"{js.name} sets a text colour inline: give the element a class from app.css"


# ---------- colour is never alone ----------

@pytest.mark.parametrize("box, under", [
    (".empty", PAGE),                          # an empty tab
    (".tempty", PAGE),                         # the empty To do or Ideas box
    (".drop", ("#m-tree", "background")),      # "Drop files here" in the card
])
def test_a_dashed_box_edge_is_lighter_than_what_is_behind_it(box, under):
    # A dashed edge that is darker than its own background just disappears.
    assert luminance(value(box, "border")) > luminance(value(*under))


@pytest.mark.parametrize("mark", ['.nav[aria-current="page"]::before', '.tiles button[aria-selected="true"]::after'])
def test_a_chosen_thing_has_a_line_not_only_a_colour(mark):
    # The page you are on has a line on its left, the chosen tile a line along its bottom (the mock-up's marks).
    assert "background" in RULES.get(mark, {}), f"{mark} draws no line"


def test_the_line_of_the_current_sidebar_page_is_easy_to_see():
    line = value('.nav[aria-current="page"]::before', "background")
    assert contrast(line, value(*SIDE)) >= 3, f"the line {line} is too faint on the side bar"


def test_red_words_are_easy_to_read_on_every_background():
    # One red for words and icons (--critical). It must read on each background a red word can sit on.
    reds = [s for s, decls in RULES.items() if decls.get("color") == "var(--critical)"]
    assert reds
    for token in ("--panel", "--hover", "--raised", "--sidebar", "--bg"):
        ratio = contrast(ROOT["--critical"], ROOT[token])
        assert ratio >= AA, f"red words on {token}: {ratio:.2f}:1, needs {AA}:1"


def test_slack_initials_keep_slack_purple():
    colour = value(".av", "color")
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    assert b == max(r, g, b) and b - g >= 0x30, f"{colour} is not purple: colour = meaning, purple = Slack"


def test_the_slack_tag_uses_the_same_purple_as_the_initials():
    assert RULES[".dd-tag"]["color"] == RULES[".av"]["color"] == "var(--slack)"


@pytest.mark.parametrize("hovered, resting_selector, prop", [
    (".btn.danger.solid:where(:not([disabled])):hover", ".btn.danger.solid", "background"),   # Yes, delete
    (".btn.primary:where(:not([disabled])):hover", ".btn.primary", "background"),             # the main button
    (".btn.complete:where(:not([disabled])):hover", ".btn.complete", "background"),           # Move to Completed
    (".ticon:hover", ".tflag.on", "color"),            # an empty To do flag under the mouse vs a flag that is on
])
def test_a_hover_looks_different(hovered, resting_selector, prop):
    assert value(hovered, prop) != value(resting_selector, prop), f"{hovered} looks the same as {resting_selector}"


def test_a_hovered_todo_flag_stays_visible():
    # Icons need 3:1. Under the mouse the row is hovered too, so the flag sits on the hovered row.
    row = value(".trow:hover", "background")
    for flag in (value(".ticon:hover", "color"), value(".tflag.on", "color"), value(".ticon", "color")):
        assert contrast(flag, row) >= 3, f"flag {flag} on {row}: {contrast(flag, row):.2f}:1, needs 3:1"


# Automatic checks (retro 2026-12-04): the hand list above missed "Yes, delete", so these find the rules themselves.
def solid(selector, prop):
    """The solid (6-digit) colour a rule gives prop, or None (no such prop, see-through, gradient, not a hex)."""
    if prop not in RULES.get(selector, {}):
        return None
    try:
        found = value(selector, prop)
    except (AssertionError, KeyError):
        return None
    return found if len(found) == 7 else None


def resting(selector):
    """The rule a hover rule changes: '.btn:where(:not([disabled])):hover' -> '.btn'."""
    return re.sub(r"(:where\(:not\(\[disabled\]\)\)|:not\(\[disabled\]\))?:hover$", "", selector)


def filled_text_cases():
    """Every rule (and its hover) that paints solid text on a solid background, as (name, text colour, background)."""
    cases = []
    for selector in RULES:
        base = resting(selector)
        text_rule = selector if "color" in RULES[selector] else base
        text, fill = solid(text_rule, "color"), solid(selector, "background")
        if text and fill and RULES[selector]["background"].startswith("var("):
            cases.append((selector, text, fill))
    return cases


@pytest.mark.parametrize("selector, text, fill", filled_text_cases(), ids=[c[0] for c in filled_text_cases()])
def test_text_on_every_filled_background_is_easy_to_read(selector, text, fill):
    ratio = contrast(text, fill)
    assert ratio >= AA, f"{selector}: {text} on {fill} is {ratio:.2f}:1, needs {AA}:1"


VISIBLE = ("background", "color", "border-color", "box-shadow")
SAME_ON_PURPOSE = set()


def hover_rules():
    return [s for s in RULES if s.endswith(":hover") and resting(s) in RULES and s not in SAME_ON_PURPOSE]


@pytest.mark.parametrize("selector", hover_rules())
def test_every_hover_changes_something_you_can_see(selector):
    # Two tokens with the same value made two hovers do nothing (2026-12-04). A hover must change at least one
    # of the colours it sets.
    hover = RULES[selector]
    looked = [p for p in VISIBLE if p in hover]
    if not looked:
        pytest.skip("this hover sets no colour (it changes something else)")
    def seen(rule, prop):
        own = RULES[rule]
        text = own.get(prop, "")
        for _ in range(5):
            text = re.sub(r"var\((--[\w-]+)\)", lambda m: own.get(m.group(1), ROOT.get(m.group(1), m.group(0))), text)
        return text.upper()
    assert any(seen(selector, p) != seen(resting(selector), p) for p in looked), \
        f"{selector} looks the same as {resting(selector)} for {looked}"
