## ADDED Requirements

### Requirement: Search metadata
A site run SHALL write `site/sitemap.xml` listing the absolute URL of the home page and of every case-study page, built from `site.url`. The home page SHALL mark up the owner as a schema.org `Person` with microdata attributes: name, description (the intro), URL, and `sameAs` for each connect link. Pages SHALL stay script-free; the microdata values SHALL pass the site leak check.

#### Scenario: Sitemap
- **WHEN** a site run builds the home page and two case-study pages
- **THEN** `site/sitemap.xml` lists exactly those three absolute URLs

#### Scenario: No script
- **WHEN** the home page is built
- **THEN** it carries the `Person` microdata and contains no `<script>` element

### Requirement: Recently shipped in Now
When the Now section is shown and the version ledger has non-baseline entries within the last 30 IST calendar days, the Now section SHALL end with the same "Recently shipped" list as the README pulse region. Otherwise the list SHALL be left out.

#### Scenario: Recent release
- **WHEN** the README pulse region shows a "Recently shipped" line
- **THEN** the site's Now section shows the same entries in the same order

### Requirement: Version timeline on private case studies
A private project's case-study page SHALL list that project's non-baseline ledger entries, newest first, at most 10, each with version and date, under a "Releases" heading, when the run has a token and there is at least one entry. Otherwise the list SHALL be left out. The list SHALL be left off the printout.

#### Scenario: Project with releases
- **WHEN** SwingTrade AI has ledger entries for v0.57 and v0.58
- **THEN** its case-study page shows a Releases list with v0.58 first, then v0.57

#### Scenario: No releases yet
- **WHEN** a private project has only its baseline entry
- **THEN** its case-study page has no Releases list

## MODIFIED Requirements

### Requirement: Print as a one-page CV
Printing the home page SHALL produce a résumé layout: dark text on a white background regardless of theme, showing the name, intro, connect links with their addresses written out, featured work, stack and a compact project list, and hiding the chart, the Now section and on-screen navigation. The printout SHALL fit one A4 page and one US Letter page; this is checked automatically on every site render in CI and on every pull request (see `render-verification`), not by hand.

#### Scenario: Print preview
- **WHEN** the home page is printed from a browser in dark mode
- **THEN** the printout is dark text on white, shows the contact addresses and featured work, and contains no chart or Now section

#### Scenario: Links on paper
- **WHEN** the home page is printed
- **THEN** each connect link shows its address as text, so the paper copy is usable without clicking
