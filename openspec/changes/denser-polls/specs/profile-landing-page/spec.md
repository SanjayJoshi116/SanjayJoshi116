## MODIFIED Requirements

### Requirement: Deploy on render, from main only
The render workflow SHALL run the generator with `--site` whenever it renders. On `main`, after a successful render, it SHALL publish `site/` to GitHub Pages. It SHALL NOT deploy when the change gate skips the render or when the render fails, leaving the last published site in place. The poll's saved push fingerprint SHALL change only after the deploy succeeds (on `main`) or the render succeeds (elsewhere), so a failed deploy is retried by the next poll. On any other branch it SHALL NOT deploy; it SHALL upload `site/` as a workflow artifact for review instead. Pages logs follow the same rule as the rest of the workflow: no private repo names, push times or the token.

#### Scenario: Unchanged poll
- **WHEN** a poll finds the push fingerprint unchanged
- **THEN** nothing is rendered and nothing is deployed

#### Scenario: Render on main
- **WHEN** a render on `main` succeeds
- **THEN** the new `site/` is published to `site.url`

#### Scenario: Branch review run
- **WHEN** the workflow is dispatched on a branch other than `main`
- **THEN** `site/` is uploaded as a workflow artifact and the published site is unchanged

#### Scenario: Failed render
- **WHEN** a render on `main` fails
- **THEN** no deploy runs and the published site stays as it was

#### Scenario: Failed deploy
- **WHEN** a render on `main` succeeds but the Pages deploy fails
- **THEN** the saved push fingerprint stays as it was, so the next poll renders and deploys again
