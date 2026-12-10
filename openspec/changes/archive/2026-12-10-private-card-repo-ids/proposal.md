## Why

The renderer never writes a private card repo name to the README, SVGs, site or logs, but the names it protects come from `projects.private[].card.repo` in `data/profile.yml`, and that file is committed to this public repo. All three card repo names are readable there today, and in the file's history. The leak check protects the outputs while the input gives the names away.

The fix has to stay as easy as today: adding a card (up to ~10 over time) must stay one edit in one file, with no secret or second file to keep in sync.

## What Changes

- **BREAKING (config):** `card.repo` is no longer allowed in `data/profile.yml`. Any `card.repo` there fails every run, with or without a token, so the names can't come back by accident.
- Each card names its repo by GitHub's numeric repository ID instead: `card.repo_id: 812345678`. An ID resolves to nothing for anyone without access to the repo, and it doesn't change when the repo is renamed.
- With a token, the renderer resolves each ID through `GET /repositories/{id}` and keeps the returned `owner/name` in memory only. Rotation, versions, the pulse strip, the poll fingerprint and the leak checks then work as before.
- `repo_id` is validated on every run: a positive integer, unique across cards, only under `card:`. Errors name cards by number and never print an ID's resolved name.
- A one-off helper fills in the IDs for the existing cards from the names in git history, using the owner's token, without printing any name.
- The comment in `profile.yml` that hints at one repo name goes away.
- Optional, by the owner: rename the three private repos so the names left in git history no longer point at them. IDs survive the rename, so nothing in the repo changes.

## Capabilities

### New Capabilities

_None._

### Modified Capabilities

- `profile-asset-generator`: private card repos are named by repository ID instead of `owner/name`. The data source, poll, and leak-check requirements change to resolve names at run time, and a new requirement keeps repo names out of the committed data file.

## Impact

- `scripts/render_profile.py`: config validation (`repo_id`, no `card.repo`), ID resolution with the token, fingerprint.
- `data/profile.yml`: three `card.repo` lines become `card.repo_id`; one comment reworded.
- No new secret, no new local file, no workflow change. `PROFILE_TOKEN` is unchanged (it already needs access to each card repo, and fine-grained tokens follow a renamed repo).
- Tokenless local runs no longer know the names, so they can't leak-check them; CI always has the token and keeps the full check before any commit.
- `CLAUDE.md` and the `profile-asset-generator` spec text.
- Not covered: git history keeps the old names. An optional rename makes them stale instead of rewriting history. Archived OpenSpec docs that mention one name as a plain word stay as they are.
