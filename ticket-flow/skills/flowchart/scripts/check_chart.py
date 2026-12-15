"""The 7 checks on a flowchart page (setup rethink M24a). Claude runs it after every chart write; the project checks
run the same checks before a Write or Edit of docs/diagrams/*.html (gate_chart.py).

    python3 check_chart.py docs/diagrams/<name>.html [--picture]

    1. the chart map = the drawing, nothing extra (boxes, their role and words, arrows, arrow labels)
    2. no two boxes overlap
    3. no arrow runs through a box (its own two boxes excepted)
    4. the legend shows only the roles the boxes use, 4 at most
    5. 1 to 5 words in a box, 1 to 3 on an arrow
    6. no link outside the file (href, src, a CSS url() or @import that does not start with #)
    7. no secret shapes (the second brain's check, second_brain.find_secret)

Each failure is one line that names the box or arrow. All passed = exit 0, a failure = exit 1.
--picture: with Playwright, a picture of the page for Claude to look at; without it, the engineer looks.
"""
import argparse
import re
import sys
import tempfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

PLUGIN_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
NAMES = {1: "chart map = drawing", 2: "boxes overlap", 3: "arrow through a box", 4: "legend", 5: "words",
         6: "link outside the file", 7: "secret"}
BOX_WORDS, ARROW_WORDS, MAX_ROLES = (1, 5), (1, 3), 4
LINK_ATTRS = ("href", "src", "xlink:href", "action", "data", "poster", "srcset")
CSS_LINK = re.compile(r"url\(\s*['\"]?(?!#)([^'\")]+)|@import\s+(?:url\()?\s*['\"]?([^'\";)]+)", re.I)
PATH_PART = re.compile(r"[MmLlHhVvZz]|-?(?:\d+\.?\d*|\.\d+)")
EDGE = 1.0          # touching a box's edge is fine: an arrow starts on it


def say(check, what):
    return f"check {check} ({NAMES[check]}): {what}"


# ---------- reading the page ----------

class Page(HTMLParser):
    """The boxes, arrows, labels, legend roles, links and the chart map comment of one chart page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.nodes, self.edges, self.labels, self.legend, self.links = {}, [], [], [], []
        self.map_text, self.node, self.g_depth, self.reading = None, None, 0, None

    def handle_starttag(self, tag, attrs):
        found = dict(attrs)
        classes = (found.get("class") or "").split()
        self.note_links(tag, found)
        if tag == "g":
            self.g_depth += 1
            if "node" in classes and self.node is None:
                name = (found.get("id") or "").removeprefix("n-") or f"(no id {len(self.nodes) + 1})"
                role = next((c for c in classes if c != "node"), "")
                self.node = name
                self.nodes[name] = {"role": role, "box": None, "words": [], "depth": self.g_depth}
        elif tag in ("rect", "polygon") and self.node is not None and self.nodes[self.node]["box"] is None:
            self.nodes[self.node]["box"] = shape_box(tag, found)
        elif tag == "text" and self.node is not None:
            self.reading = self.nodes[self.node]["words"]
        elif tag == "text" and "edge-label" in classes:
            self.labels.append([])
            self.reading = self.labels[-1]
        elif tag == "path" and "edge" in classes:
            self.edges.append({"from": found.get("data-from") or "?", "to": found.get("data-to") or "?",
                               "d": found.get("d") or ""})
        elif tag == "span" and "swatch" in classes:
            self.legend.append(next((c for c in classes if c != "swatch"), ""))
        elif tag == "style":
            self.reading = "style"

    def handle_endtag(self, tag):
        if tag == "text" or tag == "style":
            self.reading = None
        elif tag == "g":
            if self.node is not None and self.nodes[self.node]["depth"] == self.g_depth:
                self.node = None
            self.g_depth -= 1

    def handle_data(self, data):
        if self.reading == "style":
            self.links += css_links(data)
        elif self.reading is not None:
            self.reading.append(data)

    def handle_comment(self, data):
        if "CHART MAP" in data and self.map_text is None:
            self.map_text = data

    def note_links(self, tag, found):
        for name in LINK_ATTRS:
            value = (found.get(name) or "").strip()
            if value and not value.startswith("#"):
                self.links.append(value)
        if tag == "link" and not (found.get("href") or "").strip():
            self.links.append("<link> with no href")
        self.links += css_links(found.get("style") or "")


def css_links(text):
    return [(one or two).strip() for one, two in CSS_LINK.findall(text)]


def shape_box(tag, found):
    """(left, top, right, bottom) of a rect, or of a polygon's points."""
    try:
        if tag == "rect":
            x, y = float(found.get("x") or 0), float(found.get("y") or 0)
            return x, y, x + float(found.get("width") or 0), y + float(found.get("height") or 0)
        numbers = [float(n) for n in re.findall(r"-?\d+\.?\d*", found.get("points") or "")]
        xs, ys = numbers[0::2], numbers[1::2]
        return (min(xs), min(ys), max(xs), max(ys)) if xs and ys else None
    except ValueError:
        return None


def words_of(parts):
    return " ".join(" ".join(parts).split())


def read_map(text):
    """{"boxes": {id: (role, words)}, "arrows": [(from, to, label)]} from the CHART MAP comment."""
    boxes, arrows, part = {}, [], None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in ("Boxes:", "Arrows:"):
            part = stripped
        elif part == "Boxes:" and "|" in stripped:
            cells = [cell.strip() for cell in stripped.split("|")]
            boxes[cells[0]] = (cells[1] if len(cells) > 1 else "", cells[3] if len(cells) > 3 else "")
        elif part == "Arrows:" and "->" in stripped:
            ends, _, label = stripped.partition("|")
            start, _, end = ends.partition("->")
            arrows.append((start.strip(), end.strip(), label.strip()))
    return {"boxes": boxes, "arrows": arrows}


# ---------- the checks ----------

def check_map(page):
    if page.map_text is None:
        return [say(1, "no CHART MAP comment: add one at the top, as the template has it")]
    chart_map, found = read_map(page.map_text), []
    for name, (role, words) in chart_map["boxes"].items():
        node = page.nodes.get(name)
        if node is None:
            found.append(say(1, f"box '{name}' is in the chart map but not drawn"))
            continue
        drawn = words_of(node["words"])
        if node["role"] != role:
            found.append(say(1, f"box '{name}' is a {node['role'] or '(no role)'} in the drawing, a {role} in the "
                                "chart map"))
        if drawn != words:
            found.append(say(1, f"box '{name}' says '{drawn}' in the drawing, '{words}' in the chart map"))
    for name in page.nodes:
        if name not in chart_map["boxes"]:
            found.append(say(1, f"box '{name}' is drawn but not in the chart map"))
    mapped = Counter((start, end) for start, end, _ in chart_map["arrows"])
    drawn = Counter((edge["from"], edge["to"]) for edge in page.edges)
    for (start, end) in (mapped - drawn):
        found.append(say(1, f"arrow {start} -> {end} is in the chart map but not drawn"))
    for (start, end) in (drawn - mapped):
        found.append(say(1, f"arrow {start} -> {end} is drawn but not in the chart map"))
    drawn_labels = Counter(words_of(label) for label in page.labels)
    for start, end, label in chart_map["arrows"]:
        if label and drawn_labels[label] > 0:
            drawn_labels[label] -= 1
        elif label:
            found.append(say(1, f"arrow {start} -> {end}: its label '{label}' is in the chart map but not drawn"))
    for label, count in drawn_labels.items():
        if count > 0 and label:
            found.append(say(1, f"arrow label '{label}' is drawn but no arrow in the chart map has it"))
    return found


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def check_overlap(page):
    found, boxes = [], [(name, node["box"]) for name, node in page.nodes.items() if node["box"]]
    for number, (name, box) in enumerate(boxes):
        for other, other_box in boxes[number + 1:]:
            if overlap(box, other_box):
                found.append(say(2, f"box '{name}' and box '{other}' overlap: move one to a free grid point"))
    return found


def segments(d):
    """The straight parts of an SVG path made of M, L, H and V (absolute or relative)."""
    parts, lines, x, y, start, command = PATH_PART.findall(d), [], 0.0, 0.0, (0.0, 0.0), None
    index = 0
    while index < len(parts):
        if parts[index].isalpha():
            command = parts[index]
            index += 1
            if command in "Zz":
                lines.append(((x, y), start))
                x, y = start
            continue
        if command is None:
            break
        upper, relative = command.upper(), command.islower()
        if upper in "ML":
            if index + 1 >= len(parts) or parts[index + 1].isalpha():
                break
            nx, ny = float(parts[index]), float(parts[index + 1])
            index += 2
            if relative:
                nx, ny = x + nx, y + ny
            if upper == "M":
                start, command = (nx, ny), ("l" if relative else "L")
            else:
                lines.append(((x, y), (nx, ny)))
            x, y = nx, ny
        elif upper in "HV":
            value = float(parts[index])
            index += 1
            nx, ny = (x + value if relative else value, y) if upper == "H" else (x, y + value if relative else value)
            lines.append(((x, y), (nx, ny)))
            x, y = nx, ny
        else:
            index += 1
    return lines


def crosses(segment, box):
    """Does the segment enter the box's inside (its edge, less EDGE, does not count)? Liang-Barsky clipping."""
    (x0, y0), (x1, y1) = segment
    left, top, right, bottom = box[0] + EDGE, box[1] + EDGE, box[2] - EDGE, box[3] - EDGE
    if left >= right or top >= bottom:
        return False
    low, high, dx, dy = 0.0, 1.0, x1 - x0, y1 - y0
    for p, q in ((-dx, x0 - left), (dx, right - x0), (-dy, y0 - top), (dy, bottom - y0)):
        if p == 0:
            if q <= 0:
                return False
            continue
        t = q / p
        if p < 0:
            low = max(low, t)
        else:
            high = min(high, t)
        if low >= high:
            return False
    return True


def check_arrows(page):
    found = []
    for edge in page.edges:
        lines = segments(edge["d"])
        for name, node in page.nodes.items():
            if name in (edge["from"], edge["to"]) or not node["box"]:
                continue
            if any(crosses(line, node["box"]) for line in lines):
                found.append(say(3, f"arrow {edge['from']} -> {edge['to']} runs through box '{name}': route it "
                                    "around the box"))
    return found


def check_legend(page):
    used = {}
    for name, node in page.nodes.items():
        used.setdefault(node["role"], []).append(name)
    found = [say(4, f"role '{role}' is in the legend but no box uses it") for role in page.legend if role not in used]
    found += [say(4, f"role '{role}' is used (box {', '.join(names)}) but not in the legend")
              for role, names in used.items() if role not in page.legend]
    if len(used) > MAX_ROLES:
        found.append(say(4, f"{len(used)} roles used ({', '.join(sorted(used))}): {MAX_ROLES} at most"))
    return found


def count_words(text, limits, what):
    count = len(text.split())
    if limits[0] <= count <= limits[1]:
        return []
    return [say(5, f"{what} has {count} words ('{text}'): {limits[0]} to {limits[1]}")]


def check_words(page):
    found = []
    for name, node in page.nodes.items():
        found += count_words(words_of(node["words"]), BOX_WORDS, f"box '{name}'")
    for start, end, label in read_map(page.map_text or "")["arrows"]:
        if label:
            found += count_words(label, ARROW_WORDS, f"arrow {start} -> {end}")
    return found


def check_links(page):
    return [say(6, f"the link to '{link}' leaves the file: put what it needs inside the file, or remove it")
            for link in dict.fromkeys(page.links)]


def check_secrets(page, text, find_secret):
    if find_secret is None:
        return [say(7, "not checked: ticket-flow cannot find the Work Assistant folder (run check_setup.py there)")]
    found = []
    for name, node in page.nodes.items():
        kind = find_secret(words_of(node["words"]))
        if kind:
            found.append(say(7, f"box '{name}' seems to hold {kind}: take it out"))
    for start, end, label in read_map(page.map_text or "")["arrows"]:
        kind = find_secret(label)
        if kind:
            found.append(say(7, f"arrow {start} -> {end} seems to hold {kind}: take it out"))
    kind = find_secret(text)
    if kind and not found:
        found.append(say(7, f"the file seems to hold {kind}: take it out"))
    return found


def load_find_secret():
    """second_brain.find_secret from the Work Assistant folder, found the way the hooks find it; None if not found."""
    if str(PLUGIN_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(PLUGIN_SCRIPTS))
    import os

    import run_hook
    home = run_hook.find_home(PLUGIN_SCRIPTS.parent, run_hook.claude_folder(os.environ))
    if home is None:
        return None
    if str(home) not in sys.path:
        sys.path.insert(0, str(home))
    import second_brain
    return second_brain.find_secret


def problems(text, find_secret=False):
    """Every failure of the 7 checks, one line each, in check order. find_secret: False = load the brain's own."""
    page = Page()
    page.feed(text)
    page.close()
    if find_secret is False:
        find_secret = load_find_secret()
    return (check_map(page) + check_overlap(page) + check_arrows(page) + check_legend(page) + check_words(page)
            + check_links(page) + check_secrets(page, text, find_secret))


# ---------- the picture ----------

def load_playwright():
    """Playwright's sync_playwright, or None when it is not installed (the work laptop may not have it)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


def take_picture(sync_playwright, chart):
    """A full-page picture of the chart, every box shown (reduced motion), in the temp folder. Returns its path."""
    target = Path(tempfile.gettempdir()) / f"chart-{chart.stem}.png"
    with sync_playwright() as running:
        browser = running.chromium.launch()
        try:
            tab = browser.new_page(viewport={"width": 1100, "height": 900}, reduced_motion="reduce")
            tab.goto(chart.resolve().as_uri(), wait_until="load")
            tab.screenshot(path=str(target), full_page=True, animations="disabled")
        finally:
            browser.close()
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description="The 7 checks on a flowchart page.")
    parser.add_argument("chart", help="the chart file, docs/diagrams/<name>.html")
    parser.add_argument("--picture", action="store_true", help="also take a picture of the page to look at")
    args = parser.parse_args(argv)
    chart = Path(args.chart)
    if not chart.is_file():
        print(f"Chart not found: {chart}. Give the path of the chart file.")
        return 1
    found = problems(chart.read_text(encoding="utf-8", errors="replace"))
    for line in found:
        print(line)
    if not found:
        print(f"{chart.name}: all 7 checks passed.")
    if args.picture:
        playwright = load_playwright()
        if playwright is None:
            print(f"No picture: Playwright is not installed here. Tell the engineer the checks' result and ask the "
                  f"engineer to open {chart} in a browser and look.")
        else:
            print(f"Picture: {take_picture(playwright, chart)}. Open it with the Read tool and look at it.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
