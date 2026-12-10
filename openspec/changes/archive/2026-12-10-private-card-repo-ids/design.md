## Context

`card.repo` ("owner/name") sits under each private card in `data/profile.yml`. Everything downstream (`card_repos()`, `gather()`, the leak checks, `fingerprint()`) reads it from the loaded config. The profile repo is public, so the file shows the names. One of the three names (5 chars) also appears as a plain word in two archived OpenSpec changes and in a `profile.yml` comment. The owner expects to grow to ~10 private projects and wants adding one to stay a single edit.

## Goals / Non-Goals

**Goals:**
- No private card repo name in any committed file from now on.
- Adding a card stays one edit in `data/profile.yml`: nothing else to keep in sync.
- Same behaviour as today in CI once the IDs are set.

**Non-Goals:**
- Rewriting git history or editing archived OpenSpec changes.
- Hiding project titles or copy; only repo names are private.

## Decisions

**D1. Repository IDs in the data file.** Each card gets `card.repo_id`, GitHub's numeric repository ID. `GET /repositories/{id}` returns the repo, including `full_name` and `pushed_at`, to a token that can read it, and 404 to everyone else, so the number reveals nothing. IDs survive renames. Alternatives: a secret JSON mapping of title to `owner/name` plus a gitignored local copy (built first, then dropped: every new card meant editing the data file, the local file and the secret); cards without any repo link (drops rotation, pulse, read versions and polling); listing the repos the fine-grained token can see (breaks the "never list repos with the token through an endpoint that can return private ones" rule).

**D2. Resolve once, in memory, before `gather()`.** With a token, `resolve_card_repos(cfg, gh)` calls `/repositories/{id}` for each card and writes `full_name` into the card's in-memory `card["repo"]`. Everything downstream keeps reading `card["repo"]`, so `gather()`, `card_version()` and the leak checks don't change. One extra API call per card per render; acceptable. Without a token nothing is resolved and cards have no repo, as tokenless runs already behave (file order, versions from the file, pulse untouched).

**D3. Validate offline on every run.** Right after YAML load: no `card.repo` anywhere in the file; `repo_id` must be a positive integer (not a bool or string), unique across cards, and only under a private project's `card:`. Errors name "private card #N" and never print a value. Resolution errors (404, 403, network) become "private card #N is not readable with the token", branching on nothing from the message, so the request URL is never printed.

**D4. Fingerprint resolves the same way.** With a token, `fingerprint()` reads `pushed_at` from `/repositories/{id}` for each card when every card has an ID (rotation needs them all, as `card_repos()` does today). Errors still become `error`.

**D5. Tokenless runs can't leak-check names.** They don't know them. Acceptable: tokenless runs don't change `pulse.svg`, and CI always renders with the token, so the full leak check runs before every commit and deploy. Documented in CLAUDE.md.

**D6. One-off ID filler.** `scripts/fill_repo_ids.py` (kept in the scratchpad, not committed) reads the old `card.repo` values from `git show HEAD:data/profile.yml`, resolves each to its ID with the owner's `PROFILE_TOKEN` via `/repos/{owner}/{name}`, and replaces each card's `repo:` line with `repo_id:` in `data/profile.yml`. It prints only "card #N: ok". Run by the owner in their own terminal, so the token never enters the chat.

## Risks / Trade-offs

- [GitHub redirects old repo URLs after a rename] → The redirect only serves people who can already read the private repo; for others it's a 404, same as now.
- [Someone guesses an ID] → Without read access the API answers 404 for a private repo, so an ID gives nothing away.
- [An ID typo] → Resolution fails with "private card #N is not readable with the token", which also covers a token missing access.
- [The old names stay in history and in archived specs] → Accepted; an optional rename makes them name nothing that exists.

## Migration Plan

1. Owner runs the filler locally with their token: `repo:` lines become `repo_id:`.
2. Push the branch; dispatch the workflow on it; confirm a green render with pulse, versions and rotation unchanged; merge.
3. Optional: rename the three private repos on GitHub. Nothing in this repo changes; the next render proves the IDs and `PROFILE_TOKEN` still work.

Rollback: revert the commit. That puts the old names back in the file, so prefer fixing forward.

## Open Questions

_None._
