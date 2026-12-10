## 0. Branch

- [x] 0.1 Work on a branch (`private-card-repo-ids`); each commit only after the owner's yes. Commit both OpenSpec change folders with this change's code. The owner pushes and opens the PR (`gh` isn't installed)

## 1. Repo IDs in the renderer

- [x] 1.1 Validate on every run, right after YAML load: no `card.repo` anywhere ("private card #N" for cards); `repo_id` a positive int, unique, only under a private project's `card`; numbered errors, no values printed
- [x] 1.2 With a token, resolve each `repo_id` via `/repositories/{id}` into the card's in-memory `card["repo"]` before `gather()`; failures become "private card #N is not readable with the token"
- [x] 1.3 `fingerprint()` reads `pushed_at` from `/repositories/{id}` when every card has an ID (errors still become `error`)
- [x] 1.4 Remove the secret-mapping loader, `data/private.yml` (local file and `.gitignore` entry) and the `PROFILE_CARD_REPOS` workflow env lines

## 2. Data

- [x] 2.1 Write the one-off filler (scratchpad, not committed): old names from `git show HEAD:data/profile.yml`, IDs via `/repos/{owner}/{name}` with the owner's token, `repo:` lines replaced by `repo_id:`; prints only "card #N: ok"
- [x] 2.2 Owner runs the filler in their own terminal; `data/profile.yml` has three `repo_id`s and no `repo:` under any card
- [x] 2.3 Reword the `profile.yml` comments (header, projects block, diagram hint) and the renderer's docstring to describe `repo_id`

## 3. Verify locally

- [x] 3.1 Tokenless run: output identical to the original code's tokenless run
- [x] 3.2 Failure cases each fail with a numbered message and no value printed: `card.repo` left in the data file, `repo_id` as string / zero / bool, duplicate ID, `repo_id` outside a card
- [x] 3.3 Resolution with a stub client: success fills `card["repo"]`; 404 gives the numbered error with no URL
- [x] 3.4 Grep every tracked file for the three names (count only, never print them): only archived OpenSpec docs may still match

## 4. Docs and specs

- [x] 4.1 Update CLAUDE.md: `card.repo_id`, never `card.repo`; resolution with the token; tokenless runs can't leak-check names
- [x] 4.2 Check the delta spec still matches what was built

## 5. Rollout (owner, on GitHub)

- [ ] 5.1 Push the branch; dispatch the workflow on it; confirm green with pulse, versions and rotation unchanged (this is the token render); check the `site-preview` artifact
- [ ] 5.2 Merge to `main`; confirm the render is green
- [ ] 5.3 Optional: rename the three private repos; dispatch the workflow; confirm green with the same pulse, versions and rotation
- [ ] 5.4 Check the live profile and site once more, then archive the change
