"""Compare the approved mock-up with the real page (setup rethink M23c).

    python3 compare_mockup.py <mock-up file> <page file or address>

Takes both at 1440x900 with Playwright's Chromium, saves them side by side and a difference picture (red = the
pixel differs) next to the mock-up, and prints the share of pixels that differ. Claude looks at both pictures and
fixes: 3 rounds at most per mock-up (the count sits in a file next to it). No Playwright, or its browser will not
start: it prints the by-eye line, and the engineer compares by eye. Standard library + Playwright only; the
pixels are compared inside the browser, so no image library is needed.
"""
import argparse
import base64
import sys
from pathlib import Path

WIDTH, HEIGHT = 1440, 900
MAX_ROUNDS = 3
TOLERANCE = 8   # a colour channel may differ by this much before the pixel counts as different (smoothing)
BY_EYE = "Compare by eye: open both files side by side and tell Claude what to change"

# Runs in the browser: both screenshots onto canvases, count the pixels that differ, draw the two pictures.
COMPARE_JS = """async ([first, second, tolerance]) => {
  const load = src => new Promise((done, failed) => {
    const picture = new Image(); picture.onload = () => done(picture); picture.onerror = failed; picture.src = src;
  });
  const [a, b] = await Promise.all([load(first), load(second)]);
  const w = Math.max(a.width, b.width), h = Math.max(a.height, b.height);
  const canvas = (width, height) => {
    const c = document.createElement('canvas'); c.width = width; c.height = height; return c;
  };
  const pixelsOf = picture => {
    const c = canvas(w, h), x = c.getContext('2d');
    x.fillStyle = '#ffffff'; x.fillRect(0, 0, w, h); x.drawImage(picture, 0, 0);
    return x.getImageData(0, 0, w, h).data;
  };
  const pa = pixelsOf(a), pb = pixelsOf(b);
  const diff = canvas(w, h), dx = diff.getContext('2d'), out = dx.createImageData(w, h);
  let differ = 0;
  for (let i = 0; i < pa.length; i += 4) {
    const gap = Math.max(Math.abs(pa[i] - pb[i]), Math.abs(pa[i + 1] - pb[i + 1]), Math.abs(pa[i + 2] - pb[i + 2]));
    if (gap > tolerance) {
      differ++; out.data[i] = 255; out.data[i + 1] = 0; out.data[i + 2] = 0;
    } else {
      const grey = 255 - (255 - (pa[i] + pa[i + 1] + pa[i + 2]) / 3) * 0.25;   // the mock-up, faded
      out.data[i] = out.data[i + 1] = out.data[i + 2] = grey;
    }
    out.data[i + 3] = 255;
  }
  dx.putImageData(out, 0, 0);
  const side = canvas(w * 2 + 16, h), sx = side.getContext('2d');
  sx.fillStyle = '#808080'; sx.fillRect(0, 0, side.width, h); sx.drawImage(a, 0, 0); sx.drawImage(b, w + 16, 0);
  return {share: differ / (w * h), side: side.toDataURL('image/png'), diff: diff.toDataURL('image/png')};
}"""


def load_playwright():
    """Playwright's sync_playwright, or None when it is not installed (the work laptop may not have it)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


def rounds_file(mockup):
    """The round count for this mock-up, next to it: mockup-home.html -> mockup-home.compare-rounds.txt."""
    mockup = Path(mockup)
    return mockup.with_name(f"{mockup.stem}.compare-rounds.txt")


def rounds_done(mockup):
    try:
        return int(rounds_file(mockup).read_text(encoding="utf-8").strip() or 0)
    except (FileNotFoundError, ValueError):
        return 0


def page_address(text):
    """An http(s) or file address stays as it is; a file path becomes its file:// address."""
    if text.startswith(("http://", "https://", "file://")):
        return text
    path = Path(text)
    if not path.is_file():
        raise FileNotFoundError(text)
    return path.resolve().as_uri()


def png_of(data_url):
    return base64.b64decode(data_url.split(",", 1)[1])


def shoot_and_compare(sync_playwright, mockup_address, page_address_):
    """(share of pixels that differ, side-by-side PNG, difference PNG)."""
    with sync_playwright() as running:
        browser = running.chromium.launch()
        try:
            tab = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
            shots = []
            for address in (mockup_address, page_address_):
                tab.goto(address, wait_until="load")
                shots.append("data:image/png;base64," + base64.b64encode(tab.screenshot(animations="disabled"))
                             .decode("ascii"))
            tab.goto("about:blank")
            result = tab.evaluate(COMPARE_JS, [shots[0], shots[1], TOLERANCE])
        finally:
            browser.close()
    return result["share"], png_of(result["side"]), png_of(result["diff"])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare the approved mock-up with the real page.")
    parser.add_argument("mockup", help="the approved mock-up file, design-system/mockup-<page>.html")
    parser.add_argument("page", help="the real page: a file, or an address like http://127.0.0.1:5050/")
    args = parser.parse_args(argv)
    mockup = Path(args.mockup)
    try:
        addresses = page_address(str(mockup)), page_address(args.page)
    except FileNotFoundError as err:
        print(f"Not found: {err}. Check the path and run again.")
        return 1
    done = rounds_done(mockup)
    if done >= MAX_ROUNDS:
        print(f"{MAX_ROUNDS} compare rounds are done for {mockup.name}. Tell the engineer what is still different "
              f"and ask them to look. To start 3 new rounds after their look, delete {rounds_file(mockup)}.")
        return 1
    playwright = load_playwright()
    if playwright is None:
        print(f"Playwright is not installed. {BY_EYE}.")
        return 0
    try:
        share, side, diff = shoot_and_compare(playwright, *addresses)
    except Exception as err:   # Playwright's browser missing, a page that will not load: the engineer looks instead
        print(f"Playwright could not take the pictures: {err}. {BY_EYE}.")
        return 0
    side_file = mockup.with_name(f"{mockup.stem}-side-by-side.png")
    diff_file = mockup.with_name(f"{mockup.stem}-difference.png")
    side_file.write_bytes(side)
    diff_file.write_bytes(diff)
    rounds_file(mockup).write_text(str(done + 1), encoding="utf-8")
    print(f"Round {done + 1} of {MAX_ROUNDS}: {share * 100:.2f}% of the pixels differ.")
    print(f"Side by side (mock-up left, page right): {side_file}")
    print(f"Difference (red = differs): {diff_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
