# render-verification Specification

## Purpose

Checks the renderer's safety and layout rules automatically, offline and on every branch, so leaks, broken data and a CV that no longer fits one page are caught before they reach `main`.

## Requirements

### Requirement: Offline replay render
The generator SHALL support a replay run that reads GitHub API responses from a fixture folder instead of the network, reads a data file given on the command line instead of `data/profile.yml`, and writes every output under a given output folder instead of the repository. A replay run MUST NOT make any network request, and a request with no matching fixture SHALL fail the run naming the missing fixture. The all-or-nothing, leak and overflow rules SHALL apply exactly as in a live run.

#### Scenario: Replay render
- **WHEN** the generator runs in replay mode with the repository's test fixtures and an empty output folder
- **THEN** it writes the README, assets and site under that folder, and nothing in the repository changes

#### Scenario: Missing fixture
- **WHEN** a replay run makes a request that has no saved response
- **THEN** the run fails naming the request and writes nothing

#### Scenario: No network
- **WHEN** a replay run is made with networking unavailable
- **THEN** it succeeds exactly as with networking available

### Requirement: Leak-invariant tests
The test suite SHALL plant a fake private repository name, as `owner/name` and as a bare name, in each field that reaches an output (private project title, card summary, tags, All projects copy, diagram stage title and detail, case-study problem, approach, outcome and slug, version label, public group about) and SHALL assert that each replay render fails without writing and without printing the name.

#### Scenario: Name planted in a case-study slug
- **WHEN** a test sets a private project's case slug to its own fake repository name and renders with `--site`
- **THEN** the render fails, the output folder stays empty, and the error output does not contain the name

#### Scenario: Clean fixture
- **WHEN** the suite renders the unmodified fixture
- **THEN** the render succeeds, as a control for every planted-name case

### Requirement: Branch check
The workflow SHALL run the test suite and a replay site render with the print-fit check on every pull request, without any repository secret. A failing test or check SHALL fail the pull request's check.

#### Scenario: Broken data file in a pull request
- **WHEN** a pull request changes the fixture or renderer so that a render fails
- **THEN** the pull request's check fails

#### Scenario: No secrets
- **WHEN** the branch check runs on a pull request
- **THEN** it uses no repository secret and makes no GitHub API call

### Requirement: Print fits one page
Every site render in CI and every branch check SHALL print the home page with a headless browser on A4 and on US Letter paper and SHALL fail if either printout is not exactly one page. A failed check on a live render SHALL stop the commit and the deploy.

#### Scenario: Printout grows to two pages
- **WHEN** a new featured project makes the printed home page two pages on US Letter
- **THEN** the check fails naming the paper size, nothing is committed and the site is not deployed

#### Scenario: Printout fits
- **WHEN** the printed home page is one page on both sizes
- **THEN** the check passes and the render continues
