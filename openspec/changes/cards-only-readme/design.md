## Context

The README mixes generated SVG regions with text: a hand-written About, `##` headings, featured row labels, a "Recently shipped" `<sub>` line, a `<details>` diagram toggle and a `<details>` All projects list and table. The owner wants a cards-only page that updates itself. Constraints carried over: all-or-nothing render, no silent overflow, private names never written, dark flat cards (D1), no external resources, contrast ≥ 4.5:1. The site keeps its own HTML and is out of scope.

## Goals / Non-Goals

**Goals:** README = marker regions of images only; every fact generated; links kept wherever a card maps to one URL.

**Non-Goals:** changing the site (it still uses `featured_cards()` headings and `private_entry`/`public_cells` HTML); new API calls; changing the poll fingerprint; showing About copy on the site.

## Decisions

### D1. README skeleton
`README.md` becomes the eight marker pairs in `REGIONS` order, separated by blank lines, nothing else. Rewritten once by hand in this change (outside-region content is the only hand-owned part, and it becomes empty). `render_readme` is unchanged in shape; a new test asserts no text outside tags.

### D2. Hero band
`render_hero(cfg, data)` keeps the 840×260 upper part and adds rows from `hero_rows(cfg, data)` → `[(label, text)]`, shared with the alt text. Row: label at x=40 (12.5px, 600, Blue/Leaf/Cyan), copy at x=180, 14px TEXT, `wrap(..., svg_measure(14), 620, 2)`. Row height 22 per line + 12 gap; height = 260 + 16 + Σ rows + 20. "Now building" = `" · ".join(private titles) + " in private · " + public[0].title + " in public"`. `about` keys validated against `("background", "off_clock")` in `render_all` before API calls. Alternative (a separate about.svg) rejected by the owner.

### D3. Pulse footer
`render_pulse(rows, now, shipped)` adds, when `shipped`, a hairline and `shipped_text()` wrapped to 2 lines at 12.5px muted. `pulse_alt` appends the line. `pulse_block` drops the `<sub>`. Ledger logic unchanged; `data["shipped"]` is computed before assets render (already true in `render_all`).

### D4. All projects
- `render_private_projects(data)`: 860 wide, header row (badge "All projects" in Amber + counts right), rows of 46px: line 1 title (14 bold) + version (mono 12) + "w/ @h" (12.5 muted), stack right-aligned (12 muted); overlap → `RenderError(f"private project #{i} row is too long; shorten it")` (numbered, never titled — titles are safe but keep numbering style). Line 2 summary 12.5 muted, `wrap(..., 1)` with "…". Alt: "All projects: N private · M public. Private: <title> (<version>): <summary>. <stack>; …".
- `render_repo_card(row, user)`: 420×190 fixed. Repo: badge "Public repo" Blue, corner "★ n" (add `stars` to rows in `gather`), title = label or repo name (fail if wider than box), about wrapped 2 lines, pills at y 146. Group: badge "Public · N repos", members line `" · ".join(names)` wrapped 1 line with "…" at y 128, pills shifted to 150. Href: repo url, group → `https://github.com/{user}?tab=repositories`.
- Block: `<a name="all-projects"></a>` then `<p align="center">` private image, then `<p align="center">` with linked repo cards at 49% width.
- Stale cards: in `render_all`, every `ASSETS.glob("repo-*.svg")` not in `out` gets `None` (delete). Replays map paths under `--out`; deleting a missing file is a no-op.

### D5. Featured, stack, diagram, activity, connect
`featured_block` drops the `**heading**` lines and keeps two `<p>` rows, so public and private cards stay on separate lines. `render_stack` adds a 40px header with `badge("Tech stack", BLUE)`. `diagram_block` = bare `<p>` image. Activity and connect unchanged (cards carry badges; buttons name networks).

### D6. Leak check every SVG
`render_all` runs `check_no_private_names(content, private_repos, f"assets/{name}")` on every `str` SVG in `out`, replacing the per-file checks for pulse and pipeline. Tokenless runs have an empty list, as today.

## Risks / Trade-offs

- [About not selectable, employer link lost, SEO text gone] → owner's choice; alt text still carries every word for screen readers and search.
- [Public repo cards add images (5 now) and page length] → small fixed-height cards two per line; group stays one card.
- [Long titles overflow new layouts] → fail-fast checks with numbered errors, as elsewhere.
- [Commit summary region names unchanged] → `REGIONS` unchanged, so messages still read "Refresh profile: projects".

## Migration Plan

One PR: renderer + tests + fixtures + `profile.yml` `about` + README skeleton + CLAUDE.md. Review `site-preview` artifact (unchanged) and the branch README in light/dark/mobile before merge. Rollback = revert the PR (next render restores the old assets; stale new assets are removed by `git revert`).

## Open Questions

None.
