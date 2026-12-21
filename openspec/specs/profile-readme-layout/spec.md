# profile-readme-layout Specification

## Purpose

Defines the structure of the GitHub profile README: section order, a cards-only page with every fact rendered as an image, which projects are featured, and the trimmed tech stack, so the page reads well on a 10-second skim.

## Requirements

### Requirement: Fixed section order
The README SHALL consist only of generated regions, in this order: hero, featured, pulse, diagram, projects, stack, activity, connect. It MUST NOT contain headings, labels, lists, tables, `<details>` elements or hand-written text; every visible element SHALL be an image from `assets/`, optionally wrapped in a link, plus the `all-projects` anchor.

#### Scenario: Visitor skims the profile
- **WHEN** a visitor opens the profile page
- **THEN** they see, in order, the hero card, the featured cards, the pulse strip, the pipeline diagram (when one is defined), the All projects cards, the stack card, the Activity cards and the Connect buttons, with no text between them

#### Scenario: No stray text
- **WHEN** the README is stripped of HTML comments, the anchor and every `<p>`, `<a>` and `<img>` tag
- **THEN** only whitespace remains

### Requirement: Four featured project cards
The Featured section SHALL show exactly 4 project cards: 2 public projects in the top row and 2 private projects in the bottom row. Forked repositories MUST NOT be featured.

#### Scenario: Initial featured set
- **WHEN** the phase 1 README is published
- **THEN** the public cards are `movie-app-v2` and `movie-dash-v2`, and the private cards are SwingTrade AI and Expense Tracker

#### Scenario: Forks excluded
- **WHEN** a forked repository (e.g. `conjecscore`, `quant_backtesting`) is the most recently pushed public repo
- **THEN** it does not appear as a featured card

### Requirement: Card link targets
A public project card SHALL link to its GitHub repository. A public group card SHALL link to the owner's repositories tab. A private project card and the private projects card MUST NOT link to any repository; a featured private card SHALL link to the All projects anchor on the same page.

#### Scenario: Visitor clicks a private card
- **WHEN** a visitor clicks a featured private project card
- **THEN** the page scrolls to the All projects cards instead of opening a 404 repository page

#### Scenario: Visitor clicks a public card
- **WHEN** a visitor clicks a public project card, featured or in All projects
- **THEN** the corresponding public GitHub repository opens

### Requirement: Trimmed stack of 20 tools
The Stack section SHALL show exactly 20 tools in 4 groups: BUILD (Python, TypeScript, React, Vite, Ant Design, Django, Node.js), DATA & ML (PostgreSQL, Redis, Celery, Pandas, scikit-learn, LightGBM, PyTorch), VISION (YOLO11, OpenCV, Raspberry Pi), and SHIP (Docker, GitHub Actions, Playwright).

#### Scenario: Dropped tools absent
- **WHEN** the Stack section renders
- **THEN** none of the dropped tools (e.g. Java, PHP, Bootstrap, MySQL, Streamlit, Canva) appear in it

### Requirement: No fragile third-party image hosts
The README MUST NOT load images from capsule-render, readme-typing-svg, github-readme-stats, streak-stats, shields.io, or any other third-party host. Every image, including the Connect buttons, SHALL come from `assets/`.

#### Scenario: External image audit
- **WHEN** all `<img src>` URLs and markdown image URLs in the README are listed
- **THEN** every URL is a relative path into `assets/`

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

### Requirement: Connect buttons match the cards
The Connect section SHALL show one button per link in the flat dark card style, each linking to its profile URL and each with alt text naming the network.

#### Scenario: Visitor clicks a button
- **WHEN** a visitor clicks the LinkedIn button
- **THEN** the LinkedIn profile opens

#### Scenario: Theme check
- **WHEN** the Connect section is viewed in GitHub's light and dark themes
- **THEN** each button appears as a dark panel with text contrast of at least 4.5:1

#### Scenario: Accent stays on palette
- **WHEN** a `connect` entry in `data/profile.yml` uses Amber or a colour outside Blue, Leaf, Violet and Cyan
- **THEN** the run fails naming the entry and writes nothing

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
