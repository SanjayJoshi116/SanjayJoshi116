"""Version ledger, Recently shipped, Releases and the commit summary."""
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

import yaml

from support import API, BARE_NAME, CONFIG, NOW_ISO, ROOT, config, render, rp

SCRIPT = ROOT / "scripts" / "render_profile.py"
D = date.fromisoformat


def entry(title, version, day, baseline=False):
    return {"title": title, "version": version, "date": D(day), "baseline": baseline}


def write_ledger(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rp.dump_history(entries), encoding="utf-8")


def page(out, rel):
    return out[rp.ROOT / rel]


class UpdateHistory(unittest.TestCase):
    def test_first_sight_is_a_baseline(self):
        ledger, added = rp.update_history([], [{"title": "A", "version": "v1.0"}, {"title": "B"}], D("2026-12-09"))
        self.assertEqual(ledger, [entry("A", "v1.0", "2026-12-09", baseline=True)])  # B has no version
        self.assertEqual(added, [])

    def test_change_and_downgrade_recorded(self):
        start = [entry("A", "v1.0", "2026-11-01", baseline=True)]
        ledger, added = rp.update_history(start, [{"title": "A", "version": "v1.2"}], D("2026-12-01"))
        ledger, added2 = rp.update_history(ledger, [{"title": "A", "version": "v1.1"}], D("2026-12-02"))
        self.assertEqual([e["version"] for e in ledger], ["v1.0", "v1.2", "v1.1"])
        self.assertEqual((added[0]["version"], added2[0]["version"]), ("v1.2", "v1.1"))

    def test_same_day_keeps_the_later(self):
        start = [entry("A", "v1.0", "2026-11-01", baseline=True), entry("A", "v1.1", "2026-12-09")]
        ledger, added = rp.update_history(start, [{"title": "A", "version": "v1.2"}], D("2026-12-09"))
        self.assertEqual([e["version"] for e in ledger], ["v1.0", "v1.2"])
        self.assertEqual([e["version"] for e in added], ["v1.2"])

    def test_same_day_revert_leaves_nothing(self):
        start = [entry("A", "v1.0", "2026-11-01", baseline=True), entry("A", "v1.1", "2026-12-09")]
        ledger, added = rp.update_history(start, [{"title": "A", "version": "v1.0"}], D("2026-12-09"))
        self.assertEqual([e["version"] for e in ledger], ["v1.0"])
        self.assertEqual(added, [])

    def test_round_trip(self):
        entries = [entry("NSE Bot & Co: \"x\"", "v0.1", "2026-12-01", baseline=True), entry("B", "v2.0", "2026-12-02")]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.yml"
            write_ledger(path, entries)
            self.assertEqual(rp.load_history(path), entries)

    def test_invalid_ledger_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.yml"
            path.write_text("- {title: A}\n", encoding="utf-8")
            with self.assertRaises(rp.RenderError):
                rp.load_history(path)


class Shipped(unittest.TestCase):
    def test_window_order_limit_and_titles(self):
        today = D("2026-12-09")
        entries = [entry("A", "v1.0", "2026-10-01", baseline=True), entry("A", "v1.1", "2026-10-25"),  # 45 days
                   entry("B", "v2.0", "2026-11-28"), entry("A", "v1.2", "2026-12-01"), entry("C", "v3.0", "2026-12-02"),
                   entry("Gone", "v9.0", "2026-12-05"), entry("B", "v2.1", "2026-12-03", baseline=True)]
        got = rp.shipped(entries, {"A", "B", "C"}, today)
        self.assertEqual([(e["title"], e["version"]) for e in got], [("C", "v3.0"), ("A", "v1.2"), ("B", "v2.0")])
        self.assertEqual(rp.shipped_text(got[:2]), "Recently shipped: C v3.0 · 2 Dec, A v1.2 · 1 Dec")


class LedgerRender(unittest.TestCase):
    def test_first_run_writes_baselines_only(self):
        out, data = render(config())
        ledger = yaml.safe_load(out[rp.HISTORY])
        self.assertEqual({e["title"] for e in ledger}, {"Alpha Tracker", "Beta Ledger", "Gamma Coach"})
        self.assertTrue(all(e["baseline"] for e in ledger))
        self.assertNotIn("Recently shipped", out[rp.README])
        self.assertNotIn("Recently shipped", out[rp.ASSETS / "pulse.svg"])
        self.assertNotIn("Releases", page(out, "site/projects/alpha-tracker/index.html"))

    def test_bump_shows_in_readme_now_and_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.yml"
            write_ledger(path, [entry("Alpha Tracker", "v1.2", "2026-11-01", baseline=True),
                                entry("Alpha Tracker", "v1.3", "2026-12-01"),
                                entry("Beta Ledger", "v0.9", "2026-11-01", baseline=True),
                                entry("Gamma Coach", "v2.1", "2026-11-01", baseline=True)])
            out, data = render(config(), history=path)
        line = "Recently shipped: Alpha Tracker v1.4 · 9 Dec, Alpha Tracker v1.3 · 1 Dec"
        # Drawn inside pulse.svg and ending its alt text; never README text of its own.
        svg = out[rp.ASSETS / "pulse.svg"]
        self.assertIn(f">{line}</text>", svg)
        pulse = rp.regions_of(out[rp.README])["pulse"]
        self.assertIn(f'{line}">', pulse)
        self.assertNotIn("<sub>", out[rp.README])
        home = page(out, "site/index.html")
        self.assertIn(f'<p class="shipped muted">{line}</p></section>', home)
        case = page(out, "site/projects/alpha-tracker/index.html")
        self.assertIn('class="releases screen-only"', case)
        self.assertLess(case.index("v1.4"), case.index("v1.3"))
        self.assertIn("Alpha Tracker v1.4", data["summary"])  # body: a replay changes every region
        self.assertEqual(yaml.safe_load(out[rp.HISTORY])[-1],
                         {"title": "Alpha Tracker", "version": "v1.4", "date": "2026-12-09"})

    def test_tokenless_run_neither_reads_nor_writes(self):
        class Tokenless(rp.ReplayGitHub):
            def __init__(self, folder):
                super().__init__(folder)
                self.token = None
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.yml"
            path.write_text("not: [valid", encoding="utf-8")  # fails the run if it is ever read
            out, data = rp.render_all(config(), Tokenless(API), rp.datetime(2026, 12, 9, tzinfo=rp.IST), True,
                                      history=path)
        self.assertNotIn(rp.HISTORY, out)
        self.assertNotIn("Recently shipped", page(out, "site/index.html"))

    def test_failed_render_leaves_ledger_unchanged(self):
        cfg = config()
        next(p for p in cfg["projects"]["private"] if p["title"] == "Beta Ledger")["card"]["summary"] = BARE_NAME
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"
            ledger = out_dir / "data" / "history.yml"
            write_ledger(ledger, [entry("Alpha Tracker", "v1.2", "2026-11-01", baseline=True)])
            before = ledger.read_bytes()
            data_file = Path(tmp) / "profile.yml"
            data_file.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
            run = subprocess.run([sys.executable, str(SCRIPT), "--fixtures", str(API), "--config", str(data_file),
                                  "--out", str(out_dir), "--now", NOW_ISO], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertEqual(ledger.read_bytes(), before)


class Summary(unittest.TestCase):
    OLD = "".join(f"<!-- {n}:start x -->\nold\n<!-- {n}:end -->\n" for n in rp.REGIONS)

    def new(self, *changed):
        return "".join(f"<!-- {n}:start x -->\n{'new' if n in changed else 'old'}\n<!-- {n}:end -->\n"
                       for n in rp.REGIONS)

    def test_version_bump(self):
        msg = rp.commit_summary(self.OLD, self.new("pulse"), [entry("FitTrack", "v0.10", "2026-12-09")], [])
        self.assertEqual(msg, "Refresh profile: pulse, FitTrack v0.10\n")

    def test_only_ages(self):
        self.assertEqual(rp.commit_summary(self.OLD, self.new("pulse"), [], []), "Refresh profile: pulse\n")

    def test_nothing_named(self):
        self.assertEqual(rp.commit_summary(self.OLD, self.OLD, [], []), "Refresh profile assets\n")

    def test_long_subject_truncated_with_full_body(self):
        added = [entry(f"Project Number {i}", f"v1.{i}", "2026-12-09") for i in range(4)]
        msg = rp.commit_summary(self.OLD, self.new(*rp.REGIONS), added, [])
        subject, _, body = msg.partition("\n")
        self.assertLessEqual(len(subject), 72)
        self.assertTrue(subject.endswith("…"))
        self.assertIn("Project Number 3 v1.3", body)
        self.assertIn("connect", body)

    def test_leak_checked(self):
        with self.assertRaises(rp.RenderError):
            rp.commit_summary(self.OLD, self.OLD, [entry("x habit-svc", "v1.0", "2026-12-09")],
                              ["fixture-owner/habit-svc"])


if __name__ == "__main__":
    unittest.main()
