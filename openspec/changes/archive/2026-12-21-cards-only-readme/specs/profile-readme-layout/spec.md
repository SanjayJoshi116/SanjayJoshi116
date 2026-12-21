## MODIFIED Requirements

### Requirement: Fixed section order
The README SHALL consist only of generated regions, in this order: hero, featured, pulse, diagram, projects, stack, activity, connect. It MUST NOT contain headings, labels, lists, tables, `<details>` elements or hand-written text; every visible element SHALL be an image from `assets/`, optionally wrapped in a link, plus the `all-projects` anchor.

#### Scenario: Visitor skims the profile
- **WHEN** a visitor opens the profile page
- **THEN** they see, in order, the hero card, the featured cards, the pulse strip, the pipeline diagram (when one is defined), the All projects cards, the stack card, the Activity cards and the Connect buttons, with no text between them

#### Scenario: No stray text
- **WHEN** the README is stripped of HTML comments, the anchor and every `<p>`, `<a>` and `<img>` tag
- **THEN** only whitespace remains

### Requirement: Card link targets
A public project card SHALL link to its GitHub repository. A public group card SHALL link to the owner's repositories tab. A private project card and the private projects card MUST NOT link to any repository; a featured private card SHALL link to the All projects anchor on the same page.

#### Scenario: Visitor clicks a private card
- **WHEN** a visitor clicks a featured private project card
- **THEN** the page scrolls to the All projects cards instead of opening a 404 repository page

#### Scenario: Visitor clicks a public card
- **WHEN** a visitor clicks a public project card, featured or in All projects
- **THEN** the corresponding public GitHub repository opens

### Requirement: Accurate All projects counts
The private projects card SHALL show the number of private projects it lists and the number of public repositories shown as All projects cards, and the numbers MUST equal the entries actually shown, counting each member of a public group as one repository.

#### Scenario: Count matches cards
- **WHEN** a visitor reads the private projects card header
- **THEN** the private count equals its rows and the public count equals the repo cards plus every group card's members

#### Scenario: Forks and profile repo not counted
- **WHEN** the owner has forked public repositories and the profile repository
- **THEN** none of them get a card or are counted

### Requirement: Alt text matches the images
Every README image SHALL have alt text that states what the image shows. The hero alt text SHALL state the name, the intro, each band row with its label, the yearly contribution total and the weekly peak.

#### Scenario: Screen reader on the hero
- **WHEN** a screen reader announces the hero image
- **THEN** it reads the name, the intro, the Background, Now building and Off the clock rows that are shown, the yearly contribution total and the weekly peak

#### Scenario: Screen reader on All projects
- **WHEN** a screen reader reaches the private projects card
- **THEN** it reads every private project's title, version, summary and stack in card order

### Requirement: Weak repos hidden from the public table
Repositories listed under `hide` in `data/profile.yml` SHALL NOT get an All projects card. Initially `ImageResize` and `Extra-Curricular-Activity-Management` are hidden.

#### Scenario: Initial hidden set
- **WHEN** a visitor views the All projects cards
- **THEN** neither `ImageResize` nor `Extra-Curricular-Activity-Management` has a card

### Requirement: Pulse strip under the private cards
The pulse strip SHALL appear directly after the featured cards, at full width, without a link. "Recently shipped" SHALL be drawn inside the strip, never as README text.

#### Scenario: Visitor skims Featured
- **WHEN** a visitor reaches the featured cards
- **THEN** they see the public cards, the private cards, then the pulse strip, in that order

### Requirement: Grouped repos shown as one row
Each public repo group SHALL appear as one All projects card, after the individual repo cards. The card SHALL show the group title, its member count, its stack, its one-line description and every member repository's name. Initially the group "Early ML coursework" holds StartupSuccessPrediction, HousePricePrediction, CricketScore, CustomerSegmentation and MachineLearningPrograms.

#### Scenario: Initial group
- **WHEN** a visitor views the All projects cards
- **THEN** there are 5 public cards (ContribFinder, movie-app-v2, movie-dash-v2, tv-dash, Early ML coursework), and the last names all 5 notebook repos

#### Scenario: Member still reachable
- **WHEN** a visitor clicks the Early ML coursework card
- **THEN** the owner's repositories tab opens, where `CricketScore` is listed

## REMOVED Requirements

### Requirement: About stays as text
**Reason**: The owner wants no hand-written text in the README; About copy goes stale.
**Migration**: Background and hobbies move to `about.background` / `about.off_clock` in `data/profile.yml` and render as hero rows; "Now building" is generated from the featured projects.

### Requirement: Employer is linked
**Reason**: The hero is one image with one link (the GitHub profile); an inline employer link can't exist in an image.
**Migration**: The employer is named in the intro or `about.background`; the site keeps any links.

### Requirement: Collapsed All projects section
**Reason**: Replaced by All projects cards; a collapsed text list is text.
**Migration**: See "Grouped repos shown as one row" and the All projects cards requirement in `profile-asset-generator`.

### Requirement: Collapsed system diagram
**Reason**: A `<details>` summary is text; the diagram card draws its own "How <title> works" title.
**Migration**: The `diagram` region is the `pipeline.svg` image, always visible.
