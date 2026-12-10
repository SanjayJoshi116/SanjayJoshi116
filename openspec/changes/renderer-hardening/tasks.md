Ships as three PRs, each from a fresh branch off `main`, merged before the next starts:
- **PR1 safety net** (`renderer-hardening-1`): 1, 2, 3, 4, 8, 9.1, 9.2a, 9.3, 10.1a
- **PR2 ledger and commit summaries** (`renderer-hardening-2`): 5, 6, 9.2b, 10.1b, 10.2
- **PR3 site metadata** (`renderer-hardening-3`): 7, 10.1c, 10.3

Each commit only after the owner's yes; the owner pushes and opens each PR.

## 1. Prerequisite

- [x] 1.1 Confirm `private-card-repo-ids` is merged (fixtures use `card.repo_id`); archiving can follow later

## 2. Replay mode and render split

- [x] 2.1 Split `main()` into `render_all(cfg, gh, now, site)` returning the `out` dict and `write_out(out, root)`; live output must be byte-identical to before
- [x] 2.2 Add `ReplayGitHub(folder)` mapping REST paths and GraphQL queries to fixture files; a missing fixture fails naming the request
- [x] 2.3 Add `--fixtures`, `--config`, `--out`, `--now`; `--out` required with `--fixtures`, `--now` only with `--fixtures`
- [x] 2.4 Create `tests/fixtures/` with a fake-name `profile.yml` (cards with fake `repo_id`s), and the minimal API responses (including `/repositories/{id}`) for a full `--site` render

## 3. Tests

- [x] 3.1 `tests/test_render.py`: clean fixture renders README, assets and site under a temp `--out`; repo files untouched
- [x] 3.2 `tests/test_leaks.py`: one table of fields (title, card summary, tags, All projects copy, diagram title/detail, case problem/approach/outcome/slug, version label, group about); each planted name (`owner/name` and bare) fails without writing and without the name in the error
- [x] 3.3 Run `python -m unittest discover tests` locally; all green

## 4. Retry

- [x] 4.1 Retry once after 3 s in `GitHub._request` on network errors and 5xx; never on 4xx; prints nothing
- [x] 4.2 Test it with a replay client that fails once (5xx and timeout) and one that returns 404

## 5. Version ledger and shipped lines

- [ ] 5.1 Read/update `data/history.yml` on token runs (baseline on first sight, entry on any change, same-day replace), written in the same all-or-nothing pass; untouched without a token
- [ ] 5.2 Append the "Recently shipped" line (≤3 entries, last 30 IST days) to the README pulse region and the site's Now section
- [ ] 5.3 Add the "Releases" list (≤10, newest first, `.screen-only`) to private case-study pages
- [ ] 5.4 Tests with `--now`: first run writes baselines only; a bump shows in README, Now and Releases; a failed render leaves the ledger unchanged

## 6. Commit summary

- [ ] 6.1 `--summary PATH`: subject from changed regions + ledger entries added this run, "…" past 72 chars with the full list in the body; leak-checked
- [ ] 6.2 Gitignore `.render-summary`; workflow commits with `git commit -F .render-summary` when present, else the fixed message; add `data/history.yml` to `git add`

## 7. Site metadata

- [ ] 7.1 Write `site/sitemap.xml` with absolute URLs for home and every case-study page
- [ ] 7.2 Add schema.org `Person` microdata (name, description, url, sameAs) to the home page; add `itemtype` to the leak check's fixed values; no `<script>`

## 8. Print check

- [x] 8.1 `scripts/check_print.py SITE_DIR`: print `index.html` with headless Chrome on A4 and Letter, fail unless each is exactly 1 page; 0 pages counts as failure; locally skips with a message when no Chrome/Edge is found
- [x] 8.2 Run it against the current live-data site locally; both sizes must be 1 page. If not, tighten print-only CSS: spacing first, then fonts down to a 9pt body floor; still too long → stop and ask before cutting content

## 9. Workflow

- [x] 9.1 Add a `check` job on `pull_request`: pyyaml + Pillow + fonts, unittest, replay `--site --out`, `check_print.py`; no secrets
- [x] 9.2a Render job: run `check_print.py site` after the render and before the commit
- [ ] 9.2b Render job: pass `--summary` (commit with it, see 6.2)
- [ ] 9.3 Open a test PR; confirm the `check` job runs green, and red when a test is broken on purpose

## 10. Docs and review

- [x] 10.1a CLAUDE.md (PR1): new commands (`unittest`, replay, `check_print.py`), `tests/`, retry, the PR check job; drop the manual print step from the review rule
- [ ] 10.1b CLAUDE.md (PR2): `data/history.yml`, shipped lines, Releases, `.render-summary`
- [ ] 10.1c CLAUDE.md (PR3): sitemap, microdata
- [ ] 10.2 Branch review: rendered profile, `site-preview` artifact (light, dark, mobile, a case-study page)
- [ ] 10.3 After merge: first token render writes the baseline ledger; the commit message is descriptive; live site has `sitemap.xml`
