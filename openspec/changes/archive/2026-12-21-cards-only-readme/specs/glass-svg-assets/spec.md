## MODIFIED Requirements

### Requirement: Required asset set
The repository SHALL contain these assets: `hero.svg`, one card per featured project, `pulse.svg` (token runs with card repos), `pipeline.svg` (when a diagram is defined), `projects-private.svg`, one `repo-<n>.svg` per public All projects row, `stack.svg`, `stats.svg`, `langs.svg`, and one `connect-*.svg` button per entry in the `connect` list.

#### Scenario: README references resolve
- **WHEN** every relative `assets/` path in the README is checked
- **THEN** each one points to an existing file

#### Scenario: No orphan repo cards
- **WHEN** `assets/` is listed after a render
- **THEN** every `repo-<n>.svg` in it is referenced by the README

### Requirement: Private pulse strip
`pulse.svg` SHALL be a static flat dark card with one row per private project whose card names a repository (`card.repo_id`), ordered by most recent push first. Each row SHALL show the project title, its version label and a relative age of its last push ("active today", "active 3d ago", "active 2w ago", "active 4mo ago"). A recency dot SHALL show freshness: Leaf when the last push is at most 7 days old, Cyan when at most 30 days, muted text colour otherwise. When there are recent releases, a footer line "Recently shipped: …" SHALL follow the rows, separated by a hairline. The card SHALL carry the amber private edge. It MUST NOT contain any repository name, URL, commit count or other repository content.

#### Scenario: Fresh and stale projects
- **WHEN** SwingTrade AI was last pushed 2 days ago and FitTrack 45 days ago
- **THEN** SwingTrade AI is listed first with a Leaf dot and "active 2d ago", and FitTrack shows a muted dot and "active 6w ago"

#### Scenario: No repo name in the strip
- **WHEN** `pulse.svg` is inspected
- **THEN** it contains project titles, versions, ages and release dates only, and no `owner/name` value

## ADDED Requirements

### Requirement: Hero about band
`hero.svg` SHALL keep the name, intro and contribution chart in its upper part and add, below a hairline, one row per shown about row: a sentence-case label in an accent colour (never Amber or Violet text) and the row copy in body text colour. The card height SHALL grow with the rows, and motion SHALL stay limited to the chart.

#### Scenario: Three rows
- **WHEN** Background, Now building and Off the clock are all present
- **THEN** the hero shows the three labelled rows under the chart, every text colour at 4.5:1 or more on the surface

### Requirement: Private projects card
`projects-private.svg` SHALL be a full-width static flat dark card with the amber private edge, a header "All projects" with the "N private · M public" counts, and one row per private project: title in body text, version in mono muted text, collaborator as "w/ @handle", stack right-aligned in muted text, and the summary on a second muted line. A row whose title, version, collaborator and stack would overlap SHALL fail the run.

#### Scenario: Eight projects
- **WHEN** 8 private projects are defined
- **THEN** the card shows 8 two-line rows in file order under the header

### Requirement: Public repo cards
Each `repo-<n>.svg` SHALL be a static flat dark card in the public style (no Amber) with a "Public repo" badge (or "Public · N repos" for a group), the stars (repo) or nothing (group) in the corner, a title, a muted description of at most 2 lines, then stack pills; a group card SHALL add a muted line of member names. All repo cards SHALL share one height, so cards side by side line up.

#### Scenario: Group card
- **WHEN** the Early ML coursework group renders
- **THEN** its card shows "Public · 5 repos", the title, the description, the 5 member names and the stack pills

### Requirement: Stack card header
`stack.svg` SHALL start with a "Tech stack" header row above its group rows, since the README has no heading for it.

#### Scenario: Stack without README heading
- **WHEN** the stack card is viewed on its own
- **THEN** it reads "Tech stack" at the top
