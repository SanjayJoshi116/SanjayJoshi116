## Why

The renderer's most important rules (no private repo name in any output, text never overflows, the CV prints on one page) are enforced only at run time on `main`, and one of them only by hand. There are no tests, branches get no automatic check, a single network blip fails a render that may not be retried for hours, ~150 bot commits all say "Refresh profile assets", and nothing records when a project shipped a new version. This change adds a safety net and a few cheap, visible improvements. It builds on `private-card-repo-ids` and should land after it.

## What Changes

- **Offline replay mode.** The renderer can run against saved GitHub API responses and a fixture data file, writing to a chosen output folder instead of the repo. No token, no network.
- **Tests** (standard library `unittest`, no new dependency): leak-invariant tests that plant a fake private repo name in every copy field and expect the render to fail, plus a smoke test that a full fixture render (README, assets, site) succeeds.
- **PR check job.** `pull_request` runs the tests and the offline site render, and checks the printout, without secrets.
- **Print-fit check.** The printed home page must be exactly one page, checked in CI with headless Chrome on every site render and on PRs. Replaces the manual "fits one page" step. No PDF is published.
- **Descriptive bot commits.** The commit message names what changed (sections and version bumps by project title), e.g. `Refresh profile: pulse, Expense Tracker v1.26`.
- **One retry** on network errors and HTTP 5xx; never on 4xx.
- **Search metadata.** `site/sitemap.xml` and schema.org `Person` microdata on the home page (no script, so pages stay script-free).
- **Version ledger.** Token runs record each private project's version changes in a committed `data/history.yml` (title, version, IST date). It feeds a "Recently shipped" line under the pulse strip in the README, the same line in the site's Now section, and a version timeline on private case-study pages.

## Capabilities

### New Capabilities

- `render-verification`: offline replay mode, the test suite, the PR check job and the automated print-fit check.

### Modified Capabilities

- `profile-asset-generator`: transient API retry, descriptive commit messages, the version ledger, and the "Recently shipped" line in the pulse region.
- `profile-landing-page`: print fit checked automatically instead of by hand, sitemap and person microdata, "Recently shipped" in Now, version timeline on private case-study pages.

## Impact

- `scripts/render_profile.py`: `GitHub` gets a replay variant and a retry; `main()` gets `--fixtures`, `--config`, `--out` and `--summary`; ledger read/update; new README/site output.
- New `tests/` (unittest + fixture JSON + fixture `profile.yml` with fake names) and `scripts/check_print.py`.
- `.github/workflows/render-profile.yml`: new `check` job on `pull_request`; print check and summary-based commit message in the render job; `data/history.yml` added to the commit.
- New committed, generated file `data/history.yml`.
- CLAUDE.md (commands, layout, review checklist), specs.
- No new pip dependencies; Chrome is preinstalled on `ubuntu-latest`.
