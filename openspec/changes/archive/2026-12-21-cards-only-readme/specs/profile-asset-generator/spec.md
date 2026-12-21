## ADDED Requirements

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

## MODIFIED Requirements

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

### Requirement: Public repo groups
`data/profile.yml` SHALL support `projects.public.groups`, each with a title, a stack, a one-line description and a list of member repositories. Members missing from the API or hidden SHALL be skipped; a group with no remaining members SHALL be omitted. A repository listed both under `repos` and in a group, or in two groups, SHALL fail the run.

#### Scenario: Missing member
- **WHEN** a group member repository has been deleted
- **THEN** the run succeeds and the group card names only the remaining members

#### Scenario: Duplicate entry
- **WHEN** `CricketScore` appears under `repos` and in a group
- **THEN** the run fails naming `CricketScore` and writes nothing

### Requirement: Generated diagram region
The generator SHALL regenerate `pipeline.svg` and the README's `diagram` region (the diagram image with its alt text, not collapsed) from the diagram in `data/profile.yml`, with or without a token. The region SHALL be empty when no project carries a diagram, and `pipeline.svg` SHALL then be deleted. The same marker and failure rules as the other generated regions SHALL apply.

#### Scenario: Missing diagram marker
- **WHEN** the `diagram` end marker is missing from the README
- **THEN** the run fails naming the marker and writes nothing

#### Scenario: No token
- **WHEN** the generator runs without `PROFILE_TOKEN`
- **THEN** `pipeline.svg` and the `diagram` region are rendered exactly as they would be with a token

### Requirement: Recently shipped line
When `pulse.svg` is rendered and the ledger has non-baseline entries dated within the last 30 IST calendar days, `pulse.svg` SHALL end with a footer line "Recently shipped:" listing at most 3 of them, newest first, each as title, version and short date (e.g. "Expense Tracker v1.26 · 3 Dec"), wrapped to at most 2 lines with "…" past that. The pulse alt text SHALL end with the same line. With no such entries the line SHALL be left out. The README SHALL NOT carry the line as text. The line SHALL pass the leak check.

#### Scenario: Two recent releases
- **WHEN** the ledger has entries for Expense Tracker v1.26 on 3 Dec and FitTrack v0.10 on 28 Nov, and today is 9 Dec IST
- **THEN** `pulse.svg` and its alt text end with "Recently shipped: Expense Tracker v1.26 · 3 Dec, FitTrack v0.10 · 28 Nov"

#### Scenario: Nothing recent
- **WHEN** the newest non-baseline entry is 45 days old
- **THEN** `pulse.svg` has no "Recently shipped" line
