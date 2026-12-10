## ADDED Requirements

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
When the pulse region is rendered and the ledger has non-baseline entries dated within the last 30 IST calendar days, the pulse region SHALL end with one text line "Recently shipped:" listing at most 3 of them, newest first, each as title, version and short date (e.g. "Expense Tracker v1.26 · 3 Dec"). With no such entries the line SHALL be left out. The line SHALL pass the README leak check.

#### Scenario: Two recent releases
- **WHEN** the ledger has entries for Expense Tracker v1.26 on 3 Dec and FitTrack v0.10 on 28 Nov, and today is 9 Dec IST
- **THEN** the pulse region ends with "Recently shipped: Expense Tracker v1.26 · 3 Dec, FitTrack v0.10 · 28 Nov"

#### Scenario: Nothing recent
- **WHEN** the newest non-baseline entry is 45 days old
- **THEN** the pulse region has no "Recently shipped" line
