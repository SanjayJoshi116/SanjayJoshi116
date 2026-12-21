## 1. Data

- [x] 1.1 Add `about: {background, off_clock}` to `data/profile.yml` from the current About copy (no "Now building", it is generated)
- [x] 1.2 Validate `about` keys in `render_all` before any API call; unknown key fails naming it
- [x] 1.3 Add `stars` to public rows in `gather()` (repo rows only)

## 2. Cards

- [x] 2.1 `hero_rows(cfg, data)` and hero lower band in `render_hero`; hero alt text lists the rows
- [x] 2.2 `render_pulse` footer "Recently shipped" line (hairline, 2-line wrap); `pulse_alt` appends it
- [x] 2.3 `render_private_projects(data)` with header counts, two-line rows, overlap check; alt text
- [x] 2.4 `render_repo_card(row, user)` for repos and groups, fixed height; alt text
- [x] 2.5 "Tech stack" header row in `render_stack`

## 3. README

- [x] 3.1 `featured_block` without headings; `pulse_block` without `<sub>`; `diagram_block` without `<details>`
- [x] 3.2 `projects_block` as anchor + private card + linked repo cards (group → repositories tab)
- [x] 3.3 `render_all`: new outputs, delete stale `repo-*.svg`, leak-check every SVG (replaces pulse/pipeline-only checks)
- [x] 3.4 Rewrite `README.md` to the eight marker pairs only (drop About and headings)

## 4. Tests and fixtures

- [x] 4.1 Fixture `profile.yml` gets `about`; leak field table adds `about background`, `about off_clock`, and a no-card private summary checked against `projects-private.svg`
- [x] 4.2 `test_render`: README has no text outside tags; new assets exist; stale `repo-*.svg` deleted; unknown `about` key fails
- [x] 4.3 `test_ledger`: "Recently shipped" read from `pulse.svg` and its alt, absent from README text
- [x] 4.4 `python -m unittest discover tests` green; replay `--site` render and `check_print.py` unchanged

## 5. Docs and review

- [x] 5.1 Update `CLAUDE.md` layout notes (README cards only, `about`, new assets, leak scope)
- [ ] 5.2 Token render on a branch; review README desktop light/dark and mobile, and `site-preview` artifact
- [ ] 5.3 Archive the change and sync delta specs
