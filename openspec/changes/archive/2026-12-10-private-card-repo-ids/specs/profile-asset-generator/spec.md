## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Scheduled and push-triggered regeneration
A GitHub Actions workflow SHALL regenerate the assets daily and on any push that changes `data/profile.yml` or the asset templates. It SHALL also be manually runnable. In addition, it SHALL poll hourly between 06:17 and 23:17 IST and regenerate only when a repository's last push time has changed since the last successful render. The polled set SHALL be the owner's public repositories, except hidden ones and the profile repository itself, and the private repositories named by `projects.private[].card.repo_id`, and no other private repository. The first poll of each IST calendar day SHALL regenerate, so relative ages stay current. The daily, push and manual runs SHALL regenerate regardless of the poll result.

#### Scenario: Daily refresh
- **WHEN** the daily schedule fires
- **THEN** the workflow runs and refreshes stars, stats, and featured selection

#### Scenario: Push to a watched repo during the day
- **WHEN** a private card repository or a public repository is pushed at 14:05 IST
- **THEN** the 14:17 IST poll detects the change and regenerates the assets

#### Scenario: Nothing pushed since the last render
- **WHEN** an hourly poll fires and no polled repository has a newer push time than at the last successful render
- **THEN** the run ends without rendering or committing

#### Scenario: Asset commit does not re-trigger
- **WHEN** a render commits refreshed assets to the profile repository and nothing else is pushed
- **THEN** the next poll in the same IST day ends without rendering

#### Scenario: New day
- **WHEN** the first poll of an IST calendar day fires
- **THEN** it regenerates the assets even if no repository was pushed

#### Scenario: Night hours
- **WHEN** a watched repository is pushed at 23:40 IST
- **THEN** no poll runs before 06:17 IST, and the 06:17 IST poll regenerates the assets

#### Scenario: Failed render is retried
- **WHEN** a poll detects a change but the render fails
- **THEN** the next poll detects the same change and renders again

#### Scenario: Missing poll state
- **WHEN** no saved fingerprint from a previous render is available
- **THEN** the poll treats it as changed and regenerates the assets

### Requirement: Private repo names never written to the README
Generated README content and `pulse.svg` MUST NOT contain the `owner/name` of any private card repository, as resolved from its `repo_id` on runs with a token. The generator SHALL check the rendered README and the rendered pulse strip for these values before writing and fail if any is found.

#### Scenario: Leak check
- **WHEN** a private project's copy contains its own `owner/name` repository value
- **THEN** the run fails without writing, and the error does not print the repository value

#### Scenario: Leak check on the pulse strip
- **WHEN** a private project's title contains its own `owner/name` repository value
- **THEN** the run fails before writing `pulse.svg`, and the error does not print the repository value
