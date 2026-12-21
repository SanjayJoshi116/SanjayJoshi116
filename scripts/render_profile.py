"""Render the profile README's card SVGs from data/profile.yml and the GitHub API.

Usage:
    python scripts/render_profile.py [--require-token] [--site]
    python scripts/render_profile.py --fingerprint PATH
    python scripts/render_profile.py --fixtures DIR --config PATH --out DIR [--now ISO] [--site]

--fixtures replays saved API responses from DIR (no network, used by tests/ and the PR
check) and must write under --out, so a replay never touches the repo's files.

--site also builds the GitHub Pages landing site in site/ (needs Pillow).

Env:
    PROFILE_TOKEN  optional fine-grained read-only PAT. Enables private-repo
                   rotation and private language bytes for allowlisted repos. Card repos
                   are named in data/profile.yml only by card.repo_id; the token resolves
                   each ID to its repo in memory, so no repo name is ever committed.

Everything is fetched and rendered in memory first; files are written only if
every step succeeds, so a failed run never leaves assets half-updated.
"""

import argparse
import hashlib
import http.client
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "data" / "profile.yml"
ASSETS = ROOT / "assets"
README = ROOT / "README.md"
HISTORY = ROOT / "data" / "history.yml"
REGIONS = ("hero", "featured", "pulse", "diagram", "projects", "stack", "activity", "connect")
SHIPPED_DAYS, SHIPPED_MAX, RELEASES_MAX = 30, 3, 10
SITE = ROOT / "site"
PILLOW_PIN = "pillow==13.0.0"
API = "https://api.github.com"
# Pulse ages count calendar days here, matching the IST schedule in render-profile.yml (no DST).
IST = timezone(timedelta(hours=5, minutes=30))

# Aurora on Ink
BLUE = "#58A6FF"
LEAF = "#34D399"
VIOLET = "#8B5CF6"
AMBER = "#F5B544"
CYAN = "#22D3EE"
TEXT = "#F0F6FC"
MUTED = "#9DA7B3"
LANG_COLORS = [BLUE, LEAF, VIOLET, CYAN, "#F472B6", "#C9D1D9"]

# Card surface; check_contrast() proves every text colour stays AA on it.
SURFACE = "#0F1424"

# Landing page themes (--site). Everything on the page, cards and chart included, takes its
# colours from the active theme. `bg` is the page, `panel` the card surface; PAGE_TEXT tokens
# are used for text and checked against both. The light theme uses darker accents, since the
# card palette's blue is about 2.4:1 on white.
PAGE = {
    "light": {"bg": "#FFFFFF", "panel": "#F6F8FA", "text": "#1F2328", "muted": "#59636E", "link": "#0969DA",
              "accent": "#0969DA", "leaf": "#1A7F37", "amber": "#9A6700", "line": "#D1D9E0"},
    "dark": {"bg": "#0D1117", "panel": "#161B22", "text": TEXT, "muted": MUTED, "link": BLUE,
             "accent": BLUE, "leaf": LEAF, "amber": AMBER, "line": "#30363D"},
}
PAGE_TEXT = ("text", "muted", "link", "accent", "leaf", "amber")

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Consolas,Menlo,monospace"


class RenderError(Exception):
    def __init__(self, msg, status=None, transient=False):
        super().__init__(msg)
        self.status = status  # HTTP status code for API errors, so callers never parse the message
        self.transient = transient  # network error or HTTP 5xx: worth one retry


# ---------------------------------------------------------------- GitHub API

class GitHub:
    RETRY_PAUSE = 3  # seconds before the single retry of a transient failure

    def __init__(self, token):
        self.token = token

    def _request(self, url, data=None, auth=True, accept="application/vnd.github+json", raw=False):
        """One retry, silently, after a network error or HTTP 5xx; never after a 4xx."""
        headers = {"Accept": accept, "User-Agent": "profile-renderer"}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            return self._fetch(url, data, headers, raw)
        except RenderError as e:
            if not e.transient:
                raise
        time.sleep(self.RETRY_PAUSE)
        return self._fetch(url, data, headers, raw)

    def _fetch(self, url, data, headers, raw):
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
                return body if raw else body.decode("utf-8")
        except urllib.error.HTTPError as e:
            raise RenderError(f"HTTP {e.code} from {url.split('?')[0]}", status=e.code,
                              transient=500 <= e.code <= 599) from None
        except urllib.error.URLError as e:
            raise RenderError(f"network error: {e.reason}", transient=True) from None
        except (OSError, http.client.HTTPException) as e:
            # Read timeouts and dropped connections surface outside URLError.
            raise RenderError(f"network error: {type(e).__name__}", transient=True) from None

    def get(self, path, auth=True):
        return json.loads(self._request(API + path, auth=auth))

    def graphql(self, query):
        body = json.dumps({"query": query}).encode()
        out = json.loads(self._request(API + "/graphql", data=body))
        if out.get("errors"):
            raise RenderError("GraphQL error")
        return out["data"]

    def html(self, url):
        return self._request(url, auth=False, accept="text/html")

    def raw(self, repo, path):
        """A file's bytes from a repo's default branch, or None if it doesn't exist (404).
        Callers must not print the error message: the URL in it names a private repo."""
        try:
            return self._request(f"{API}/repos/{repo}/contents/{urllib.parse.quote(path)}",
                                 accept="application/vnd.github.raw", raw=True)
        except RenderError as e:
            if e.status == 404:
                return None
            raise


class ReplayGitHub(GitHub):
    """Serves GitHub API responses from fixture files instead of the network (tests, the PR
    check, offline design work). The token is a dummy so token-only paths run.

    File names: a REST path with every run of `/ ? & = : +` turned into `__`, plus `.json`
    (`/repositories/11` -> `repositories__11.json`); a raw file read (`raw=True`) uses the same
    name with no extension, an HTML page (host and path) `.html`. A GraphQL query maps to `graphql__<field>.json`, the first field
    inside `user(...)`, with `__<cursor>` added for later pages. `<name>.status` holding an
    HTTP code makes that request fail with it. Fixture names are fake, so a missing fixture
    is named in the error.
    """

    def __init__(self, folder):
        super().__init__("replay")
        self.folder = Path(folder)

    @staticmethod
    def fixture_name(url, data=None):
        if data is not None:
            query = json.loads(data)["query"]
            m = re.search(r"user\(login:[^)]*\)\s*\{\s*(\w+)", query)
            name = f"graphql__{m.group(1) if m else 'query'}"
            cursor = re.search(r'after:\s*"([^"]+)"', query)
            return name + (f"__{cursor.group(1)}" if cursor else "")
        path = url[len(API):] if url.startswith(API) else url.split("://", 1)[-1]
        return re.sub(r"[/?&=:+]+", "__", path.strip("/"))

    def _fetch(self, url, data, headers, raw):
        name = self.fixture_name(url, data)
        status = self.folder / f"{name}.status"
        if status.is_file():
            code = int(status.read_text(encoding="utf-8").strip())
            raise RenderError(f"HTTP {code} from fixture {name}", status=code, transient=500 <= code <= 599)
        ext = "" if raw else ".html" if headers.get("Accept") == "text/html" else ".json"
        path = self.folder / f"{name}{ext}"
        if not path.is_file():
            raise RenderError(f"no fixture for {name}")
        body = path.read_bytes()
        return body if raw else body.decode("utf-8")


# ---------------------------------------------------------------- card versions

VERSION_FILES = ("VERSION", "pyproject.toml", "package.json")  # auto-detect order; first existing file decides
VERSION_RE = re.compile(r"^[vV]?(\d+)\.(\d+)(?:\.\d+)*(?:[-+.][0-9A-Za-z.-]+)?$")


def decode_text(data):
    """Bytes of a small text file: UTF-16 when it has a UTF-16 BOM (PowerShell 5.1's default),
    else UTF-8 with any BOM dropped. None if it doesn't decode."""
    try:
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            return data.decode("utf-16")
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def version_label(path, data):
    """`v<major>.<minor>` from a version file's bytes, or None if it holds no valid version.
    The raw value is never returned or printed: only digits and dots leave this function."""
    text = decode_text(data)
    if text is None:
        return None

    def table(d, key):
        v = d.get(key) if isinstance(d, dict) else None
        return v if isinstance(v, dict) else {}

    try:
        if path.endswith(".toml"):
            import tomllib  # only needed here; keeps every other mode free of the 3.11+ module
            doc = tomllib.loads(text)
            value = (table(doc, "project").get("version") or table(table(doc, "tool"), "poetry").get("version")
                     or table(doc, "package").get("version"))  # PEP 621, Poetry, Cargo
        elif path.endswith(".json"):
            doc = json.loads(text)
            value = doc.get("version") if isinstance(doc, dict) else None
        else:
            value = text.strip()
    except ValueError:  # TOMLDecodeError and JSONDecodeError
        return None
    m = VERSION_RE.match(value) if isinstance(value, str) else None
    return f"v{int(m[1])}.{int(m[2])}" if m else None


def version_source(project, n):
    """card #n's `version_from`, normalised: None (auto-detect), "manual", or a repo path.
    Checked on every run, token or not, so a bad value fails locally before CI."""
    if "version_from" in project:
        raise RenderError(f"private card #{n}: version_from belongs under card:, not on the project")
    source = project["card"].get("version_from")
    if source is None:
        return None
    if not isinstance(source, str) or not source.strip().lstrip("/") or ".." in source:
        raise RenderError(f"private card #{n}: version_from must be a file path in the repo or 'manual'")
    source = source.strip().lstrip("/")
    return "manual" if source.casefold() == "manual" else source


def card_version(gh, repo, source, n):
    """The version label read from card #n's repo (whose readability is already checked), or
    None for `manual`. Errors name the card by number only, never the repo, a path's content
    or the value."""
    if source == "manual":
        return None
    for path in [source] if source else VERSION_FILES:
        try:
            data = gh.raw(repo, path)
        except RenderError as e:
            if e.status == 403:
                raise RenderError(f"private card #{n}: the token can't read file contents (it needs "
                                  "Contents: read, or the API rate limit was hit); grant it or set "
                                  "version_from: manual") from None
            reason = f"HTTP {e.status}" if e.status else "network error"
            raise RenderError(f"private card #{n}: could not read its version file ({reason})") from None
        if data is None:
            continue
        label = version_label(path, data)
        if not label:
            raise RenderError(f"private card #{n}: its version file has no valid version "
                              "(expected e.g. 1.2.3); fix it or set card.version_from")
        return label
    if source:
        raise RenderError(f"private card #{n}: its version_from file was not found")
    raise RenderError(f"private card #{n}: no version file found ({', '.join(VERSION_FILES)}); "
                      "set card.version_from")


def check_card_repo_ids(cfg):
    """Offline checks, every run: card repos are named only by `card.repo_id` (GitHub's numeric
    repository ID), never by `card.repo`, since data/profile.yml is public. Errors name cards
    by number and never print a value."""
    cards = [p for p in cfg["projects"]["private"] if "card" in p]
    seen = set()
    for n, p in enumerate(cards, 1):
        card = p["card"] if isinstance(p["card"], dict) else {}
        if "repo" in card:
            raise RenderError(f"private card #{n}: card.repo is not allowed in data/profile.yml; "
                              "name the repo by card.repo_id")
        if "repo_id" in card:
            rid = card["repo_id"]
            if type(rid) is not int or rid <= 0:
                raise RenderError(f"private card #{n}: repo_id must be a positive number")
            if rid in seen:
                raise RenderError(f"private card #{n}: repo_id repeats an earlier card's")
            seen.add(rid)

    allowed = {id(p) for p in cards}

    def stray(node, key):  # `key` under any other `card:` in the file
        if isinstance(node, dict):
            card = node.get("card")
            if isinstance(card, dict) and key in card and id(node) not in allowed:
                return True
            return any(stray(v, key) for v in node.values())
        return isinstance(node, list) and any(stray(v, key) for v in node)
    if stray(cfg, "repo"):
        raise RenderError("card.repo is not allowed in data/profile.yml; name the repo by card.repo_id")
    if stray(cfg, "repo_id"):
        raise RenderError("repo_id only works under a private project's card")
    for i, p in enumerate(cfg["projects"]["private"], 1):
        if "repo_id" in p:
            raise RenderError(f"private project #{i}: repo_id belongs under card:")


def resolve_card_repos(cfg, gh):
    """With a token, resolve each card's repo_id to its owner/name, in memory only, so
    gather(), card_version() and the leak checks read card["repo"] as before. The request
    URL carries only the ID, but errors still name the card by number and print nothing else."""
    if not gh.token:
        return
    cards = [p for p in cfg["projects"]["private"] if "card" in p]
    for n, p in enumerate(cards, 1):
        card = p["card"] or {}
        if "repo_id" in card:
            try:
                repo = gh.get(f"/repositories/{card['repo_id']}")["full_name"]
            except (RenderError, KeyError, TypeError):
                raise RenderError(f"private card #{n} is not readable with the token") from None
            p["card"] = {**card, "repo": repo}


def card_repos(cfg):
    """Private card repos in file order; empty unless every card names one, since rotation needs them all."""
    repos = [(p["card"] or {}).get("repo") for p in cfg["projects"]["private"] if "card" in p]
    return repos if repos and all(repos) else []


def watched_public(cfg, repos):
    """Public repos whose pushes can change the render: not forks, not hidden (unless featured),
    and not the profile repo, whose own asset commits would otherwise re-trigger every poll."""
    user = cfg["user"].lower()
    hidden = set(cfg["projects"]["public"].get("hide") or []) - {e["repo"] for e in cfg["featured"]["public"]}
    return [r for r in repos if not r["fork"] and r["name"] not in hidden and r["name"].lower() != user]


PUBLIC_REPOS_QUERY = """{ user(login: %s) { repositories(first: 100, after: %s, privacy: PUBLIC,
  ownerAffiliations: [OWNER]) { pageInfo { hasNextPage endCursor } nodes { name isFork isPrivate
  stargazerCount pushedAt createdAt url description primaryLanguage { name } } } } }"""


def public_repos(gh, user):
    """Every public repo the user owns, in the REST repo shape gather() reads.

    With a token: GraphQL with privacy: PUBLIC, so GitHub filters server side and no
    private repo is ever returned (never enumerate them), while the calls count against
    the token's limit instead of the shared runner IP's 60/hr. Without a token, or if
    GitHub rejects it (HTTP 401), the unauthenticated REST listing, which only ever
    returns public repos. Both paths page through everything; the isPrivate/private
    check is a second guard, not the filter.
    """
    if gh.token:
        try:
            repos, cursor = [], None
            while True:
                q = PUBLIC_REPOS_QUERY % (json.dumps(user), json.dumps(cursor))
                page = gh.graphql(q)["user"]["repositories"]
                for n in page["nodes"]:
                    if n["isPrivate"]:
                        continue
                    repos.append({"name": n["name"], "fork": n["isFork"], "private": False,
                                  "stargazers_count": n["stargazerCount"],
                                  "pushed_at": n["pushedAt"] or n["createdAt"], "html_url": n["url"],
                                  "description": n["description"],
                                  "language": (n["primaryLanguage"] or {}).get("name")})
                if not page["pageInfo"]["hasNextPage"]:
                    return repos
                cursor = page["pageInfo"]["endCursor"]
        except RenderError as e:
            if e.status != 401:
                raise
    repos, n = [], 1
    while True:
        batch = gh.get(f"/users/{user}/repos?per_page=100&type=owner&page={n}", auth=False)
        repos += [r for r in batch if not r.get("private", True)]
        if len(batch) < 100:
            return repos
        n += 1


def gather(cfg, gh):
    user = cfg["user"]
    repos = {r["name"]: r for r in public_repos(gh, user)}
    own = [r for r in repos.values() if not r["fork"]]

    public = []
    for entry in cfg["featured"]["public"]:
        r = repos.get(entry["repo"])
        if r and not r["fork"]:
            public.append({**entry, "stars": r["stargazers_count"], "pushed": r["pushed_at"],
                           "url": r["html_url"]})
    public.sort(key=lambda e: e["pushed"], reverse=True)
    if len(public) < 2:
        raise RenderError("fewer than 2 public allowlist repos found")

    # Featured private candidates: projects with a card, title/version defined once on the project.
    # Titles identify a private project everywhere (versions, case pages), so they must be unique.
    dup = sorted(t for t, c in Counter(p["title"] for p in cfg["projects"]["private"]).items() if c > 1)
    if dup:
        raise RenderError(f"private projects share a title: {', '.join(dup)}")
    # One pass: each card's entry (with a token: repo readable, push time, version read from the
    # repo unless `manual`) and the All projects copy carrying the same resolved version, so
    # cards, pulse rows, All projects and the site all show one label.
    private_cfg, private_all = [], []
    for p in cfg["projects"]["private"]:
        if "card" in p:
            n = len(private_cfg) + 1
            if not p.get("version"):
                raise RenderError(f"private project {p['title']!r} has a card but no version")
            source = version_source(p, n)
            entry = {**p["card"], "title": p["title"], "version": p["version"]}
            if gh.token and entry.get("repo"):
                try:
                    entry["pushed"] = gh.get(f"/repos/{entry['repo']}")["pushed_at"]
                except RenderError:
                    raise RenderError(f"private card #{n} is not readable with the token") from None
                entry["version"] = card_version(gh, entry["repo"], source, n) or p["version"]
            private_cfg.append(entry)
            p = {**p, "version": entry["version"]}
        elif "version_from" in p:
            raise RenderError(f"private project #{len(private_all) + 1}: version_from only works under a card")
        private_all.append(p)
    if len(private_cfg) < 2:
        raise RenderError("fewer than 2 private projects have a card")
    private = [dict(e) for e in private_cfg]
    private_repos = []
    if gh.token and card_repos(cfg):
        private_repos = [e["repo"] for e in private]
        private.sort(key=lambda e: e["pushed"], reverse=True)
    # System diagram: at most one private project carries one; copy only, no API data.
    with_diagram = [p for p in cfg["projects"]["private"] if p.get("diagram")]
    if len(with_diagram) > 1:
        raise RenderError("only one private project may have a diagram")
    diagram = None
    if with_diagram:
        stages = with_diagram[0]["diagram"].get("stages") or []
        if not 3 <= len(stages) <= 6:
            raise RenderError(f"a diagram needs 3 to 6 stages, found {len(stages)}")
        for i, s in enumerate(stages):
            if not (isinstance(s, dict) and s.get("title") and s.get("detail")):
                raise RenderError(f"diagram stage {i + 1} needs a title and a detail")
        diagram = {"title": with_diagram[0]["title"], "stages": stages}

    # Pulse rows: every card project, newest push first. None without a token (left untouched);
    # empty with a token but no card repos (region and pulse.svg removed).
    if private_repos:
        pulse = [{k: e[k] for k in ("title", "version", "pushed")} for e in private]
    else:
        pulse = [] if gh.token else None

    # All projects table: curated rows in file order, then any other public repo from the API.
    pub_cfg = cfg["projects"]["public"]
    hidden = set(pub_cfg.get("hide") or [])
    groups = pub_cfg.get("groups") or []
    for i, g in enumerate(groups):
        missing = [k for k in ("title", "stack", "about", "repos") if not g.get(k)]
        if missing:
            raise RenderError(f"public group #{i + 1} is missing {', '.join(missing)}")
    listed = [e["repo"] for e in pub_cfg.get("repos") or []] + [n for g in groups for n in g["repos"]]
    dup = sorted(n for n, c in Counter(listed).items() if c > 1)
    if dup:
        raise RenderError(f"public repo listed more than once in data/profile.yml: {', '.join(dup)}")
    rows, seen = [], set()
    for entry in pub_cfg.get("repos") or []:
        r = repos.get(entry["repo"])
        if r and not r["fork"] and entry["repo"] not in hidden:
            rows.append({**entry, "url": r["html_url"], "stars": r["stargazers_count"]})
            seen.add(entry["repo"])
    seen.update(n for g in groups for n in g["repos"])
    # Same filter the poll watches, so a repo shown here is one whose pushes trigger a render.
    extra = [r for r in watched_public(cfg, own) if r["name"] not in seen | hidden]
    for r in sorted(extra, key=lambda r: r["pushed_at"], reverse=True):
        about = (r["description"] or "").split(". ")[0].strip().rstrip(".")
        rows.append({"repo": r["name"], "url": r["html_url"], "stars": r["stargazers_count"],
                     "stack": [r["language"]] if r["language"] else [],
                     "about": about if len(about) <= 100 else about[:99].rstrip() + "…"})
    # Groups: one row each, after every individual row; missing or hidden members are skipped.
    for g in groups:
        members = [{"repo": n, "url": repos[n]["html_url"]} for n in g["repos"]
                   if n in repos and not repos[n]["fork"] and n not in hidden]
        if members:
            rows.append({"title": g["title"], "members": members, "stack": g["stack"], "about": g["about"]})

    # Stats. Daily contribution counts feed the hero chart; the total is their sum.
    if gh.token:
        q = ('{ user(login: "%s") { contributionsCollection { contributionCalendar '
             '{ weeks { contributionDays { date contributionCount } } } } } }' % user)
        cal = gh.graphql(q)["user"]["contributionsCollection"]["contributionCalendar"]
        days = sorted((d["date"], d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"])
    else:
        page = gh.html(f"https://github.com/users/{user}/contributions")
        ids = re.findall(r'data-date="([\d-]+)" id="(contribution-day-component-[\d-]+)"', page)
        tips = dict(re.findall(r'for="(contribution-day-component-[\d-]+)"[^>]*>([^<]*)', page))
        days = []
        for date, cid in ids:
            tip = tips.get(cid, "")
            m = re.match(r"(\d+) contributions?", tip)
            if not m and not tip.startswith("No contributions"):
                raise RenderError("could not read contribution calendar")
            days.append((date, int(m.group(1)) if m else 0))
        days.sort()
    if len(days) < 14:
        raise RenderError("could not read contribution calendar")
    stats = {
        "contributions": sum(n for _, n in days),
        "commits": gh.get(f"/search/commits?q=author:{user}&per_page=1")["total_count"],
        "prs": gh.get(f"/search/issues?q=author:{user}+type:pr&per_page=1")["total_count"],
        "stars": sum(r["stargazers_count"] for r in own),
        "repos": sum(len(r.get("members", [r])) for r in rows),
    }

    # Languages: listed public repos plus allowlisted private repos (aggregate only).
    exclude = set(cfg["languages"].get("exclude", []))
    totals = {}
    sources = ([f"/repos/{user}/{r['name']}/languages" for r in own if r["name"] not in hidden]
               + [f"/repos/{p}/languages" for p in private_repos])
    for src in sources:
        for lang, n in gh.get(src).items():
            if lang not in exclude:
                totals[lang] = totals.get(lang, 0) + n
    if not totals:
        raise RenderError("no language data")

    # public_all: every public candidate (newest first) with its URL, for case-study pages.
    return {"public": public[:2], "private": private[:2], "public_all": public,
            "stats": stats, "langs": totals, "days": days,
            "rows": rows, "private_all": private_all, "pulse": pulse, "diagram": diagram,
            "private_repos": [e["repo"] for e in private_cfg if e.get("repo")]}


# ---------------------------------------------------------------- case studies

CASE_FIELDS = ("problem", "approach", "outcome", "slug")


def case_studies(cfg, data):
    """Validate every `case` block and return one page model per case study.

    Allowed on featured candidates only: `featured.public` entries and private projects
    with a card. Runs on every render (the README ignores the result), so a bad block
    fails locally too. A public candidate whose repo is missing or a fork gets no page.
    """
    def fail(title, msg):
        raise RenderError(f"case study for {title!r}: {msg}")

    def text(title, case, key):
        v = case.get(key)
        if not (isinstance(v, str) and v.strip()):
            fail(title, f"needs a non-empty {key}")
        return " ".join(v.split())

    candidates = [(e, False) for e in cfg["featured"]["public"]]
    candidates += [(p, True) for p in cfg["projects"]["private"] if "card" in p]

    # Any other `case` key anywhere in the file (under card:, diagram:, a group, the top level…)
    # is a mistake that would otherwise be ignored. Paths hold keys and indexes only, no names.
    allowed = {id(e) for e, _ in candidates}

    def stray(node, path):
        if isinstance(node, dict):
            if "case" in node and id(node) not in allowed:
                raise RenderError(f"a case block at {path or 'the top level'} is not allowed; put it on a "
                                  "featured.public entry or a private project with a card")
            for k, v in node.items():
                stray(v, f"{path}.{k}" if path else str(k))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                stray(v, f"{path}[{i}]")

    stray(cfg, "")
    urls = {e["repo"]: e["url"] for e in data["public_all"]}
    pages, by_slug = [], {}
    for e, private in candidates:
        case = e.get("case")
        if case is None:
            continue
        title = e["title"]
        if not isinstance(case, dict):
            fail(title, "case must be a mapping")
        unknown = sorted(set(case) - set(CASE_FIELDS))
        if unknown:
            fail(title, f"unknown field {', '.join(unknown)}")
        problem, outcome = text(title, case, "problem"), text(title, case, "outcome")
        if "approach" in case:
            steps = case["approach"]
            if not (isinstance(steps, list) and steps and all(isinstance(x, str) and x.strip() for x in steps)):
                fail(title, "approach must be a non-empty list of steps")
            approach = [(" ".join(x.split()), None) for x in steps]
        elif private and e.get("diagram"):
            approach = [(st["title"], st["detail"]) for st in e["diagram"]["stages"]]
        else:
            fail(title, "needs an approach (only a private project with a diagram may leave it out)")
        page_slug = case.get("slug", slug(title))
        if not (isinstance(page_slug, str) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", page_slug)):
            fail(title, "case.slug must be lowercase letters, digits and single hyphens" if "slug" in case
                 else "the title gives no usable page address; set case.slug")
        if page_slug in by_slug:
            # The slug itself is never printed: it may equal a private repo name.
            raise RenderError(f"case studies for {by_slug[page_slug]!r} and {title!r} have the same page "
                              "address; set a different case.slug")
        by_slug[page_slug] = title
        page = {"slug": page_slug, "title": title, "private": private, "problem": problem,
                "approach": approach, "outcome": outcome}
        if private:
            card = e["card"]
            page.update(summary=card["summary"], tags=card["tags"], version=next(q["version"] for q in data["private_all"] if q["title"] == title),
                        **{"with": e.get("with")})
        else:
            if e["repo"] not in urls:
                continue  # repo missing or a fork: no page, same as the featured cards
            page.update(summary=e["summary"], tags=e["tags"], url=urls[e["repo"]], repo=e["repo"])
        pages.append(page)
    # The site finds a project's page by (private, title), so a title with a page must be unique.
    titles = Counter((pr, e["title"]) for e, pr in candidates)
    for c in pages:
        if titles[(c["private"], c["title"])] > 1:
            raise RenderError(f"case study for {c['title']!r}: another featured candidate has the same title")
    return pages


# ---------------------------------------------------------------- contrast

def _rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def _lum(hex_or_rgb):
    rgb = hex_or_rgb if isinstance(hex_or_rgb, tuple) else _rgb(hex_or_rgb)
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ratio(fg, bg):
    l1, l2 = sorted((_lum(fg), _lum(bg)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def check_contrast():
    """Every text colour against the background it sits on: the flat card surface (SVGs and
    og.png) and each landing-page theme."""
    # Violet is decorative only (accent lines, language bar); it's not used for text.
    surfaces = [("card", SURFACE, (TEXT, MUTED, BLUE, LEAF, AMBER, CYAN))]
    surfaces += [(f"page {t} {surface}", c[surface], tuple(c[k] for k in PAGE_TEXT))
                 for t, c in PAGE.items() for surface in ("bg", "panel")]
    worst = {f"{name} {fg}": _ratio(fg, bg) for name, bg, fgs in surfaces for fg in fgs}
    failing = {k: round(v, 2) for k, v in worst.items() if v < 4.5}
    if failing:
        raise RenderError(f"text contrast below 4.5:1: {failing}")
    return worst


# ---------------------------------------------------------------- SVG helpers

def text_w(s, size, bold=False, avg=0.56):
    # avg is a deliberately wide per-char estimate so overflow checks hold across system fonts
    return len(s) * size * (0.6 if bold else avg)


def svg_measure(size):
    """Estimated width of SVG copy at `size`, for wrap()."""
    return lambda s: text_w(s, size, avg=0.52)


def wrap(s, measure, max_w, max_lines, box="its text box"):
    """Wrap by `measure(text) -> width`. A single word wider than the box fails; too many
    lines end with '…', dropping words until the last line still fits."""
    words, lines, cur = s.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if measure(trial) <= max_w:
            cur = trial
        elif measure(w) > max_w:
            raise RenderError(f"the word {w!r} is too wide for {box}; shorten it")
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1].split()
        while True:
            line = " ".join(last).rstrip(" ,.;") + "…"
            if not last or measure(line) <= max_w:
                break
            last.pop()
        lines[-1] = line
    return lines


def fmt(n):
    return f"{n:,}"


def svg_open(w, h, title, desc, extra_css=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-labelledby="t d">'
        f'<title id="t">{escape(title)}</title><desc id="d">{escape(desc)}</desc>'
        f"<style>text{{font-family:{SANS}}}.m{{font-family:{MONO}}}{extra_css}</style>"
    )


def surface(w, h, rx, accent=(BLUE, VIOLET), edge=None, grid=False):
    """Flat dark card: solid surface, top accent line, hairline border. Returns defs+background."""
    a1, a2 = accent
    edge_svg = ""
    if edge:
        edge_svg = (
            f'<rect x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" rx="{rx - 1}" fill="none" stroke="{edge}" '
            f'stroke-width="3" stroke-opacity=".35" filter="url(#glow)"/>'
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{rx}" fill="none" '
            f'stroke="{edge}" stroke-opacity=".6"/>'
        )
    grid_def = grid_svg = ""
    if grid:
        grid_def = ('<pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse">'
                    '<circle cx="1.5" cy="1.5" r="1" fill="#fff" fill-opacity=".06"/></pattern>')
        grid_svg = f'<rect width="{w}" height="{h}" fill="url(#dots)"/>'
    return (
        "<defs>"
        f'<clipPath id="frame"><rect width="{w}" height="{h}" rx="{rx}"/></clipPath>'
        '<filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="4"/></filter>'
        '<linearGradient id="accent" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0" stop-color="{a1}" stop-opacity="0"/><stop offset=".25" stop-color="{a1}"/>'
        f'<stop offset=".75" stop-color="{a2}"/><stop offset="1" stop-color="{a2}" stop-opacity="0"/>'
        "</linearGradient>"
        + grid_def
        + "</defs>"
        + '<g clip-path="url(#frame)">'
        + f'<rect width="{w}" height="{h}" fill="{SURFACE}"/>'
        + grid_svg
        + f'<rect width="{w}" height="2" fill="url(#accent)"/>'
        + "</g>"
        + f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{rx}" fill="none" stroke="#fff" stroke-opacity=".1"/>'
        + edge_svg
    )


def badge(label, color, x=36, y=44):
    """Section label with a coloured status dot."""
    return (
        f'<circle cx="{x + 3.5}" cy="{y - 4}" r="3.5" fill="{color}"/>'
        f'<text x="{x + 14}" y="{y}" font-size="12.5" font-weight="600" fill="{color}">{label}</text>'
    )


def pills(tags, x, y, max_x, size=11.5):
    out = []
    for tag in tags:
        w = text_w(tag, size) + 18
        if x + w > max_x:
            print(f"warning: dropped tag {tag!r} (no room)", file=sys.stderr)
            break
        out.append(
            f'<rect x="{x}" y="{y}" width="{w:.0f}" height="22" rx="11" fill="#fff" fill-opacity=".08" '
            f'stroke="#fff" stroke-opacity=".18"/>'
            f'<text x="{x + w / 2:.1f}" y="{y + 15}" font-size="{size}" fill="{TEXT}" text-anchor="middle">{escape(tag)}</text>'
        )
        x += w + 8
    return "".join(out)


# ---------------------------------------------------------------- assets

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def weekly(days):
    """Daily (date, count) pairs, oldest first, summed into weeks; the last week may be partial."""
    return [(days[i][0], sum(n for _, n in days[i:i + 7])) for i in range(0, len(days), 7)]


def weekly_peak(weeks):
    return max(n for _, n in weeks)


def chart_points(weeks, x0, x1, top, base):
    """Weekly totals scaled into a price-line box: the hero SVG and the site chart share it."""
    peak = weekly_peak(weeks) or 1  # an all-zero year draws a flat line
    step = (x1 - x0) / (len(weeks) - 1)
    return [(x0 + i * step, base - n / peak * (base - top)) for i, (_, n) in enumerate(weeks)]


ABOUT_FIELDS = ("background", "off_clock")


def check_about(cfg):
    """`about` is optional, and so is each field; an unknown key is a typo and fails."""
    about = cfg.get("about") or {}
    if not isinstance(about, dict):
        raise RenderError("about must be a mapping with background and/or off_clock")
    unknown = sorted(set(about) - set(ABOUT_FIELDS))
    if unknown:
        raise RenderError(f"about has unknown keys: {', '.join(map(str, unknown))}")


def hero_rows(cfg, data):
    """(label, copy) rows drawn under the hero's intro and chart, shared with its alt text.
    "Now building" comes from the featured cards, so it follows the rotation on its own."""
    about = cfg.get("about") or {}
    now = (" · ".join(e["title"] for e in data["private"]) + " in private · "
           + data["public"][0]["title"] + " in public")
    rows = [("Background", about.get("background")), ("Now building", now), ("Off the clock", about.get("off_clock"))]
    return [(label, str(text).strip()) for label, text in rows if text and str(text).strip()]


HERO_ROW_COLORS = (BLUE, LEAF, CYAN)


def render_hero(cfg, data):
    stats, days = data["stats"], data["days"]
    rows = [(label, wrap(text, svg_measure(14), 620, 2, box="a hero row")) for label, text in hero_rows(cfg, data)]
    band_top = 260
    h = band_top + 18 + sum(len(lines) * 20 + 14 for _, lines in rows) + 14
    w = 840
    intro = wrap(cfg["intro"], svg_measure(17), 360, 4)

    # Contribution chart: weekly totals drawn like a price line.
    weeks = weekly(days)
    x0, x1, top, base = 470, 800, 92, 196
    peak = weekly_peak(weeks)
    pts = chart_points(weeks, x0, x1, top, base)
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{x0},{base} {line} {x1},{base}"
    lx, ly = pts[-1]
    start_label = f"{MONTHS[int(weeks[0][0][5:7]) - 1]} {weeks[0][0][:4]}"

    # The base styles are the final frame, so renderers that skip animation still show the full chart.
    css = (
        ".ln{stroke-dasharray:1;animation:draw 1.8s cubic-bezier(.3,.7,.2,1) both}"
        "@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}"
        ".fd{animation:fade .6s 1.4s ease-out both}@keyframes fade{from{opacity:0}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    )
    desc = (f"{cfg['intro']} " + "".join(f"{label}: {text.rstrip('.')}. " for label, text in hero_rows(cfg, data))
            + f"{fmt(stats['contributions'])} contributions in the past year, peaking at {peak} in one week.")
    band = f'<line x1="40" y1="{band_top}" x2="{w - 40}" y2="{band_top}" stroke="#fff" stroke-opacity=".1"/>'
    y = band_top + 18
    for i, (label, lines) in enumerate(rows):
        color = HERO_ROW_COLORS[i % len(HERO_ROW_COLORS)]
        band += f'<text x="40" y="{y + 15}" font-size="12.5" font-weight="600" fill="{color}">{label}</text>'
        band += "".join(f'<text x="180" y="{y + 15 + j * 20}" font-size="14" fill="{TEXT}">{escape(l)}</text>'
                        for j, l in enumerate(lines))
        y += len(lines) * 20 + 14
    return (
        svg_open(w, h, cfg["name"], desc, css)
        + surface(w, h, 20, accent=(BLUE, LEAF))
        + f'<text x="40" y="96" font-size="44" font-weight="800" fill="{TEXT}" letter-spacing="-1.2">'
          f'{escape(cfg["name"])}</text>'
        + "".join(
            f'<text x="40" y="{138 + i * 26}" font-size="17" fill="{MUTED}">{escape(l)}</text>'
            for i, l in enumerate(intro)
        )
        + f'<text x="{x0}" y="56" font-size="14" fill="{MUTED}">'
          f'<tspan font-weight="700" fill="{TEXT}">{fmt(stats["contributions"])}</tspan> contributions in the past year</text>'
        + f'<line x1="{x0}" y1="{top}" x2="{x1}" y2="{top}" stroke="#fff" stroke-opacity=".14" stroke-dasharray="3 4"/>'
        + f'<text x="{x1}" y="{top - 8}" font-size="11.5" fill="{MUTED}" text-anchor="end">peak {peak} a week</text>'
        + f'<line x1="{x0}" y1="{base}" x2="{x1}" y2="{base}" stroke="#fff" stroke-opacity=".2"/>'
        + f'<polygon class="fd" points="{area}" fill="{LEAF}" fill-opacity=".09"/>'
        + f'<polyline class="ln" pathLength="1" points="{line}" fill="none" stroke="{LEAF}" stroke-width="2" '
          f'stroke-linejoin="round" stroke-linecap="round"/>'
        + f'<g class="fd"><circle cx="{lx:.1f}" cy="{ly:.1f}" r="7" fill="{LEAF}" fill-opacity=".2"/>'
          f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.5" fill="{LEAF}"/></g>'
        + f'<text x="{x0}" y="218" font-size="11.5" fill="{MUTED}">{start_label}</text>'
        + f'<text x="{x1}" y="218" font-size="11.5" fill="{MUTED}" text-anchor="end">This week</text>'
        + band
        + "</svg>"
    )


CARD_LABELS = {False: "Public repo", True: "Private, in development"}


def card_corner(entry, private):
    """Top-right of a featured card: the version for private work, stars for a public repo."""
    return entry["version"] if private else f"★ {entry['stars']}"


def render_card(entry, private):
    w, h = 420, 200
    label, corner = CARD_LABELS[private], card_corner(entry, private)
    color, accent = (AMBER, (AMBER, VIOLET)) if private else (BLUE, (BLUE, VIOLET))
    summary = wrap(entry["summary"], svg_measure(13.5), w - 72, 2)
    kind = "Private project" if private else "Public repo"
    body = (
        badge(label, color)
        + f'<rect x="{w - 36 - text_w(corner, 12, True) - 16:.0f}" y="28" width="{text_w(corner, 12, True) + 16:.0f}" '
          f'height="22" rx="11" fill="#fff" fill-opacity=".08" stroke="#fff" stroke-opacity=".16"/>'
        + f'<text x="{w - 36 - (text_w(corner, 12, True) + 16) / 2:.1f}" y="43" font-size="12" font-weight="600" '
          f'fill="{TEXT}" text-anchor="middle">{escape(corner)}</text>'
        + f'<text x="36" y="84" font-size="25" font-weight="800" fill="{TEXT}" letter-spacing="-.4">{escape(entry["title"])}</text>'
        + "".join(
            f'<text x="36" y="{108 + i * 19}" font-size="13.5" fill="{MUTED}">{escape(line)}</text>'
            for i, line in enumerate(summary)
        )
        + pills(entry["tags"], 36, 148, w - 36)
    )
    return (
        svg_open(w, h, f"{entry['title']} ({kind})", entry["summary"])
        + surface(w, h, 16, accent=accent, edge=AMBER if private else None)
        + body
        + "</svg>"
    )


def render_stack(cfg):
    groups = cfg["stack"]
    colors = [BLUE, LEAF, CYAN, TEXT]
    w, row_h, pad, head = 840, 54, 10, 44
    h = head + pad * 2 + len(groups) * row_h
    # The README has no heading for this card, so it names itself.
    rows_svg = [f'<text x="28" y="34" font-size="13" font-weight="600" fill="{MUTED}">Tech stack</text>']
    for i, (label, tools) in enumerate(groups.items()):
        y = head + pad + i * row_h
        if not i:
            rows_svg.append(f'<line x1="24" y1="{y}" x2="{w - 24}" y2="{y}" stroke="#fff" stroke-opacity=".08"/>')
        if i:
            rows_svg.append(f'<line x1="24" y1="{y}" x2="{w - 24}" y2="{y}" stroke="#fff" stroke-opacity=".08"/>')
        rows_svg.append(badge(escape(label), colors[i % len(colors)], x=28, y=y + 31))
        x, max_x = 168, w - 24
        for tool in tools:
            tw = text_w(tool, 13) + 24
            if x + tw > max_x:
                raise RenderError(f"stack row {label!r} overflows; shorten it")
            rows_svg.append(
                f'<rect x="{x}" y="{y + 13}" width="{tw:.0f}" height="28" rx="14" fill="#fff" fill-opacity=".07" '
                f'stroke="#fff" stroke-opacity=".16"/>'
                f'<text x="{x + tw / 2:.1f}" y="{y + 31.5}" font-size="13" fill="{TEXT}" text-anchor="middle">{escape(tool)}</text>'
            )
            x += tw + 8
    desc = "; ".join(f"{k}: {', '.join(v)}" for k, v in groups.items())
    return (
        svg_open(w, h, "Tech stack", desc)
        + surface(w, h, 16, accent=(BLUE, VIOLET))
        + "".join(rows_svg)
        + "</svg>"
    )


STAT_TILES = [("commits", "public commits"), ("prs", "pull requests"), ("stars", "stars earned"),
              ("repos", "public repos")]


def render_stats(stats):
    w, h = 420, 200
    tile_svg = ""
    for i, (key, label) in enumerate(STAT_TILES):
        x = 36 + (i % 2) * 176
        y = 100 + (i // 2) * 58
        tile_svg += (
            f'<text x="{x}" y="{y}" font-size="30" font-weight="800" fill="{TEXT}" letter-spacing="-.6">{fmt(stats[key])}</text>'
            f'<text x="{x}" y="{y + 20}" font-size="12.5" fill="{MUTED}">{label}</text>'
        )
    return (
        svg_open(w, h, "GitHub activity", stats_alt(stats))
        + surface(w, h, 16, accent=(LEAF, BLUE))
        + badge("GitHub activity", LEAF)
        + tile_svg
        + "</svg>"
    )


def stats_alt(stats):
    return "GitHub activity: " + ", ".join(f"{fmt(stats[k])} {label}" for k, label in STAT_TILES) + "."


def lang_shares(langs, top):
    """(name, share, colour) for the top languages plus Other; one source for the card and its alt text."""
    total = sum(langs.values())
    ranked = sorted(langs.items(), key=lambda kv: kv[1], reverse=True)
    shown = ranked[:top]
    other = total - sum(n for _, n in shown)
    parts = [(name, n / total, LANG_COLORS[i % len(LANG_COLORS)]) for i, (name, n) in enumerate(shown)]
    if other:
        parts.append(("Other", other / total, "#4B5563"))
    return parts


def langs_alt(langs, top):
    return "Top languages by code size: " + ", ".join(f"{n} {f * 100:.1f}%" for n, f, _ in lang_shares(langs, top)) + "."


def render_langs(langs, top):
    w, h = 420, 200
    parts = lang_shares(langs, top)
    bar_x, bar_w, x = 36, w - 72, 36.0
    seg = ""
    for _, frac, color in parts:
        sw = frac * bar_w
        seg += f'<rect x="{x:.2f}" y="66" width="{sw:.2f}" height="10" fill="{color}"/>'
        x += sw
    legend = ""
    for i, (name, frac, color) in enumerate(parts[:top]):
        lx = 36 + (i % 2) * 176
        ly = 108 + (i // 2) * 24
        legend += (
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{color}"/>'
            f'<text x="{lx + 16}" y="{ly}" font-size="13" fill="{TEXT}">{escape(name)}</text>'
            f'<text x="{lx + 160}" y="{ly}" font-size="12.5" fill="{MUTED}" text-anchor="end">{frac * 100:.1f}%</text>'
        )
    return (
        svg_open(w, h, "Top languages", langs_alt(langs, top))
        + surface(w, h, 16, accent=(BLUE, CYAN))
        + badge("Top languages", BLUE)
        + f'<clipPath id="bar"><rect x="{bar_x}" y="66" width="{bar_w}" height="10" rx="5"/></clipPath>'
        + f'<g clip-path="url(#bar)">{seg}</g>'
        + legend
        + "</svg>"
    )


def pulse_age(pushed, now):
    """(days, short, long) for a pushed_at timestamp, bucketed so the strip never shows a raw date."""
    # Python < 3.11 can't parse a trailing "Z"; `now` is IST, so days are IST calendar days.
    pushed_at = datetime.fromisoformat(pushed.replace("Z", "+00:00")).astimezone(now.tzinfo)
    days = max(0, (now.date() - pushed_at.date()).days)
    if days == 0:
        return days, "today", "today"
    for limit, unit, size in ((14, "d", 1), (63, "w", 7), (None, "mo", 30)):
        if limit is None or days < limit:
            n = days // size
            word = {"d": "day", "w": "week", "mo": "month"}[unit]
            return days, f"{n}{unit} ago", f"{n} {word}{'s' if n != 1 else ''} ago"


FRESH_DAYS = 7  # active within a week: green dot on the pulse strip, green age on the site


def pulse_alt(rows, now, shipped_entries=()):
    alt = "Private work, last active: " + ", ".join(f"{r['title']} {pulse_age(r['pushed'], now)[2]}" for r in rows)
    return alt + (f". {shipped_text(shipped_entries)}" if shipped_entries else "")


def render_pulse(rows, now, shipped_entries=()):
    """One row per private card project: recency dot, title, version, relative age, then a
    "Recently shipped" footer when the ledger has recent releases. No repo data."""
    w, top, row_h = 860, 60, 30
    footer = wrap(shipped_text(shipped_entries), svg_measure(12.5), w - 72, 2, box="the pulse footer") \
        if shipped_entries else []
    rows_bottom = top + row_h * (len(rows) - 1) + 14
    h = top + row_h * len(rows) + 6 + (16 + 19 * len(footer) if footer else 0)
    body = f'<text x="36" y="38" font-size="13" font-weight="600" fill="{MUTED}">Private work, last active</text>'
    # Reserve room for the widest age label, so copy that fits today can't start overlapping as ages grow.
    age_left = w - 36 - text_w("active 99mo ago", 13)
    for i, r in enumerate(rows):
        y = top + i * row_h
        days, short, _ = pulse_age(r["pushed"], now)
        dot = LEAF if days <= FRESH_DAYS else CYAN if days <= 30 else MUTED
        version_x = 56 + text_w(r["title"], 14, True) + 10
        if version_x + text_w(r["version"], 12, avg=0.6) + 16 > age_left:
            raise RenderError(f"pulse row {i + 1} title and version are too long; shorten them")
        body += (
            f'<circle cx="40.5" cy="{y - 4.5}" r="4.5" fill="{dot}"/>'
            f'<text x="56" y="{y}" font-size="14" font-weight="600" fill="{TEXT}">{escape(r["title"])}</text>'
            f'<text x="{version_x:.0f}" y="{y}" class="m" font-size="12" fill="{MUTED}">{escape(r["version"])}</text>'
            f'<text x="{w - 36}" y="{y}" font-size="13" fill="{TEXT}" text-anchor="end">active {short}</text>'
        )
    if footer:
        body += f'<line x1="36" y1="{rows_bottom}" x2="{w - 36}" y2="{rows_bottom}" stroke="#fff" stroke-opacity=".1"/>'
        body += "".join(f'<text x="36" y="{rows_bottom + 22 + i * 19}" font-size="12.5" fill="{MUTED}">{escape(l)}</text>'
                        for i, l in enumerate(footer))
    return (
        svg_open(w, h, "Private work, last active", pulse_alt(rows, now, shipped_entries))
        + surface(w, h, 16, accent=(AMBER, VIOLET), edge=AMBER)
        + body
        + "</svg>"
    )


def diagram_alt(diagram):
    steps = ", then ".join(f"{s['title']} ({s['detail']})" for s in diagram["stages"])
    return f"{diagram['title']} daily flow: {steps}"


def render_diagram(diagram):
    """Stage boxes in one row joined by arrows. Text that doesn't fit fails the run, never truncates."""
    stages = diagram["stages"]
    w, h, m, gap, top, box_h = 860, 148, 36, 24, 52, 76
    n = len(stages)
    bw = (w - 2 * m - gap * (n - 1)) / n
    inner = bw - 16
    body = f'<text x="{m}" y="34" font-size="13" font-weight="600" fill="{MUTED}">How {escape(diagram["title"])} works</text>'
    for i, s in enumerate(stages):
        if text_w(s["title"], 13, True) > inner:
            raise RenderError(f"diagram stage {i + 1} title does not fit on one line")
        detail = wrap(s["detail"], svg_measure(11.5), inner, 9)
        if len(detail) > 2:
            raise RenderError(f"diagram stage {i + 1} detail does not fit on two lines")
        x = m + i * (bw + gap)
        body += (
            f'<rect x="{x:.1f}" y="{top}" width="{bw:.1f}" height="{box_h}" rx="10" fill="#fff" fill-opacity=".04" '
            f'stroke="#fff" stroke-opacity=".16"/>'
            f'<text x="{x + 8:.1f}" y="{top + 24}" font-size="13" font-weight="600" fill="{TEXT}">{escape(s["title"])}</text>'
            + "".join(f'<text x="{x + 8:.1f}" y="{top + 44 + j * 15}" font-size="11.5" fill="{MUTED}">{escape(line)}</text>'
                      for j, line in enumerate(detail))
        )
        if i < n - 1:
            ax, ay = x + bw + 4, top + box_h / 2
            body += (f'<path d="M{ax:.1f} {ay}h{gap - 8}" stroke="{BLUE}" stroke-width="2"/>'
                     f'<path d="M{ax + gap - 13:.1f} {ay - 4}l5 4l-5 4" fill="none" stroke="{BLUE}" stroke-width="2"/>')
    return (
        svg_open(w, h, f"How {diagram['title']} works", diagram_alt(diagram))
        + surface(w, h, 16, accent=(AMBER, VIOLET), edge=AMBER)
        + body
        + "</svg>"
    )


def private_projects_alt(data):
    def one(p):
        head = p["title"] + (f" ({p['version']})" if p.get("version") else "") + (f" with @{p['with']}" if p.get("with") else "")
        return f"{head}: {p['summary'].rstrip('.')}. {', '.join(p['stack'])}"
    return f"All projects: {project_counts(data)}. Private, in development: " + "; ".join(map(one, data["private_all"])) + "."


def render_private_projects(data):
    """Every private project in file order: title, version, collaborator and stack on one line,
    the summary under it. Not linked, and never a repo name. A crowded first line fails."""
    w, top, row_h = 860, 76, 46
    projects = data["private_all"]
    h = top + row_h * len(projects) + 4
    counts = project_counts(data)
    body = badge("All projects", AMBER, x=36, y=40)
    body += f'<text x="{w - 36}" y="40" font-size="12.5" fill="{TEXT}" text-anchor="end">{escape(counts)}</text>'
    if 36 + 14 + text_w("All projects", 12.5, True) + 24 > w - 36 - text_w(counts, 12.5):
        raise RenderError("the All projects header does not fit")
    for i, p in enumerate(projects):
        y = top + i * row_h
        if i:
            body += f'<line x1="36" y1="{y - 22}" x2="{w - 36}" y2="{y - 22}" stroke="#fff" stroke-opacity=".07"/>'
        x = 36 + text_w(p["title"], 14, True) + 10
        head = f'<text x="36" y="{y}" font-size="14" font-weight="600" fill="{TEXT}">{escape(p["title"])}</text>'
        if p.get("version"):
            head += f'<text x="{x:.0f}" y="{y}" class="m" font-size="12" fill="{MUTED}">{escape(p["version"])}</text>'
            x += text_w(p["version"], 12, avg=0.6) + 10
        if p.get("with"):
            who = f"w/ @{p['with']}"
            head += f'<text x="{x:.0f}" y="{y}" font-size="12.5" fill="{MUTED}">{escape(who)}</text>'
            x += text_w(who, 12.5) + 10
        stack = " · ".join(p["stack"])
        if x + 16 > w - 36 - text_w(stack, 12):
            raise RenderError(f"private project #{i + 1} row is too long; shorten its title or stack")
        head += f'<text x="{w - 36}" y="{y}" font-size="12" fill="{MUTED}" text-anchor="end">{escape(stack)}</text>'
        summary = wrap(p["summary"].rstrip(".") + ".", svg_measure(12.5), w - 72, 1, box="a private project row")
        body += head + f'<text x="36" y="{y + 18}" font-size="12.5" fill="{MUTED}">{escape(summary[0])}</text>'
    return (
        svg_open(w, h, "All projects", private_projects_alt(data))
        + surface(w, h, 16, accent=(AMBER, VIOLET), edge=AMBER)
        + body
        + "</svg>"
    )


def repo_card_title(row):
    return row["title"] if "members" in row else row["repo"]


def repo_card_alt(row):
    if "members" in row:
        names = ", ".join(m["repo"] for m in row["members"])
        return f"{row['title']} — {len(row['members'])} public repos ({names}): {row['about']}. {', '.join(row['stack'])}"
    name = row["repo"] + (f" ({row['label']})" if row.get("label") else "")
    return f"{name} — {row['about']}. {', '.join(row['stack'])}" if row["stack"] else f"{name} — {row['about']}"


def repo_card_href(row, user):
    return f"https://github.com/{user}?tab=repositories" if "members" in row else row["url"]


def render_repo_card(row):
    """One public All projects row as a small card: a repo, or a group naming its members.
    Every card has the same height, so two side by side line up."""
    w, h = 420, 190
    group = "members" in row
    title = repo_card_title(row)
    label = f"Public · {len(row['members'])} repos" if group else "Public repo"
    if text_w(title, 21, True) > w - 72:
        raise RenderError(f"public card title {title!r} is too wide; shorten it")
    body = badge(label, BLUE)
    if not group:
        corner = f"★ {row.get('stars', 0)}"
        cw = text_w(corner, 12, True) + 16
        body += (f'<rect x="{w - 36 - cw:.0f}" y="28" width="{cw:.0f}" height="22" rx="11" fill="#fff" '
                 f'fill-opacity=".08" stroke="#fff" stroke-opacity=".16"/>'
                 f'<text x="{w - 36 - cw / 2:.1f}" y="43" font-size="12" font-weight="600" fill="{TEXT}" '
                 f'text-anchor="middle">{escape(corner)}</text>')
    body += f'<text x="36" y="82" font-size="21" font-weight="800" fill="{TEXT}" letter-spacing="-.3">{escape(title)}</text>'
    if not group and row.get("label"):
        lx = 36 + text_w(title, 21, True) + 10
        if lx + text_w(row["label"], 14) > w - 36:
            raise RenderError(f"public card {title!r} and its label are too wide; shorten the label")
        body += f'<text x="{lx:.0f}" y="82" font-size="14" fill="{MUTED}">{escape(row["label"])}</text>'
    about = wrap(row["about"], svg_measure(13), w - 72, 1 if group else 2, box="a public card") if row["about"] else []
    body += "".join(f'<text x="36" y="{106 + i * 18}" font-size="13" fill="{MUTED}">{escape(l)}</text>'
                    for i, l in enumerate(about))
    if group:
        names = wrap(" · ".join(m["repo"] for m in row["members"]), svg_measure(12), w - 72, 2, box="a group card")
        body += "".join(f'<text x="36" y="{126 + i * 16}" font-size="12" fill="{MUTED}">{escape(l)}</text>'
                        for i, l in enumerate(names))
    body += pills(row["stack"], 36, 154 if group else 144, w - 36)
    return (
        svg_open(w, h, f"{title} (public)", repo_card_alt(row))
        + surface(w, h, 16, accent=(BLUE, VIOLET))
        + body
        + "</svg>"
    )


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def render_connect_button(entry):
    """Flat text button; the accent colour marks the dot and top line only, never text."""
    w, h = 180, 44
    label = entry["label"]
    # Amber marks private work only; off-palette colours break the card style.
    if entry["color"].upper() not in (BLUE, LEAF, VIOLET, CYAN):
        raise RenderError(f"connect colour for {label!r} must be Blue, Leaf, Violet or Cyan")
    if text_w(label, 14, True) > w - 56:
        raise RenderError(f"connect label {label!r} is too long")
    return (
        svg_open(w, h, label, f"{label}: {entry['url']}")
        + surface(w, h, 12, accent=(entry["color"], entry["color"]))
        + f'<circle cx="24" cy="22" r="4.5" fill="{entry["color"]}"/>'
        + f'<text x="38" y="27" font-size="14" font-weight="600" fill="{TEXT}">{escape(label)}</text>'
        + "</svg>"
    )


# ---------------------------------------------------------------- version ledger

HISTORY_HEADER = ("# Version ledger: private project versions as shown on the profile, by IST date.\n"
                  "# Generated by render_profile.py on token runs. Don't edit by hand.\n")


def load_history(path):
    """The ledger's entries ({title, version, date, baseline}), oldest first; [] if there is none."""
    if not path.is_file():
        return []
    try:
        entries = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        out = []
        for e in entries:
            out.append({"title": str(e["title"]), "version": str(e["version"]),
                        "date": datetime.strptime(str(e["date"]), "%Y-%m-%d").date(),
                        "baseline": e.get("baseline") is True})
        return out
    except (yaml.YAMLError, TypeError, KeyError, ValueError, AttributeError):
        raise RenderError("data/history.yml is not a valid version ledger") from None


def update_history(entries, projects, today):
    """Record each private project's current version. A title seen for the first time gets a
    baseline (never shown as shipped); afterwards any change, a downgrade included, adds an
    entry. Two changes for one title on one IST date keep only the later. Returns the new
    ledger and the entries added this run, baselines left out."""
    entries = [dict(e) for e in entries]
    added = []
    for p in projects:
        version = p.get("version")
        if not version:
            continue
        mine = [e for e in entries if e["title"] == p["title"]]
        if not mine:
            entries.append({"title": p["title"], "version": version, "date": today, "baseline": True})
            continue
        last = mine[-1]
        if last["version"] == version:
            continue
        if last["date"] == today:  # same day: keep only the later version
            last["version"] = version
            if not last["baseline"] and len(mine) > 1 and mine[-2]["version"] == version:
                entries.remove(last)  # bumped and reverted on one day: nothing happened
                added = [a for a in added if a is not last]
            elif not last["baseline"] and last not in added:
                added.append(last)
            continue
        entry = {"title": p["title"], "version": version, "date": today, "baseline": False}
        entries.append(entry)
        added.append(entry)
    return entries, added


def dump_history(entries):
    def line(e):
        base = ", baseline: true" if e["baseline"] else ""
        return (f"- {{title: {json.dumps(e['title'], ensure_ascii=False)}, version: {json.dumps(e['version'])}, "
                f'date: "{e["date"].isoformat()}"{base}}}')
    return HISTORY_HEADER + "".join(line(e) + "\n" for e in entries)


def shipped(entries, titles, today):
    """Non-baseline entries for current titles from the last SHIPPED_DAYS IST days, newest first."""
    recent = [e for e in entries if not e["baseline"] and e["title"] in titles
              and 0 <= (today - e["date"]).days <= SHIPPED_DAYS]
    return list(reversed(recent))[:SHIPPED_MAX]


def releases(entries, title):
    """A project's non-baseline entries, newest first, at most RELEASES_MAX."""
    return list(reversed([e for e in entries if e["title"] == title and not e["baseline"]]))[:RELEASES_MAX]


def short_date(d):
    return f"{d.day} {MONTHS[d.month - 1]}"


def shipped_text(entries):
    return "Recently shipped: " + ", ".join(f"{e['title']} {e['version']} · {short_date(e['date'])}" for e in entries)


# ---------------------------------------------------------------- commit summary

def regions_of(text):
    return {name: (m.group(0) if (m := re.search(rf"<!-- {name}:start.*?<!-- {name}:end -->", text, re.S)) else "")
            for name in REGIONS}


def commit_summary(old_readme, new_readme, added, private_repos):
    """Commit message naming the README regions that changed and the versions recorded this run,
    e.g. "Refresh profile: pulse, Expense Tracker v1.26"; "…" past 72 characters, with the full
    list in the body. Leak-checked like the README."""
    before, after = regions_of(old_readme), regions_of(new_readme)
    items = [n for n in REGIONS if before[n] != after[n]] + [f"{e['title']} {e['version']}" for e in added]
    if not items:
        return "Refresh profile assets\n"
    subject = "Refresh profile: " + ", ".join(items)
    body = ""
    if len(subject) > 72:
        cut = "Refresh profile: " + items[0]
        for item in items[1:]:
            if len(f"{cut}, {item}…") > 72:
                break
            cut += f", {item}"
        subject = cut + "…"
        body = "\nChanged: " + ", ".join(items) + "\n"
    message = subject + "\n" + body
    check_no_private_names(message, private_repos, "the commit message")
    return message


# ---------------------------------------------------------------- README blocks

def attr(s):
    """Escape for HTML text and double-quoted attributes, in the README and the site."""
    return escape(str(s), {'"': "&quot;"})


PROJECTS_ID = "all-projects"  # anchor of the All projects section, README and site


def repo_card_name(i):
    return f"repo-{i}.svg"


def card_name(i, private):
    return f"card-{'private' if private else 'public'}-{i}.svg"


def featured_cards(data):
    """Featured sections as (heading, private, [(entry, default href, card file name)]), shared by
    the README and the site. Private cards never link to their repo, only to All projects."""
    return [
        ("Shipped in public", False,
         [(e, e["url"], card_name(i, False)) for i, e in enumerate(data["public"], 1)]),
        ("Building in private", True,
         [(e, f"#{PROJECTS_ID}", card_name(i, True)) for i, e in enumerate(data["private"], 1)]),
    ]


def chart_alt(data):
    peak = weekly_peak(weekly(data["days"]))
    return (f"Chart: {fmt(data['stats']['contributions'])} contributions in the past year, "
            f"peaking at {peak} in one week.")


def stack_alt(cfg):
    def label(k):
        # "DATA & ML" -> "Data and ML": keep 2-letter acronyms, sentence-case the rest.
        words = k.replace("&", "and").split()
        return " ".join(w if len(w) <= 2 or w == "and" else w.capitalize() for w in words)

    return "Tech stack. " + " ".join(f"{label(k)}: {', '.join(v)}." for k, v in cfg["stack"].items())


def asset_alts(cfg, data, now):
    """Alt text for every asset this run renders, keyed by file name, for the README's <img> tags.
    A pulse.svg left untouched (no token) has no entry: its README region is not rewritten."""
    alts = {
        "hero.svg": (f"{cfg['name']}. {cfg['intro']} "
                     + "".join(f"{label}: {text.rstrip('.')}. " for label, text in hero_rows(cfg, data))
                     + chart_alt(data)),
        "projects-private.svg": private_projects_alt(data),
        "stack.svg": stack_alt(cfg),
        "stats.svg": stats_alt(data["stats"]),
        "langs.svg": langs_alt(data["langs"], cfg["languages"].get("top", 6)),
    }
    for private in (False, True):
        for i, e in enumerate(data["private" if private else "public"], 1):
            alts[card_name(i, private)] = f"{e['title']} — {e['summary']}"
    for e in cfg["connect"]:
        alts[f"connect-{slug(e['label'])}.svg"] = e["label"]
    if data["pulse"]:
        alts["pulse.svg"] = pulse_alt(data["pulse"], now, data.get("shipped") or ())
    if data["diagram"]:
        alts["pipeline.svg"] = diagram_alt(data["diagram"])
    for i, r in enumerate(data["rows"], 1):
        alts[repo_card_name(i)] = repo_card_alt(r)
    return alts


def project_counts(data):
    # Public count is per repository, so a group adds one per member.
    return f"{len(data['private_all'])} private · {data['stats']['repos']} public"


# Inline markup for the All projects entries: one row model, written as Markdown for the
# README and as HTML for the site, so the two can't drift apart.
MARKDOWN = {
    "text": lambda s: s,
    "bold": lambda s: f"**{s}**",
    "em": lambda s: f"*{s}*",
    "link": lambda text, href: f"[{text}]({href})",
}
HTML = {
    "text": attr,
    "bold": lambda s: f"<strong>{attr(s)}</strong>",
    "em": lambda s: f'<em class="muted">{attr(s)}</em>',
    "link": lambda text, href: f'<a href="{attr(href)}">{attr(text)}</a>',
}


def private_entry(p, m):
    head = m["bold"](p["title"])
    if p.get("version"):
        head += f" ({m['text'](p['version'])})"
    if p.get("with"):
        head += f" (w/ {m['link']('@' + p['with'], 'https://github.com/' + p['with'])})"
    return f"{head}: {m['text'](p['summary'].rstrip('.'))}. {m['em'](' · '.join(p['stack']))}"


def public_cells(r, m):
    """(project, stack, about) cells of one public row: a repo, or a group of repos."""
    if "members" in r:
        name = m["bold"](r["title"]) + "<br>" + " · ".join(m["link"](x["repo"], x["url"]) for x in r["members"])
    else:
        name = m["link"](r["repo"], r["url"]) + (f" ({m['text'](r['label'])})" if r.get("label") else "")
    return name, m["text"](" · ".join(r["stack"])), m["text"](r["about"])


def featured_block(data, alts):
    def cell(href, name):
        return f'<a href="{attr(href)}"><img src="assets/{name}" width="49%" alt="{attr(alts[name])}"></a>'

    # The cards' own badges say public or private; the README adds no heading.
    return "\n\n".join(
        '<p align="center">\n' + "\n".join(cell(href, name) for _, href, name in cards) + "\n</p>"
        for _, _, cards in featured_cards(data)
    )


def hero_block(cfg, alts):
    return (
        '<p align="center">\n'
        f'  <a href="https://github.com/{cfg["user"]}"><img src="assets/hero.svg" width="100%" '
        f'alt="{attr(alts["hero.svg"])}"></a>\n'
        "</p>"
    )


def stack_block(alts):
    return (
        '<p align="center">\n'
        f'  <img src="assets/stack.svg" width="100%" alt="{attr(alts["stack.svg"])}">\n'
        "</p>"
    )


def projects_block(cfg, data, alts):
    """All projects as cards: the private list (not linked), then one linked card per public row,
    two per line. A group card opens the owner's repositories tab, where every member is listed."""
    cells = [f'<a href="{attr(repo_card_href(r, cfg["user"]))}"><img src="assets/{repo_card_name(i)}" width="49%" '
             f'alt="{attr(alts[repo_card_name(i)])}"></a>' for i, r in enumerate(data["rows"], 1)]
    return (
        f'<a name="{PROJECTS_ID}"></a>\n'
        '<p align="center">\n'
        f'  <img src="assets/projects-private.svg" width="100%" alt="{attr(alts["projects-private.svg"])}">\n'
        "</p>\n"
        '<p align="center">\n' + "\n".join(cells) + "\n</p>"
    )


def activity_block(alts):
    return (
        '<p align="center">\n'
        f'  <img src="assets/stats.svg" width="49%" alt="{attr(alts["stats.svg"])}">\n'
        f'  <img src="assets/langs.svg" width="49%" alt="{attr(alts["langs.svg"])}">\n'
        "</p>"
    )


def pulse_block(data, alts):
    if not data["pulse"]:
        return ""
    # "Recently shipped" is drawn inside pulse.svg, never as README text.
    return f'<p align="center">\n  <img src="assets/pulse.svg" width="100%" alt="{attr(alts["pulse.svg"])}">\n</p>'


def diagram_block(data, alts):
    d = data["diagram"]
    if not d:
        return ""
    # Always shown: the card draws its own "How <title> works" title.
    return f'<p align="center">\n  <img src="assets/pipeline.svg" width="100%" alt="{attr(alts["pipeline.svg"])}">\n</p>'


def connect_block(cfg, alts):
    links = []
    for e in cfg["connect"]:
        name = f"connect-{slug(e['label'])}.svg"
        links.append(f'  <a href="{attr(e["url"])}"><img src="assets/{name}" height="44" alt="{attr(alts[name])}"></a>')
    return '<p align="center">\n' + "\n".join(links) + "\n</p>"


def replace_region(text, name, block):
    pattern = re.compile(rf"<!-- {name}:start.*?<!-- {name}:end -->", re.S)
    if not pattern.search(text):
        raise RenderError(f"README is missing the {name}:start/{name}:end markers")
    if block is None:  # keep the region as it is; the markers are still required
        return text
    marked = (f"<!-- {name}:start (generated by scripts/render_profile.py; edit data/profile.yml) -->\n"
              f"{block}\n<!-- {name}:end -->")
    return pattern.sub(lambda _: marked, text)


def check_no_private_names(text, private_repos, target="README.md"):
    # Match "owner/name" anywhere, and a bare name of 5+ chars as a whole word, so short
    # common words in project copy don't trip it. Never print the value.
    low = text.lower()
    for repo in private_repos:
        name = repo.split("/")[-1].lower()
        if repo.lower() in low or (len(name) >= 5 and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", low)):
            raise RenderError(f"a private repo name would be written to {target}")


def render_readme(text, cfg, data, alts):
    pulse = None if data["pulse"] is None else pulse_block(data, alts)
    for name, block in (("hero", hero_block(cfg, alts)), ("featured", featured_block(data, alts)), ("pulse", pulse),
                        ("diagram", diagram_block(data, alts)),
                        ("projects", projects_block(cfg, data, alts)), ("stack", stack_block(alts)),
                        ("activity", activity_block(alts)), ("connect", connect_block(cfg, alts))):
        text = replace_region(text, name, block)
    check_no_private_names(text, data["private_repos"])
    return text


# ---------------------------------------------------------------- landing site (--site)

def site_url(cfg):
    url = (cfg.get("site") or {}).get("url")
    if not (isinstance(url, str) and url.startswith("https://") and url.endswith("/") and " " not in url):
        raise RenderError("site.url in data/profile.yml must be an https:// URL ending in /")
    return url


def load_pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise RenderError(f"--site needs Pillow: pip install {PILLOW_PIN}") from None
    return Image, ImageDraw, ImageFont


# Regular + bold pairs, first match wins: Ubuntu runner, Windows, macOS.
OG_FONTS = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
]


def og_fonts():
    """(regular, bold) font paths for the preview images."""
    pair = next((p for p in OG_FONTS if all(Path(f).exists() for f in p)), None)
    if not pair:
        raise RenderError("no font found for og.png (on Ubuntu: apt-get install fonts-dejavu-core)")
    return pair


def og_renderer():
    """A function drawing one 1200x630 preview PNG (flat dark card: title, wrapped body, footer).
    Pillow and the fonts load once per run, however many pages there are."""
    Image, ImageDraw, ImageFont = load_pillow()
    regular, bold = og_fonts()
    f_title, f_body, f_foot = (ImageFont.truetype(bold, 76), ImageFont.truetype(regular, 36),
                               ImageFont.truetype(regular, 28))
    w, h, x, max_w = 1200, 630, 80, 1040

    def draw(title, body, footer, private_repos, where):
        if f_title.getlength(title) > max_w:
            raise RenderError(f"the title line of {where} is too wide; shorten it in data/profile.yml")
        if f_foot.getlength(footer) > max_w:
            raise RenderError(f"the footer line of {where} is too wide")
        lines = wrap(body, f_body.getlength, max_w, 4, box=f"the body of {where}")
        for t in [title, footer, *lines]:
            check_no_private_names(t, private_repos, where)
        img = Image.new("RGB", (w, h), SURFACE)
        d = ImageDraw.Draw(img)
        # Top accent line, blue to leaf, as on the hero card.
        c1, c2 = _rgb(BLUE), _rgb(LEAF)
        for i in range(w):
            t = i / (w - 1)
            d.line([(i, 0), (i, 5)], fill=tuple(round(a + (b - a) * t) for a, b in zip(c1, c2)))
        d.rectangle([0, 0, w - 1, h - 1], outline=(40, 46, 62))
        d.text((x, 150), title, font=f_title, fill=TEXT)
        for i, line in enumerate(lines):
            d.text((x, 270 + i * 52), line, font=f_body, fill=MUTED)
        d.text((x, h - 80), footer, font=f_foot, fill=BLUE)
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        return buf.getvalue()

    return draw


def css_vars(theme):
    return ";".join(f"--{k}:{v}" for k, v in PAGE[theme].items())


# .print-only shows only on paper; .screen-only (hidden in print) marks everything left off the CV.
SITE_CSS = (
    f":root{{color-scheme:light dark;{css_vars('light')}}}\n"
    f"@media (prefers-color-scheme:dark){{:root{{{css_vars('dark')}}}}}\n"
    f"body{{margin:0;background:var(--bg);color:var(--text);font:16px/1.55 {SANS}}}\n"
    f".mono{{font-family:{MONO}}}\n"
) + """
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
main{max-width:920px;margin:0 auto;padding:32px 16px 56px}
a{color:var(--link)}
h1{font-size:2.4rem;line-height:1.1;letter-spacing:-.02em;margin:0 0 12px}
h2{font-size:1.2rem;margin:48px 0 14px}
h3{font-size:1.05rem;margin:0}
p{margin:0 0 12px}
ul,ol{margin:0;padding:0}
.muted{color:var(--muted)}
.lead{font-size:1.15rem;color:var(--muted)}
.print-only{display:none}
.hero{display:grid;grid-template-columns:1fr 1fr;gap:28px;align-items:center}
.chart{margin:0}
.chart svg{display:block;width:100%;height:auto}
.chart figcaption{font-size:.9rem;color:var(--muted);margin-top:6px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.card{display:block;position:relative;padding:18px 18px 16px;color:var(--text);text-decoration:none;
  border-top:3px solid var(--accent);min-width:0}
.card.private{border-top-color:var(--amber)}
a.card:hover h3,a.card:focus-visible h3{text-decoration:underline}
.card p{color:var(--muted);margin:6px 0 10px;display:-webkit-box;-webkit-box-orient:vertical;
  -webkit-line-clamp:2;line-clamp:2;overflow:hidden}
a.case{font-size:.85rem;white-space:nowrap}
.meta{display:flex;justify-content:space-between;gap:8px;font-size:.8rem;font-weight:600;margin-bottom:8px}
.badge{color:var(--accent)}
.private .badge{color:var(--amber)}
.tags{display:flex;flex-wrap:wrap;gap:6px;list-style:none}
.tags li{font-size:.8rem;padding:2px 9px;border:1px solid var(--line);border-radius:999px;color:var(--text)}
.now ul{list-style:none}
.now li{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline;padding:10px 0;border-bottom:1px solid var(--line)}
.now .age{margin-left:auto;font-size:.9rem;color:var(--muted)}
.now .age.fresh{color:var(--leaf)}
.now .shipped{margin-top:12px}
.releases li{display:flex;gap:10px;padding:4px 0}
.stack .row{display:grid;grid-template-columns:130px 1fr;gap:10px;padding:12px 16px;border-bottom:1px solid var(--line)}
.stack .row:last-child{border-bottom:0}
.stack .label{font-weight:700;font-size:.85rem;color:var(--accent)}
.stats{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;list-style:none;margin-bottom:18px}
.stats li{padding:14px}
.stats strong{display:block;font-size:1.5rem}
.stats span{font-size:.85rem;color:var(--muted)}
.langbar{display:flex;height:10px;border-radius:5px;overflow:hidden;margin-bottom:10px}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;list-style:none;font-size:.9rem}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}
ul.private{list-style:disc;padding-left:20px}
ul.private li{margin:6px 0}
h3.sub{margin:24px 0 8px}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
table{border-collapse:collapse;width:100%;min-width:560px;font-size:.95rem}
th,td{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid var(--line)}
th{font-weight:600}
.connect{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;margin-top:48px}
.connect a{padding:9px 18px;border:1px solid var(--line);border-radius:999px;background:var(--panel);
  color:var(--text);text-decoration:none;font-weight:600}
.connect a:hover,.connect a:focus-visible{border-color:var(--accent)}
footer{margin-top:40px;font-size:.85rem;text-align:center;color:var(--muted)}
.back{display:inline-block;margin-bottom:28px}
.steps{padding-left:22px}
.steps li{margin:8px 0}
@media (max-width:760px){.hero,.grid{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,1fr)}
  .stack .row{grid-template-columns:1fr;gap:6px}h1{font-size:2rem}}
@media print{
  :root{--bg:#fff;--panel:#fff;--text:#000;--muted:#333;--link:#000;--accent:#000;--leaf:#000;--amber:#000;--line:#bbb}
  @page{margin:12mm}
  body{font-size:9.5pt;line-height:1.35}
  main{max-width:none;padding:0}
  a{text-decoration:none;color:inherit}
  h1{font-size:20pt;margin-bottom:4px}
  h2{font-size:11.5pt;margin:12px 0 5px;break-after:avoid}
  .lead{font-size:10pt;margin-bottom:4px}
  .screen-only{display:none!important}
  .print-only{display:block}
  .hero{display:block}
  .grid{grid-template-columns:1fr 1fr;gap:6px}
  .card{padding:6px 8px;border-top-width:1px;break-inside:avoid}
  .card p{margin:2px 0 4px}
  .meta{margin-bottom:2px}
  .tags li{padding:0 6px;font-size:8pt}
  .stack .row{grid-template-columns:110px 1fr;padding:3px 0;gap:6px}
  .panel{border:0;border-radius:0}
  ul.private li{margin:1px 0}
  h3.sub{margin:8px 0 3px;font-size:10pt}
  .scroll{overflow:visible}
  table{min-width:0;font-size:8.5pt}
  th,td{padding:2px 6px}
}
"""

# Meta tags with fixed values, which carry no profile content and so skip the private-name check.
FIXED_META = [("name", "viewport", "width=device-width,initial-scale=1"), ("name", "color-scheme", "light dark"),
              ("property", "og:type", "website"), ("property", "og:image:width", "1200"),
              ("property", "og:image:height", "630"), ("name", "twitter:card", "summary_large_image")]


class _PageContent(HTMLParser):
    """Collects what a page says, not how it is built: text outside <style> and the href, src,
    alt, aria-label and content values, minus FIXED_META. Tag names, classes and CSS are
    skipped, so a private repo with a generic name (connect, scroll) only matches real content."""

    FIXED = {n for _, n, _ in FIXED_META}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.in_style = [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.in_style = tag == "style"
        if tag == "meta" and (a.get("name") or a.get("property")) in self.FIXED:
            return
        self.parts += [a[k] for k in ("href", "src", "alt", "aria-label", "content") if a.get(k)]

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False

    def handle_data(self, data):
        if not self.in_style:
            self.parts.append(data)


def page_content(page):
    p = _PageContent()
    p.feed(page)
    p.close()
    return "\n".join(p.parts)


PERSON = ' itemscope itemtype="https://schema.org/Person"'  # home page microdata; no script


def site_page(url, path, title, desc, body, tab_title=None, main_attrs=""):
    """One complete page. `path` is its address under site.url ("" for home, "projects/x/"):
    absolute URLs for the preview tags, relative links for everything else."""
    page_url, image, og_alt = url + path, url + path + "og.png", f"{title}. {desc}"
    meta = FIXED_META + [
        ("name", "description", desc), ("property", "og:title", title), ("property", "og:description", desc),
        ("property", "og:url", page_url), ("property", "og:image", image), ("property", "og:image:alt", og_alt),
        ("name", "twitter:title", title), ("name", "twitter:description", desc), ("name", "twitter:image", image)]
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{attr(tab_title or title)}</title>\n"
        f'<link rel="canonical" href="{attr(page_url)}">\n'
        + "".join(f'<meta {k}="{n}" content="{attr(v)}">\n' for k, n, v in meta)
        + f"<style>{SITE_CSS}</style>\n</head>\n<body>\n<main{main_attrs}>\n"
        + body
        + "\n</main>\n</body>\n</html>\n"
    )


def ist_date(now):
    return f"{now.day} {MONTHS[now.month - 1]} {now.year}"


def chart_svg(data):
    """The contribution chart as inline SVG, coloured by the page theme through CSS variables."""
    w, h, pad = 600, 170, 8
    pts = chart_points(weekly(data["days"]), pad, w - pad, pad, h - pad)
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    lx, ly = pts[-1]
    return (
        f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{attr(chart_alt(data))}">'
        f'<polygon points="{pad},{h - pad} {line} {lx:.1f},{h - pad}" style="fill:var(--accent);fill-opacity:.12"/>'
        f'<polyline points="{line}" style="fill:none;stroke:var(--accent);stroke-width:2.5;'
        'stroke-linejoin:round;stroke-linecap:round"/>'
        f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4.5" style="fill:var(--accent)"/>'
        f'<line x1="{pad}" y1="{h - pad}" x2="{w - pad}" y2="{h - pad}" style="stroke:var(--line)"/>'
        "</svg>"
    )


def tag_list(tags):
    return '<ul class="tags">' + "".join(f"<li>{attr(t)}</li>" for t in tags) + "</ul>"


def address(link):
    """A link written out for paper: no scheme, no trailing slash."""
    return link.split("://", 1)[-1].rstrip("/")


def home_body(cfg, data, cases, now):
    # Projects are keyed by (private, title) everywhere: case_studies() rejects duplicate titles.
    # Public table rows are keyed by repo, since a row's label need not match the card title.
    case_href = {(c["private"], c["title"]): f"projects/{c['slug']}/" for c in cases}
    repo_href = {c["repo"]: f"projects/{c['slug']}/" for c in cases if not c["private"]}

    def case_link(href):
        """Every case page is reachable from All projects, even when its card isn't featured."""
        return f' <a class="case screen-only" href="{href}">Case study →</a>' if href else ""

    def public_row(r):
        name, stack, about = public_cells(r, HTML)
        name += case_link(repo_href.get(r.get("repo")))
        return f"<tr><td>{name}</td><td>{stack}</td><td>{about}</td></tr>"
    user = attr(cfg["user"])
    contacts = " · ".join(f"{attr(e['label'])}: {attr(address(e['url']))}" for e in cfg["connect"])
    parts = [
        '<header class="hero"><div>'
        f'<h1 itemprop="name">{attr(cfg["name"])}</h1><p class="lead" itemprop="description">{attr(cfg["intro"])}</p>'
        f'<link itemprop="url" href="{attr(site_url(cfg))}"><link itemprop="sameAs" href="https://github.com/{user}">'
        f'<p class="print-only">{contacts} · GitHub: github.com/{user}</p></div>'
        f'<figure class="chart screen-only">{chart_svg(data)}<figcaption>{fmt(data["stats"]["contributions"])} contributions '
        "in the past year</figcaption></figure></header>"
    ]

    if data["pulse"]:
        def now_row(r):
            days, _, words = pulse_age(r["pushed"], now)
            href = case_href.get((True, r["title"]))
            title = HTML["link"](r["title"], href) if href else attr(r["title"])
            return (f'<li><strong>{title}</strong><span class="mono muted">{attr(r["version"])}</span>'
                    f'<span class="age{" fresh" if days <= FRESH_DAYS else ""}">active {words}</span></li>')

        recent = f'<p class="shipped muted">{attr(shipped_text(data["shipped"]))}</p>' if data.get("shipped") else ""
        parts.append(f'<section class="now screen-only"><h2>Now</h2><p class="muted">What I worked on most recently, '
                     f"as of {ist_date(now)}.</p><ul>{''.join(now_row(r) for r in data['pulse'])}</ul>"
                     f"{recent}</section>")

    def card(e, href, private):
        href = case_href.get((private, e["title"]), href)
        return (f'<a class="card panel{" private" if private else ""}" href="{attr(href)}">'
                f'<span class="meta"><span class="badge">{CARD_LABELS[private]}</span>'
                f'<span>{attr(card_corner(e, private))}</span></span>'
                f'<h3>{attr(e["title"])}</h3><p>{attr(e["summary"])}</p>{tag_list(e["tags"])}</a>')

    parts.append("<section><h2>Featured work</h2>"
                 + "".join(f'<h3 class="sub">{attr(heading)}</h3><div class="grid">'
                           + "".join(card(e, href, private) for e, href, _ in cards) + "</div>"
                           for heading, private, cards in featured_cards(data))
                 + "</section>")

    parts.append('<section class="stack"><h2>Stack</h2><div class="panel">'
                 + "".join(f'<div class="row"><span class="label">{attr(k)}</span>{tag_list(v)}</div>'
                           for k, v in cfg["stack"].items())
                 + "</div></section>")

    parts.append(
        f'<section><h2 id="{PROJECTS_ID}">All projects <span class="muted">({project_counts(data)})</span></h2>'
        '<h3 class="sub">Private, in development</h3>'
        '<ul class="private">'
        + "".join(f"<li>{private_entry(p, HTML)}{case_link(case_href.get((True, p['title'])))}</li>"
                  for p in data["private_all"]) + "</ul>"
        # The public table is left off the printed CV (one page); the heading keeps its count.
        '<div class="screen-only"><h3 class="sub">Public repos</h3>'
        '<div class="scroll"><table><thead><tr><th>Project</th><th>Stack</th><th>What it is</th></tr></thead><tbody>'
        + "".join(public_row(r) for r in data["rows"])
        + "</tbody></table></div></div></section>"
    )

    st = data["stats"]
    stats = [(st["contributions"], "contributions, past year")] + [(st[k], label) for k, label in STAT_TILES]
    shares = lang_shares(data["langs"], cfg["languages"].get("top", 6))
    parts.append(
        '<section class="activity screen-only"><h2>Activity</h2><ul class="stats">'
        + "".join(f'<li class="panel"><strong>{fmt(n)}</strong><span>{label}</span></li>' for n, label in stats)
        + '</ul><div class="langbar" aria-hidden="true">'
        + "".join(f'<span style="width:{f * 100:.2f}%;background:{c}"></span>' for _, f, c in shares)
        + '</div><ul class="legend" aria-label="Top languages by code size">'
        + "".join(f'<li><span class="dot" style="background:{c}"></span>{attr(n)} {f * 100:.1f}%</li>'
                  for n, f, c in shares)
        + "</ul></section>"
    )
    parts.append('<nav class="connect screen-only" aria-label="Connect">'
                 + "".join(f'<a itemprop="sameAs" href="{attr(e["url"])}">{attr(e["label"])}</a>'
                           for e in cfg["connect"])
                 + "</nav>")
    parts.append(f'<footer class="screen-only">Updated {ist_date(now)} · Generated from '
                 f'<a href="https://github.com/{user}/{user}">{user}/{user}</a></footer>')
    return "\n".join(parts)


def releases_section(c):
    """Releases list on a private case page: left off the printout, and out without entries."""
    entries = c.get("releases") or []
    if not entries:
        return ""
    rows = "".join(f'<li><span class="mono">{attr(e["version"])}</span><span class="muted">'
                   f'{short_date(e["date"])} {e["date"].year}</span></li>' for e in entries)
    return f'<section class="releases screen-only"><h2>Releases</h2><ul>{rows}</ul></section>'


def case_body(cfg, c, now):
    status = CARD_LABELS[c["private"]]
    private_class = ' class="private"' if c["private"] else ""
    if c["private"]:
        status += f" · {attr(c['version'])}" if c.get("version") else ""
        w = c.get("with")
        links = f"<p>Built with {HTML['link']('@' + w, 'https://github.com/' + w)}</p>" if w else ""
    else:
        links = f"<p>{HTML['link']('View the code on GitHub', c['url'])}</p>"
    steps = "".join(f"<li><strong>{attr(t)}</strong>: {attr(d)}</li>" if d else f"<li>{attr(t)}</li>"
                    for t, d in c["approach"])
    return (
        f'<a class="back screen-only" href="../../">← {attr(cfg["name"])}</a>'
        f'<header{private_class}><p class="meta"><span class="badge">{status}</span></p>'
        f'<h1>{attr(c["title"])}</h1><p class="lead">{attr(c["summary"])}</p>{tag_list(c["tags"])}</header>'
        f"{links}"
        f"<section><h2>Problem</h2><p>{attr(c['problem'])}</p></section>"
        f'<section><h2>Approach</h2><ol class="steps">{steps}</ol></section>'
        f"<section><h2>Outcome</h2><p>{attr(c['outcome'])}</p></section>"
        f"{releases_section(c)}"
        f'<footer class="screen-only">Updated {ist_date(now)} · '
        f'<a href="../../">More projects by {attr(cfg["name"])}</a></footer>'
    )


def render_site(cfg, data, cases, now):
    """Home page, case-study pages and their preview images, as {path: content}. Writes nothing."""
    url = site_url(cfg)
    host = address(url)
    og = og_renderer()
    private_repos = data["private_repos"]
    files = {}

    def add(path, where, title, desc, body, og_footer, tab_title=None, main_attrs=""):
        """A page and its preview image; the image body is the page description."""
        page = site_page(url, path, title, desc, body, tab_title, main_attrs)
        urls.append(url + path)
        check_no_private_names(page_content(page), private_repos, where)
        files[SITE / path / "index.html"] = page
        files[SITE / path / "og.png"] = og(title, desc, og_footer, private_repos, f"the preview image of {where}")

    urls = []
    add("", "site/index.html", cfg["name"], cfg["intro"], home_body(cfg, data, cases, now), host, main_attrs=PERSON)
    for i, c in enumerate(cases, 1):
        # Named by number in errors: the slug in the path may equal a private repo name.
        add(f"projects/{c['slug']}/", f"case-study page #{i}", c["title"], c["summary"], case_body(cfg, c, now),
            f"{cfg['name']} · {host}", tab_title=f"{c['title']} — {cfg['name']}")
    # Absolute URLs for search engines; case slugs may equal a private repo name, so it is checked.
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               + "".join(f"  <url><loc>{escape(u)}</loc></url>\n" for u in urls) + "</urlset>\n")
    check_no_private_names(sitemap, private_repos, "site/sitemap.xml")
    files[SITE / "sitemap.xml"] = sitemap
    return files


# ---------------------------------------------------------------- push fingerprint

def fingerprint(path, token):
    """Write a digest of push times for watched repos, plus today's IST date, to `path`.

    The date makes the first poll of each day re-render, so pulse ages move on daily
    even when GitHub delays the daily cron. CI logs are public, so this prints
    nothing: no names, times or digest. Any failure writes "error", which never
    matches a saved digest, so the render runs and reports the problem itself.
    """
    try:
        cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
        check_card_repo_ids(cfg)
        gh = GitHub(token)
        repos = public_repos(gh, cfg["user"])
        items = sorted(f"{r['name']}\t{r['pushed_at']}" for r in watched_public(cfg, repos))
        items.append(datetime.now(IST).date().isoformat())
        if token:
            # Private card repos in file order, by push time only, when every card has an ID
            # (rotation needs them all, as in card_repos()).
            cards = [p["card"] or {} for p in cfg["projects"]["private"] if "card" in p]
            if cards and all("repo_id" in c for c in cards):
                for c in cards:
                    items.append(gh.get(f"/repositories/{c['repo_id']}")["pushed_at"])
        digest = hashlib.sha256("\n".join(items).encode()).hexdigest()
    except Exception:
        digest = "error"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(digest + "\n", encoding="utf-8")
    return 0


# ---------------------------------------------------------------- main

def render_all(cfg, gh, now, site, history=HISTORY):
    """Every output of one run as {absolute repo path: content}, content None meaning delete,
    plus the gathered data (with the commit summary in data["summary"]). Writes nothing;
    raises RenderError on any problem. `history` is the ledger to read: token runs update it
    and write it back as HISTORY in `out`; tokenless runs neither read nor write it."""
    check_contrast()
    check_card_repo_ids(cfg)  # before any API call
    check_about(cfg)
    if site:  # fail fast, before any API call
        site_url(cfg)
        load_pillow()
        og_fonts()
    resolve_card_repos(cfg, gh)
    data = gather(cfg, gh)
    cases = case_studies(cfg, data)  # validated on every run; only the site uses them

    data["shipped"], added, ledger_out = [], [], None
    if gh.token:
        ledger, added = update_history(load_history(history), data["private_all"], now.date())
        ledger_out = dump_history(ledger)
        check_no_private_names(ledger_out, data["private_repos"], "data/history.yml")
        data["shipped"] = shipped(ledger, {p["title"] for p in data["private_all"]}, now.date())
        for c in cases:
            if c["private"]:
                c["releases"] = releases(ledger, c["title"])

    out = {
        ASSETS / "hero.svg": render_hero(cfg, data),
        ASSETS / "projects-private.svg": render_private_projects(data),
        ASSETS / "stack.svg": render_stack(cfg),
        ASSETS / "stats.svg": render_stats(data["stats"]),
        ASSETS / "langs.svg": render_langs(data["langs"], cfg["languages"].get("top", 6)),
    }
    for i, e in enumerate(data["public"], 1):
        out[ASSETS / f"card-public-{i}.svg"] = render_card(e, private=False)
    for i, e in enumerate(data["private"], 1):
        out[ASSETS / f"card-private-{i}.svg"] = render_card(e, private=True)
    for i, r in enumerate(data["rows"], 1):
        out[ASSETS / repo_card_name(i)] = render_repo_card(r)
    # A repo card past this run's row count is left from an earlier run: delete it.
    for path in ASSETS.glob("repo-*.svg"):
        out.setdefault(path, None)
    for e in cfg["connect"]:
        out[ASSETS / f"connect-{slug(e['label'])}.svg"] = render_connect_button(e)
    if data["pulse"]:
        out[ASSETS / "pulse.svg"] = render_pulse(data["pulse"], now, data["shipped"])
    elif data["pulse"] is not None:
        out[ASSETS / "pulse.svg"] = None  # None means delete: its README region is now empty
    elif (ASSETS / "pulse.svg").exists():
        # No token: pulse.svg and its README region stay as they are, but are still checked.
        check_no_private_names((ASSETS / "pulse.svg").read_text(encoding="utf-8"), data["private_repos"],
                               "assets/pulse.svg")
    if data["diagram"]:
        out[ASSETS / "pipeline.svg"] = render_diagram(data["diagram"])
    else:
        out[ASSETS / "pipeline.svg"] = None
    # Every SVG this run writes is leak-checked: the hero and the projects card carry private copy too.
    for path, content in out.items():
        if isinstance(content, str):
            check_no_private_names(content, data["private_repos"], f"assets/{path.name}")
    alts = asset_alts(cfg, data, now)
    old_readme = README.read_text(encoding="utf-8")
    out[README] = render_readme(old_readme, cfg, data, alts)
    if ledger_out is not None:
        out[HISTORY] = ledger_out
    if site:
        out.update(render_site(cfg, data, cases, now))
    data["summary"] = commit_summary(old_readme, out[README], added, data["private_repos"])
    return out, data


def write_out(out, root, site):
    """Write render_all()'s output under `root` (the repo, or a replay's --out folder) and
    return how many files changed. With `site`, root/site holds exactly this run's files."""
    files = {root / path.relative_to(ROOT): content for path, content in out.items()}
    site_dir = root / "site"
    if site:
        # Anything else in site/ is deleted like a removed asset.
        for path in site_dir.rglob("*"):
            if path.is_file():
                files.setdefault(path, None)
    (root / "assets").mkdir(parents=True, exist_ok=True)
    changed = 0
    for path, content in files.items():
        if content is None:
            if path.exists():
                path.unlink()
                changed += 1
                print(f"removed {path.relative_to(root)}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            if not path.exists() or path.read_bytes() != content:
                path.write_bytes(content)
                changed += 1
                print(f"wrote {path.relative_to(root)}")
            continue
        content = content if content.endswith("\n") else content + "\n"
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8", newline="\n")
            changed += 1
            print(f"wrote {path.relative_to(root)}")
    if site and site_dir.exists():
        for path in sorted(site_dir.rglob("*"), reverse=True):
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()
    return changed


def parse_now(value):
    """--now as an IST datetime; a value without a zone is read as IST."""
    try:
        t = datetime.fromisoformat(value)
    except ValueError:
        raise SystemExit("--now must be an ISO date or time, e.g. 2026-12-09T10:00") from None
    return t.replace(tzinfo=IST) if t.tzinfo is None else t.astimezone(IST)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--require-token", action="store_true",
                    help="fail unless PROFILE_TOKEN is set and valid (used in CI)")
    ap.add_argument("--site", action="store_true",
                    help="also build the GitHub Pages landing site in site/ (needs Pillow)")
    ap.add_argument("--fingerprint", type=Path, metavar="PATH",
                    help="write a push-time digest to PATH and exit; renders nothing")
    ap.add_argument("--fixtures", type=Path, metavar="DIR",
                    help="replay saved GitHub API responses from DIR instead of the network (needs --out)")
    ap.add_argument("--config", type=Path, metavar="PATH",
                    help="data file to read instead of data/profile.yml")
    ap.add_argument("--out", type=Path, metavar="DIR",
                    help="write outputs under DIR (mirroring repo paths) instead of the repo")
    ap.add_argument("--summary", type=Path, metavar="PATH",
                    help="after a successful write, write a commit message naming what changed to PATH")
    ap.add_argument("--now", metavar="ISO",
                    help="fixed IST time for pulse ages and dates (only with --fixtures)")
    args = ap.parse_args()
    if args.fixtures and not args.out:
        ap.error("--fixtures needs --out, so a replay never overwrites the repo's files")
    if args.now and not args.fixtures:
        ap.error("--now only works with --fixtures")
    if args.fixtures and (args.fingerprint or args.require_token):
        ap.error("--fixtures can't be combined with --fingerprint or --require-token")

    token = os.environ.get("PROFILE_TOKEN") or None
    if args.fingerprint:
        return fingerprint(args.fingerprint, token)
    gh = ReplayGitHub(args.fixtures) if args.fixtures else GitHub(token)
    config = args.config or CONFIG
    config_name = "data/profile.yml" if args.config is None else "the data file"
    now = parse_now(args.now) if args.now else datetime.now(IST)
    try:
        if args.require_token:
            if not token:
                raise RenderError("PROFILE_TOKEN is not set")
            try:
                gh.get("/rate_limit")
            except RenderError:
                raise RenderError("PROFILE_TOKEN was rejected") from None
        try:
            cfg = yaml.safe_load(config.read_text(encoding="utf-8"))
        except OSError:
            raise RenderError(f"could not read {config_name}") from None
        except yaml.YAMLError as e:
            raise RenderError(f"{config_name} is not valid YAML: {e}") from None
        root = args.out.resolve() if args.out else ROOT
        out, data = render_all(cfg, gh, now, args.site, history=root / HISTORY.relative_to(ROOT))
    except RenderError as e:
        print(f"render failed, nothing written: {e}", file=sys.stderr)
        return 1

    changed = write_out(out, root, args.site)
    if args.summary:
        args.summary.write_text(data["summary"], encoding="utf-8", newline="\n")
    titles = ", ".join(e["title"] for e in data["public"] + data["private"])
    print(f"featured: {titles}; {changed} file(s) changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
