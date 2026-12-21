"""Leak invariants: a private card repo name planted in any field that reaches an output
fails the render, without writing and without the name in the error."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import API, BARE_NAME, CONFIG, NOW_ISO, OWNER_NAME, ROOT, config, render, rp


def private(cfg, title):
    return next(p for p in cfg["projects"]["private"] if p["title"] == title)


def set_field(cfg, path, value):
    """Each case writes `value` into one field. Card #1 (Alpha Tracker) owns the planted repo."""
    alpha, delta = private(cfg, "Alpha Tracker"), private(cfg, "Delta Scripts")
    group = cfg["projects"]["public"]["groups"][0]
    {
        "private title": lambda: alpha.__setitem__("title", f"Alpha {value}"),
        "card summary": lambda: alpha["card"].__setitem__("summary", f"Uses {value} daily."),
        "card tag": lambda: alpha["card"]["tags"].append(value),
        "all projects copy": lambda: delta.__setitem__("summary", f"scripts for {value}"),
        "diagram stage title": lambda: alpha["diagram"]["stages"][0].__setitem__("title", value),
        "diagram stage detail": lambda: alpha["diagram"]["stages"][1].__setitem__("detail", f"see {value}"),
        "case problem": lambda: alpha["case"].__setitem__("problem", f"The {value} repo was slow."),
        "case approach": lambda: alpha["case"].__setitem__("approach", [f"Rewrote {value}", "Added tests"]),
        "case outcome": lambda: alpha["case"].__setitem__("outcome", f"{value} is fast now."),
        "case slug": lambda: alpha["case"].__setitem__("slug", value),
        "version label": lambda: delta.__setitem__("version", f"v1.0 {value}"),
        "group about": lambda: group.__setitem__("about", f"Notebooks from {value}"),
        "about background": lambda: cfg["about"].__setitem__("background", f"Built {value} before."),
        "about off clock": lambda: cfg["about"].__setitem__("off_clock", f"Reads {value} docs."),
    }[path]()


FIELDS = ["private title", "card summary", "card tag", "all projects copy", "diagram stage title",
          "diagram stage detail", "case problem", "case approach", "case outcome", "case slug",
          "version label", "group about", "about background", "about off clock"]
# owner/name is too long for a one-line diagram title or a slug; the bare name covers those.
NAMES = {"owner/name": OWNER_NAME, "bare": BARE_NAME}
SKIP = {("diagram stage title", "owner/name"), ("case slug", "owner/name")}


class PlantedNames(unittest.TestCase):
    def test_every_field_fails_without_printing_the_name(self):
        for field in FIELDS:
            for kind, name in NAMES.items():
                if (field, kind) in SKIP:
                    continue
                with self.subTest(field=field, name=kind):
                    cfg = config()
                    set_field(cfg, field, name)
                    with self.assertRaises(rp.RenderError) as ctx:
                        render(cfg)
                    msg = str(ctx.exception)
                    self.assertIn("private repo name", msg)
                    self.assertNotIn(BARE_NAME, msg.lower())

    def test_slug_case_writes_nothing(self):
        """The spec's scenario end to end: a planted case slug, rendered with --site via the CLI."""
        cfg = config()
        set_field(cfg, "case slug", BARE_NAME)
        import yaml
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "profile.yml"
            data.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
            out = Path(tmp) / "out"
            run = subprocess.run([sys.executable, str(ROOT / "scripts" / "render_profile.py"), "--fixtures", str(API),
                                  "--config", str(data), "--out", str(out), "--now", NOW_ISO, "--site"],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertFalse(out.exists() and any(out.iterdir()))
            self.assertNotIn(BARE_NAME, (run.stdout + run.stderr).lower())


if __name__ == "__main__":
    unittest.main()
