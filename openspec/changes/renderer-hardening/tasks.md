## 1. Prerequisite

- [ ] 1.1 Confirm `private-card-repo-ids` is merged (fixtures use `card.repo_id`); archiving can follow later

## 2. Replay mode and render split

- [ ] 2.1 Split `main()` into `render_all(cfg, gh, now, site)` returning the `out` dict and `write_out(out, root)`; live output must be byte-identical to before
- [ ] 2.2 Add `ReplayGitHub(folder)` mapping REST paths and GraphQL queries to fixture files; a missing fixture fails naming the request
- [ ] 2.3 Add `--fixtures`, `--config`, `--out`, `--now`; `--out` required with `--fixtures`, `--now` only with `--fixtures`
- [ ] 2.4 Create `tests/fixtures/` with a fake-name `profile.yml` (cards with fake `repo_id`s), and the minimal API responses (including `/repositories/{id}`) for a full `--site` render

## 3. Tests

- [ ] 3.1 `tests/test_render.py`: clean fixture renders README, assets and site under a temp `--out`; repo files untouched
- [ ] 3.2 `tests/test_leaks.py`: one table of fields (title, card summary, tags, All projects copy, diagram title/detail, case problem/approach/outcome/slug, version label, group about); each planted name (`owner/name` and bare) fails without writing and without the name in the error
- [ ] 3.3 Run `python -m unittest discover tests` locally; all green

## 4. Retry

- [ ] 4.1 Retry once after 3 s in `GitHub._request` on network errors and 5xx; never on 4xx; prints nothing
- [ ] 4.2 Test it with a replay client that fails once (5xx and timeout) and one that returns 404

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

- [ ] 8.1 `scripts/check_print.py SITE_DIR`: print `index.html` with headless Chrome on A4 and Letter, fail unless each is exactly 1 page; 0 pages counts as failure; locally skips with a message when no Chrome/Edge is found
- [ ] 8.2 Run it against the current live-data site locally; both sizes must be 1 page

## 9. Workflow

- [ ] 9.1 Add a `check` job on `pull_request`: pyyaml + Pillow + fonts, unittest, replay `--site --out`, `check_print.py`; no secrets
- [ ] 9.2 Render job: pass `--summary`, run `check_print.py site` after the render and before the commit
- [ ] 9.3 Open a test PR; confirm the `check` job runs green, and red when a test is broken on purpose

## 10. Docs and review

- [ ] 10.1 CLAUDE.md: new commands (`unittest`, replay, `check_print.py`), `tests/`, `data/history.yml`, `.render-summary`; drop the manual print step from the review rule
- [ ] 10.2 Branch review: rendered profile, `site-preview` artifact (light, dark, mobile, a case-study page)
- [ ] 10.3 After merge: first token render writes the baseline ledger; the commit message is descriptive; live site has `sitemap.xml`
