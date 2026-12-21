# profile-asset-generator Specification

## Purpose

Automatically regenerates the profile SVG assets from one data file and the GitHub API, so stars, stats, and featured projects stay current without hand edits and without exposing non-allowlisted private repositories.

## Requirements

### Requirement: Single data source
All human-authored profile content used by the assets (the intro, featured allowlists, private card copy and version labels, the stack and the connect list) SHALL come from `data/profile.yml`.

#### Scenario: Intro edit
- **WHEN** the owner edits `intro` in `data/profile.yml` and pushes
- **THEN** the regenerated `hero.svg` and the hero alt text show the new intro, with no manual edit

### Requirement: Scheduled and push-triggered regeneration
A GitHub Actions workflow SHALL regenerate the assets daily and on any push that changes `data/profile.yml` or the asset templates. It SHALL also be manually runnable. In addition, it SHALL poll every 10 minutes between 06:22 and 23:12 IST and regenerate only when a repository's last push time, `data/profile.yml` or the renderer has changed since the last successful render. The polled set SHALL be the owner's public repositories, except hidden ones and the profile repository itself, and the private repositories named by `projects.private[].card.repo_id`, and no other private repository. The first poll of each IST calendar day SHALL regenerate, so relative ages stay current. The daily, push and manual runs SHALL regenerate regardless of the poll result. No poll slot SHALL share a minute with the daily schedule.

#### Scenario: Daily refresh
- **WHEN** the daily schedule fires
- **THEN** the workflow runs and refreshes stars, stats, and featured selection

#### Scenario: Push to a watched repo during the day
- **WHEN** a private card repository or a public repository is pushed at 14:05 IST
- **THEN** the next poll that runs (14:12 IST if that slot is not dropped) detects the change and regenerates the assets

#### Scenario: Dropped polls
- **WHEN** GitHub drops some poll slots
- **THEN** the next poll that does run detects any change since the last successful render and regenerates the assets

#### Scenario: Nothing pushed since the last render
- **WHEN** a poll fires and no polled repository has a newer push time than at the last successful render, and neither `data/profile.yml` nor the renderer has changed
- **THEN** the run ends without rendering or committing

#### Scenario: Asset commit does not re-trigger
- **WHEN** a render commits refreshed assets to the profile repository and nothing else is pushed
- **THEN** the next poll in the same IST day ends without rendering

#### Scenario: Lost push render
- **WHEN** a push that changes `data/profile.yml` or the renderer gets no successful render (its run was dropped, cancelled while pending, or failed)
- **THEN** the next poll detects the change and regenerates the assets

#### Scenario: New day
- **WHEN** the first poll of an IST calendar day fires
- **THEN** it regenerates the assets even if no repository was pushed

#### Scenario: Night hours
- **WHEN** a watched repository is pushed at 23:40 IST
- **THEN** no poll runs before 06:22 IST, and the first poll from 06:22 IST regenerates the assets

#### Scenario: Failed render is retried
- **WHEN** a poll detects a change but the render fails
- **THEN** the next poll detects the same change and renders again

#### Scenario: Missing poll state
- **WHEN** no saved fingerprint from a previous render is available
- **THEN** the poll treats it as changed and regenerates the assets

### Requirement: Commit only on change
The workflow SHALL commit regenerated assets only when their content differs from what is already committed.

#### Scenario: No-op run
- **WHEN** a run produces assets byte-identical to the committed ones
- **THEN** no commit is created

### Requirement: Allowlist-bounded recency rotation
Featured cards SHALL be the 2 most recently pushed public repositories and the 2 most recently pushed private repositories, chosen only from allowlists in `data/profile.yml`. The generator MUST NOT enumerate or emit names of private repositories outside the allowlist, and forks MUST be excluded.

#### Scenario: Non-allowlisted private repo pushed
- **WHEN** a private repository not on the allowlist is the most recently pushed repo
- **THEN** it is neither featured nor named in any generated asset, log, or commit

#### Scenario: Rotation
- **WHEN** an allowlisted private repo is pushed more recently than one of the currently featured private repos
- **THEN** the next run features it in place of the older one

### Requirement: Private cards carry no repo links
Generated private cards SHALL show copy and a version label from `data/profile.yml` and MUST NOT include the repository URL or any live metrics from it.

#### Scenario: Private card content
- **WHEN** a private card is generated
- **THEN** it contains the curated name, summary, and version label, and no GitHub URL

### Requirement: Least-privilege token
API access beyond public data SHALL use a fine-grained, read-only token stored as a repository secret, scoped to the allowlisted repositories with Metadata: read and Contents: read and no other permission. Contents access SHALL be used only to read each card repository's version file; file contents MUST NOT be written to any output or log, except the validated version label. The token MUST NOT appear in logs or generated files. The pulse strip SHALL be built from repository metadata (`pushed_at`) only.

#### Scenario: Missing token
- **WHEN** the secret is absent or invalid
- **THEN** the run fails without overwriting existing assets and reports the error

#### Scenario: Metadata-only pulse
- **WHEN** the token has Metadata: read and no other permission on the allowlisted repositories, and every private card sets `version_from: manual`
- **THEN** the run succeeds and renders the pulse strip, with the versions from `data/profile.yml`

#### Scenario: Contents permission missing
- **WHEN** the token lacks Contents: read on a card repository whose version is read from the repository
- **THEN** the run fails naming the card by its number and the missing permission, without naming the repository, and writes nothing

### Requirement: Failure leaves existing assets intact
If any API call or render step fails, the workflow SHALL keep the previously committed assets unchanged.

#### Scenario: API outage
- **WHEN** the GitHub API returns errors during a run
- **THEN** no assets are modified or committed, and the run is marked failed

### Requirement: Generated README regions
The generator SHALL regenerate every README region from `data/profile.yml` and the API: hero, featured, pulse, diagram, projects, stack, activity and connect. Content outside the marked regions SHALL be left as it is, and the README SHALL hold nothing outside them but whitespace.

#### Scenario: Intro edit reaches the alt text
- **WHEN** the owner edits `intro` in `data/profile.yml` and the generator runs
- **THEN** both `hero.svg` and the hero image's alt text in the README show the new intro

#### Scenario: Stack edit reaches the alt text
- **WHEN** the owner adds a tool to a `stack` group and the generator runs
- **THEN** the stack image's alt text lists the new tool under its group

#### Scenario: About edit
- **WHEN** the owner edits `about.off_clock` and the generator runs
- **THEN** `hero.svg` and the hero alt text show the new copy, with no hand edit to the README

### Requirement: Missing region markers fail the run
If any generated region's start or end marker is missing from the README, the generator SHALL fail and write nothing.

#### Scenario: Marker deleted
- **WHEN** the All projects end marker has been removed from the README
- **THEN** the run fails with an error naming the missing marker, and no asset or README change is written

### Requirement: Private project defined once
Each private project's title SHALL be defined once in `data/profile.yml`, and each private project SHALL have one version label that is used by its featured card (if featured), the pulse strip, its All projects entry and every place the landing page shows it. For a private project with a card, the label SHALL come from its repository when a token is available, unless the card sets `version_from: manual`; otherwise it SHALL be the `version` in `data/profile.yml`.

#### Scenario: Title edit
- **WHEN** the owner renames a featured private project in `data/profile.yml`
- **THEN** the card SVG, the card's alt text and the All projects entry all show the new title

#### Scenario: Version bump in the repository
- **WHEN** a card repository's version file changes from 0.41.0 to 0.58.0 on its default branch and the next render runs with a token
- **THEN** the featured card, pulse strip, All projects entry and landing page all show v0.58, while `data/profile.yml` still says v0.41

#### Scenario: Project without a card
- **WHEN** a private project has no card
- **THEN** its All projects entry shows the `version` from `data/profile.yml`

### Requirement: Private repo names never written to the README
Generated README content and every generated SVG MUST NOT contain the `owner/name` of any private card repository, or its bare name as a whole word, as resolved from its `repo_id` on runs with a token. The generator SHALL check the rendered README and each rendered SVG before writing and fail if any is found, naming the file but never the value.

#### Scenario: Leak check
- **WHEN** a private project's copy contains its own `owner/name` repository value
- **THEN** the run fails without writing, and the error does not print the repository value

#### Scenario: Leak check on the hero
- **WHEN** `about.background` contains a private card repository's bare name
- **THEN** the run fails naming `assets/hero.svg`, writes nothing and does not print the name

#### Scenario: Leak check on the projects card
- **WHEN** a private project without a card has its summary set to a private card repository's `owner/name`
- **THEN** the run fails naming `assets/projects-private.svg` or the README, writes nothing and does not print the value

### Requirement: Card repositories named by ID
Private card repositories SHALL be named in `data/profile.yml` only by GitHub repository ID, as `projects.private[].card.repo_id`. No committed file SHALL contain a private card repository's name. On runs with a token the generator SHALL resolve each ID to its repository through the GitHub API and keep the name in memory only. A `card.repo` key anywhere in `data/profile.yml` SHALL fail every run, with or without a token, and the error MUST NOT print its value.

#### Scenario: Token run
- **WHEN** every card has a `repo_id` the token can read
- **THEN** cards rotate by push time, versions are read from the repositories, and the pulse strip is rendered, exactly as when the repositories were named by `card.repo`

#### Scenario: Renamed repository
- **WHEN** a card repository is renamed on GitHub and `data/profile.yml` is unchanged
- **THEN** the next token run resolves the new name and renders as before

#### Scenario: Repo left in the data file
- **WHEN** a private card in `data/profile.yml` still has `card.repo`
- **THEN** the run fails naming the card by its number, writes nothing, and does not print the value

#### Scenario: Run without a token
- **WHEN** the run has no token
- **THEN** no ID is resolved, and the run behaves as a tokenless run does today: cards in file order, versions from `data/profile.yml`, pulse left untouched

### Requirement: Card repository IDs are validated
Every run SHALL check that each `repo_id` is a positive integer, that no two cards share one, and that `repo_id` appears only under a private project's `card`. A violation SHALL fail the run naming the card by number. On a token run, an ID that cannot be resolved SHALL fail the run with "private card #N is not readable with the token", without printing the request or any repository name. A card with no `repo_id` has no repository, as a card without `card.repo` had before.

#### Scenario: Not a number
- **WHEN** the second card's `repo_id` is a string
- **THEN** the run fails with "private card #2" in the error, before any API call

#### Scenario: Duplicate ID
- **WHEN** two cards have the same `repo_id`
- **THEN** the run fails naming the second card by number

#### Scenario: Unreadable ID
- **WHEN** a token run resolves a `repo_id` that returns HTTP 404
- **THEN** the run fails naming the card by number, writes nothing, and prints no URL

### Requirement: Unlisted public repos still appear
A public, non-fork repository other than the profile repository that has no entry in `data/profile.yml` (neither under `repos` nor in a group) and is not hidden SHALL still get an All projects card, using its API language and description. A missing entry MUST NOT fail the run.

#### Scenario: New public repo
- **WHEN** the owner creates a new public repository and the daily run fires
- **THEN** the run succeeds and the repository gets a card with its GitHub language and description, and the public count includes it

#### Scenario: Hidden repo
- **WHEN** a public repository is listed under `hide`
- **THEN** it has no card and is not counted

#### Scenario: Grouped repo not repeated
- **WHEN** a public repository is a member of a group
- **THEN** it is named only on the group's card, not on a card of its own

### Requirement: Repo count matches the public table
The "public repos" figure on the stats card SHALL count exactly the repositories shown as All projects cards, counting each member of a group: public, non-fork, not the profile repository, and not hidden.

#### Scenario: Profile repo and hidden repos excluded
- **WHEN** the owner has 13 public repositories, of which 2 are forks, 1 is the profile repository and 2 are hidden
- **THEN** the stats card shows 8 public repos and the private projects card header shows 8 public

#### Scenario: Grouped repos counted individually
- **WHEN** 5 of the 8 shown public repositories are in one group, so there are 4 public cards
- **THEN** the stats card and the private projects card header both show 8 public

### Requirement: Generated Activity and Connect regions
The generator SHALL regenerate the README's Activity region (stats and languages images with their alt text) and Connect region (one button per entry in the `connect` list of `data/profile.yml`). The same marker and failure rules as the other generated regions SHALL apply.

#### Scenario: Connect link edit
- **WHEN** the owner changes the YouTube URL in `data/profile.yml` and the generator runs
- **THEN** the YouTube button links to the new URL, with no hand edit to the README

#### Scenario: Missing marker
- **WHEN** the `connect` end marker is missing from the README
- **THEN** the run fails naming the marker and writes nothing

### Requirement: Languages follow the public table
Language totals SHALL skip hidden repos, so the languages card reflects the repos the README lists plus allowlisted private repos.

#### Scenario: Hidden repo's language drops out
- **WHEN** a PHP-only repo is in `projects.public.hide`
- **THEN** its PHP bytes are not counted on the languages card

### Requirement: Generated pulse region
The generator SHALL regenerate `pulse.svg` and the README's `pulse` region (the pulse image with its alt text) from the private projects whose card names a repository (`card.repo_id`) and their `pushed_at` values. Relative ages SHALL be computed against the run's current UTC date. The same marker and failure rules as the other generated regions SHALL apply.

#### Scenario: Push moves a project up
- **WHEN** Expense Tracker is pushed and the next run fires
- **THEN** Expense Tracker moves to the top row with "active today"

#### Scenario: Missing pulse marker
- **WHEN** the `pulse` end marker is missing from the README
- **THEN** the run fails naming the marker and writes nothing

### Requirement: Pulse left untouched without a token
When the run has no token, the generator SHALL leave `pulse.svg` and the README's `pulse` region byte-identical to their current content, and render everything else as usual.

#### Scenario: Local run without a token
- **WHEN** the owner runs the generator locally with no `PROFILE_TOKEN`
- **THEN** `pulse.svg` and the `pulse` region are unchanged, and no private project is named in output, logs or errors

### Requirement: Public repo groups
`data/profile.yml` SHALL support `projects.public.groups`, each with a title, a stack, a one-line description and a list of member repositories. Members missing from the API or hidden SHALL be skipped; a group with no remaining members SHALL be omitted. A repository listed both under `repos` and in a group, or in two groups, SHALL fail the run.

#### Scenario: Missing member
- **WHEN** a group member repository has been deleted
- **THEN** the run succeeds and the group card names only the remaining members

#### Scenario: Duplicate entry
- **WHEN** `CricketScore` appears under `repos` and in a group
- **THEN** the run fails naming `CricketScore` and writes nothing

### Requirement: Diagram defined in the data file
A private project in `data/profile.yml` MAY carry a `diagram` with 3 to 6 `stages`, each with a `title` and a `detail`. At most one project SHALL carry a diagram. The generator SHALL fail and write nothing when a diagram has fewer than 3 or more than 6 stages, when a second project carries one, or when a title or detail does not fit its box on the allowed number of lines.

#### Scenario: Stage edit
- **WHEN** the owner changes a stage's detail in `data/profile.yml` and the generator runs
- **THEN** `pipeline.svg` and the diagram alt text show the new detail, with no manual edit

#### Scenario: Too many stages
- **WHEN** a diagram lists 7 stages
- **THEN** the run fails naming the limit and writes nothing

#### Scenario: Text too long
- **WHEN** a stage title does not fit on one line of its box
- **THEN** the run fails naming the stage and writes nothing

### Requirement: Generated diagram region
The generator SHALL regenerate `pipeline.svg` and the README's `diagram` region (the diagram image with its alt text, not collapsed) from the diagram in `data/profile.yml`, with or without a token. The region SHALL be empty when no project carries a diagram, and `pipeline.svg` SHALL then be deleted. The same marker and failure rules as the other generated regions SHALL apply.

#### Scenario: Missing diagram marker
- **WHEN** the `diagram` end marker is missing from the README
- **THEN** the run fails naming the marker and writes nothing

#### Scenario: No token
- **WHEN** the generator runs without `PROFILE_TOKEN`
- **THEN** `pipeline.svg` and the `diagram` region are rendered exactly as they would be with a token

### Requirement: Diagram leak check
The generator SHALL check the rendered `pipeline.svg` and the rendered `diagram` region for every private repository `owner/name` value and bare name from `data/profile.yml`, with the same matching rules as the README check, and fail before writing if any is found. The error MUST NOT print the value.

#### Scenario: Bare repo name in a stage
- **WHEN** a stage detail contains a private repository's bare name as a whole word
- **THEN** the run fails before writing, naming `assets/pipeline.svg`, and the error does not print the name

### Requirement: Poll leaks nothing to logs
The poll SHALL NOT print repository names, push times, or the fingerprint value. Its log output SHALL be limited to whether a change was detected. If the poll cannot compute the fingerprint, it SHALL treat the result as changed without printing the error detail, so the render runs and reports any failure itself.

#### Scenario: Poll log content
- **WHEN** a poll run's logs are viewed on the public repository
- **THEN** they show only a changed/unchanged result and contain no repository name, push time, or fingerprint

#### Scenario: Poll API failure
- **WHEN** the API fails while the poll computes the fingerprint
- **THEN** the poll reports "changed" without error detail, and the render step runs under its existing failure rules

### Requirement: Card versions read from the repository
For each private card project, when a token is available, the card names a repository (`card.repo_id`) and does not set `version_from: manual`, the generator SHALL read the version from the repository's default branch: from the file named by `card.version_from` if set, otherwise from the first of `VERSION`, `pyproject.toml` and `package.json` that exists. It SHALL take the version from the whole text of a plain file such as `VERSION`, from `[project].version`, `[tool.poetry].version` or `[package].version` in any `.toml` file, and from the top-level `version` in any `.json` file. Files SHALL be read as UTF-8 (a byte-order mark is ignored) or as UTF-16 when they start with a UTF-16 byte-order mark. The value MUST match a dotted numeric version (`<major>.<minor>` with an optional leading `v`, optional further parts and suffix) and SHALL be shown as `v<major>.<minor>`. `version_from: manual` is matched without regard to case. If the repository itself can't be read with the token, the run SHALL fail saying so, before any file is requested. If no file is found, the file can't be decoded or parsed, the value is invalid, or the request fails, the run SHALL fail and write nothing; a refused request (HTTP 403) SHALL be reported as a missing Contents permission or a rate limit. The error SHALL identify the card by its position in `data/profile.yml` and MUST NOT print the repository name or any file content. Without a token the `version` in `data/profile.yml` SHALL be used and no repository file is read. A `version_from` that is not a repository path or `manual`, or one placed on the project instead of under its `card`, SHALL fail every run, with or without a token. Private project titles MUST be unique.

#### Scenario: Auto-detected file
- **WHEN** a card repository has no `VERSION` file and its `pyproject.toml` has `[project]` `version = "0.58.0"`
- **THEN** the card's version label is v0.58

#### Scenario: Explicit file
- **WHEN** a card sets `version_from: frontend/package.json` and that file's `version` is `1.24.0`
- **THEN** the label is v1.24, and no other file is read for that card

#### Scenario: No version file
- **WHEN** none of `VERSION`, `pyproject.toml` and `package.json` exists in a card repository and the card has no `version_from`
- **THEN** the run fails naming the card number, suggesting `version_from`, and writes nothing

#### Scenario: Invalid value
- **WHEN** the version file holds `latest` or any value that is not a dotted numeric version
- **THEN** the run fails naming the card number, without printing the value, and writes nothing

#### Scenario: Local run without a token
- **WHEN** the generator runs without a token
- **THEN** every card uses its `version` from `data/profile.yml` and no repository file is requested

#### Scenario: Leading v and encodings
- **WHEN** a card repository's `VERSION` file holds `v0.12.63`, saved as UTF-16 with a byte-order mark
- **THEN** the label is v0.12

#### Scenario: Repository outside the token's scope
- **WHEN** a card repository is not among the token's repositories
- **THEN** the run fails saying that card number is not readable with the token, not that its version file is missing

#### Scenario: Misplaced version_from
- **WHEN** `version_from` is written on the private project instead of under its `card`, and the run has no token
- **THEN** the run fails naming the card number and writes nothing

### Requirement: Transient API errors retried once
A GitHub API request that fails with a network error or an HTTP 5xx status SHALL be retried once after a short pause. Requests failing with any 4xx status MUST NOT be retried. A retry SHALL print nothing; if the retry also fails, the run fails under the existing rules.

#### Scenario: One timeout
- **WHEN** a request times out once and succeeds on the retry
- **THEN** the run succeeds and its log shows no trace of the retry

#### Scenario: Not found
- **WHEN** a request returns HTTP 404
- **THEN** it is not retried

### Requirement: Descriptive commit messages
When a render commits, the commit subject SHALL name what changed: the README regions whose content changed (hero, featured, pulse, diagram, projects, stack, activity, connect) and each version change recorded in that run by project title and new version, e.g. `Refresh profile: pulse, Expense Tracker v1.26`. A subject that would exceed 72 characters SHALL end with "…" and the full list SHALL go in the body. The message MUST NOT contain a private repository name and SHALL pass the same leak check as the README. If no summary is available the subject SHALL be "Refresh profile assets".

#### Scenario: Version bump
- **WHEN** a render records FitTrack moving to v0.10 and the pulse region changes
- **THEN** the commit subject is "Refresh profile: pulse, FitTrack v0.10"

#### Scenario: Only ages moved
- **WHEN** only the pulse ages changed
- **THEN** the commit subject is "Refresh profile: pulse"

### Requirement: Version ledger
On runs with a token, the generator SHALL keep `data/history.yml`, a generated, committed list of private project version changes, each with the project title, the version label as shown on the profile, and the IST date. The first time a title is seen its current version SHALL be recorded as a baseline, which is never shown as shipped. Afterwards, every run whose resolved version for a title differs from that title's latest entry SHALL add an entry, including a lower version. Two changes for one title on the same IST date SHALL keep only the later one. The ledger MUST NOT contain repository names. Runs without a token SHALL neither read nor write it. The ledger SHALL be written in the same all-or-nothing pass as every other output.

#### Scenario: First token run
- **WHEN** a token run finds no `data/history.yml`
- **THEN** it writes one baseline entry per private project and shows nothing as shipped

#### Scenario: Version bump
- **WHEN** Expense Tracker's resolved version changes from v1.24 to v1.26 on 3 Dec IST
- **THEN** the ledger gains "Expense Tracker, v1.26, 2026-12-03"

#### Scenario: Failed render
- **WHEN** a version changed but the render fails later
- **THEN** `data/history.yml` is not written

### Requirement: Recently shipped line
When `pulse.svg` is rendered and the ledger has non-baseline entries dated within the last 30 IST calendar days, `pulse.svg` SHALL end with a footer line "Recently shipped:" listing at most 3 of them, newest first, each as title, version and short date (e.g. "Expense Tracker v1.26 · 3 Dec"), wrapped to at most 2 lines with "…" past that. The pulse alt text SHALL end with the same line. With no such entries the line SHALL be left out. The README SHALL NOT carry the line as text. The line SHALL pass the leak check.

#### Scenario: Two recent releases
- **WHEN** the ledger has entries for Expense Tracker v1.26 on 3 Dec and FitTrack v0.10 on 28 Nov, and today is 9 Dec IST
- **THEN** `pulse.svg` and its alt text end with "Recently shipped: Expense Tracker v1.26 · 3 Dec, FitTrack v0.10 · 28 Nov"

#### Scenario: Nothing recent
- **WHEN** the newest non-baseline entry is 45 days old
- **THEN** `pulse.svg` has no "Recently shipped" line

### Requirement: Hero about rows
The hero SHALL show, under the intro and chart, a band of labelled rows in this order: "Background" from `about.background`, "Now building" generated from the featured projects, and "Off the clock" from `about.off_clock`. `about` and both of its fields are optional; a row whose copy is absent SHALL be left out, and an unknown key under `about` SHALL fail the run. "Now building" SHALL list the featured private project titles in card order, then the first featured public title, as "<private titles> in private · <public title> in public". Row copy SHALL wrap to at most 2 lines and end with "…" past that; a word wider than the row fails the run.

#### Scenario: Focus moves
- **WHEN** Expense Tracker is pushed and becomes the first featured private card
- **THEN** the next render's "Now building" row starts with Expense Tracker, with no edit to `data/profile.yml`

#### Scenario: No about block
- **WHEN** `data/profile.yml` has no `about`
- **THEN** the hero shows only the "Now building" row

#### Scenario: Typo in about
- **WHEN** `about` has a key `offclock`
- **THEN** the run fails naming the key and writes nothing

### Requirement: All projects cards
The generator SHALL render the README's `projects` region as the `all-projects` anchor, then `projects-private.svg` at full width, then one `repo-<n>.svg` card per public table row (repos in table order, then groups), two per line. `projects-private.svg` SHALL list every private project in file order with its title, version (if any), collaborator handle (if any), stack and summary, under a header with the counts. A repo card SHALL show the repo name with its label (if any), its stars, its stack and its description; a group card SHALL show the group title, the member count, its stack, its description and the member names. A `repo-<n>.svg` left from a previous run with more rows SHALL be deleted. Text that doesn't fit SHALL fail the run (titles, the header) or end with "…" (summaries, descriptions, member lists).

#### Scenario: New public repo
- **WHEN** a new public repository appears and the run fires
- **THEN** a new repo card for it is rendered and linked, and the counts include it

#### Scenario: Row removed
- **WHEN** the previous run rendered `repo-6.svg` and the public rows drop to 5
- **THEN** `repo-6.svg` is deleted in the same write
