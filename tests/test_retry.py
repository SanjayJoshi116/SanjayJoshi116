"""One silent retry after a network error or HTTP 5xx; none after a 4xx."""
import contextlib
import io
import unittest

from support import rp


class Flaky(rp.GitHub):
    """Fails the first `fails` requests with `error`, then answers."""
    RETRY_PAUSE = 0

    def __init__(self, error, fails=1):
        super().__init__("dummy")
        self.error, self.fails, self.calls = error, fails, 0

    def _fetch(self, url, data, headers, raw):
        self.calls += 1
        if self.calls <= self.fails:
            raise self.error
        return '{"ok": true}'


def quietly(fn):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        result = fn()
    return result, buf.getvalue()


class Retry(unittest.TestCase):
    def test_5xx_retried_once(self):
        gh = Flaky(rp.RenderError("HTTP 502", status=502, transient=True))
        result, printed = quietly(lambda: gh.get("/x"))
        self.assertEqual((result, gh.calls, printed), ({"ok": True}, 2, ""))

    def test_timeout_retried_once(self):
        gh = Flaky(rp.RenderError("network error: TimeoutError", transient=True))
        result, printed = quietly(lambda: gh.get("/x"))
        self.assertEqual((result, gh.calls, printed), ({"ok": True}, 2, ""))

    def test_second_failure_propagates(self):
        gh = Flaky(rp.RenderError("HTTP 503", status=503, transient=True), fails=2)
        with self.assertRaises(rp.RenderError) as ctx:
            gh.get("/x")
        self.assertEqual((ctx.exception.status, gh.calls), (503, 2))

    def test_404_not_retried(self):
        gh = Flaky(rp.RenderError("HTTP 404", status=404))
        with self.assertRaises(rp.RenderError):
            gh.get("/x")
        self.assertEqual(gh.calls, 1)

    def test_real_fetch_marks_5xx_and_network_errors_transient(self):
        """GitHub._fetch's own error mapping, through a replay status file."""
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "x.status").write_text("500", encoding="utf-8")
            Path(tmp, "y.status").write_text("404", encoding="utf-8")
            gh = rp.ReplayGitHub(tmp)
            gh.RETRY_PAUSE = 0
            for name, status, transient in (("x", 500, True), ("y", 404, False)):
                with self.assertRaises(rp.RenderError) as ctx:
                    gh.get(f"/{name}")
                self.assertEqual((ctx.exception.status, ctx.exception.transient), (status, transient))


if __name__ == "__main__":
    unittest.main()
