"""Check that the landing page's home page prints on exactly one page, on A4 and on US Letter.

Usage:
    python scripts/check_print.py SITE_DIR

Prints SITE_DIR/index.html with a headless Chrome, Chromium or Edge (set CHROME to choose
one) and counts the PDF's pages. Fails unless each paper size gives exactly 1 page; a PDF
whose pages can't be counted fails too, never passes. No PDF is kept. Without a browser it
skips with a message, except under CI (CI=true), where a missing browser fails.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SIZES = {"A4": "A4", "US Letter": "letter"}
CANDIDATES = [
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
PAGE_RE = re.compile(rb"/Type\s*/Page(?![s\w])")


def find_browser():
    for name in ([os.environ["CHROME"]] if os.environ.get("CHROME") else []) + CANDIDATES:
        path = shutil.which(name) or (name if Path(name).is_file() else None)
        if path:
            return path
    return None


def page_count(browser, html, paper, tmp):
    """Pages in the PDF of `html` printed on `paper`; 0 if the PDF can't be read."""
    page = Path(tmp) / f"print-{paper}.html"
    page.write_text(html.replace("</head>", f"<style>@page{{size:{paper}}}</style></head>", 1), encoding="utf-8")
    pdf = Path(tmp) / f"print-{paper}.pdf"
    subprocess.run([browser, "--headless", "--disable-gpu", "--no-sandbox", "--no-first-run",
                    f"--user-data-dir={Path(tmp) / 'profile'}", "--no-pdf-header-footer",
                    "--print-to-pdf-no-header", f"--print-to-pdf={pdf}", page.as_uri()],
                   capture_output=True, timeout=180)
    return len(PAGE_RE.findall(pdf.read_bytes())) if pdf.is_file() else 0


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    index = Path(argv[1]) / "index.html"
    if not index.is_file():
        print(f"print check failed: {index} not found", file=sys.stderr)
        return 1
    browser = find_browser()
    if not browser:
        if os.environ.get("CI"):
            print("print check failed: no Chrome, Chromium or Edge found", file=sys.stderr)
            return 1
        print("print check skipped: no Chrome, Chromium or Edge found (set CHROME to one)")
        return 0
    html = index.read_text(encoding="utf-8")
    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        for label, paper in SIZES.items():
            n = page_count(browser, html, paper, tmp)
            if n == 1:
                print(f"print check: 1 page on {label}")
            elif n == 0:
                print(f"print check failed: could not read the page count on {label}", file=sys.stderr)
                failed = True
            else:
                print(f"print check failed: the home page prints on {n} pages on {label}, must be 1; "
                      "shorten print copy or tighten the print CSS", file=sys.stderr)
                failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
