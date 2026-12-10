"""Clean fixture renders: the control for every planted-name case, plus a --out smoke run."""
import hashlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import API, CONFIG, NOW_ISO, ROOT, config, render, rp

SCRIPT = ROOT / "scripts" / "render_profile.py"


def snapshot():
    """Hashes of the repo's generated files, to prove a replay leaves them alone."""
    paths = [ROOT / "README.md", *sorted((ROOT / "assets").glob("*"))]
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


class CleanRender(unittest.TestCase):
    def test_clean_fixture_renders(self):
        out, data = render(config())
        names = {p.relative_to(rp.ROOT).as_posix() for p, c in out.items() if c is not None}
        for expected in ("README.md", "assets/hero.svg", "assets/pulse.svg", "assets/pipeline.svg",
                         "assets/card-private-1.svg", "site/index.html", "site/og.png",
                         "site/projects/alpha-tracker/index.html", "site/projects/lumen-notes/index.html"):
            self.assertIn(expected, names)
        self.assertEqual([e["title"] for e in data["private"]], ["Alpha Tracker", "Beta Ledger"])
        self.assertEqual(data["private"][0]["version"], "v1.4")  # read from the repo's VERSION file

    def test_replay_writes_only_under_out(self):
        before = snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run([sys.executable, str(SCRIPT), "--fixtures", str(API), "--config", str(CONFIG),
                                  "--out", tmp, "--now", NOW_ISO, "--site"], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            out = Path(tmp)
            for rel in ("README.md", "assets/hero.svg", "site/index.html", "site/projects/alpha-tracker/og.png"):
                self.assertTrue((out / rel).is_file(), rel)
        self.assertEqual(snapshot(), before)

    def test_missing_fixture_fails_naming_it(self):
        # All fixtures but the commit search. (A missing card lookup is reported as "private card #N
        # is not readable", by design, so the dropped fixture must be a public one.)
        with tempfile.TemporaryDirectory() as partial, tempfile.TemporaryDirectory() as tmp:
            for f in API.iterdir():
                if not f.name.startswith("search__commits"):
                    shutil.copy(f, partial)
            run = subprocess.run([sys.executable, str(SCRIPT), "--fixtures", partial, "--config", str(CONFIG),
                                  "--out", tmp, "--now", NOW_ISO], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertIn("no fixture for search__commits", run.stderr)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_fixtures_need_out(self):
        run = subprocess.run([sys.executable, str(SCRIPT), "--fixtures", str(API), "--config", str(CONFIG)],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn("--fixtures needs --out", run.stderr)


if __name__ == "__main__":
    unittest.main()
