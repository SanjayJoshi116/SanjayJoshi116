## MODIFIED Requirements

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
