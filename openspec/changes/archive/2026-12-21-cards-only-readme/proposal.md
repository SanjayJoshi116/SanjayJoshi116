## Why

The README still carries text the cards don't: a hand-written About section that goes stale (it still says "Now building: SwingTrade AI … and Contribution Finder" after the focus moved), `##` headings, featured row labels, a "Recently shipped" sub-line, a "How … works" toggle and a long All projects list and table. The owner wants the profile to be cards only, every fact rendered from `data/profile.yml` and the API, so nothing on the page needs a hand edit.

## What Changes

- **BREAKING (layout)**: `README.md` holds only the generated marker regions, each made of `assets/` images; no headings, labels, lists, tables, `<details>` or hand-written text remain.
- **About merged into the hero**: `hero.svg` grows a lower band under the intro and chart with up to three labelled rows: "Background" (new optional `about.background` in `data/profile.yml`), "Now building" (generated: the featured private titles, then the newest featured public title) and "Off the clock" (new optional `about.off_clock`). The hand-written About section and its Agrileaf link are removed. **BREAKING**: About is no longer selectable text and the employer is no longer a link.
- **Headings baked into cards**: `## Featured/Stack/Activity/Connect` and the "Shipped in public" / "Building in private" labels go. The cards' own badges already name public and private work; `stack.svg` gets a "Tech stack" header row.
- **Recently shipped moves into `pulse.svg`** as a footer line (same ledger rules, same entries); the README sub-line is gone.
- **Diagram always shown**: the `diagram` region is the `pipeline.svg` image with no `<details>` toggle (its title is already drawn in the card).
- **All projects as cards**: the `<details>` list and table are replaced by
  - `projects-private.svg`: one full-width card listing every private project (title, version, collaborator, stack, one-line summary) under a header with the "N private · M public" counts; not linked;
  - one `repo-<n>.svg` card per public table row, each linked: a repo card to its repository, a group card to the owner's repositories tab, listing its member names. Cards from a previous run past the current count are deleted.
- Every generated SVG (not only `pulse.svg` and `pipeline.svg`) is leak-checked, since the hero and the projects card now carry private titles and copy.
- Site output is unchanged.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `profile-readme-layout`: section order without About or headings; About requirements removed; All projects becomes cards; diagram no longer collapsed; grouped repos become a card.
- `profile-asset-generator`: README regions no longer leave hand-written text; hero rows from `about` and featured data; pulse region loses its text line; projects region renders cards; leak check covers every SVG; repo cards deleted when no longer rendered.
- `glass-svg-assets`: required asset set grows (`projects-private.svg`, `repo-*.svg`); hero band rows; pulse footer line; stack header.

## Impact

- `scripts/render_profile.py`: `render_hero`, `render_stack`, `render_pulse`, new `render_private_projects` and `render_repo_card`, README block functions, `asset_alts`, `render_all` (new outputs, stale card deletion, leak check loop), `gather` (stars on public rows).
- `data/profile.yml`: new `about` block (`background`, `off_clock`); `README.md`: rewritten once to markers only.
- `tests/`: fixtures gain `about`; leak field table adds `about background`/`about off_clock`; ledger tests read "Recently shipped" from `pulse.svg`; render tests expect the new assets and no text in README.
- `CLAUDE.md` layout notes; main specs synced at archive.
- No new API calls or token scopes; fingerprint unchanged.
