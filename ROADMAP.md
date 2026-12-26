# Roadmap

This file records what the project is for, what exists, what gets built next, and what has been set aside. Read it before starting work. Update it when a step is finished or a decision changes.

## What this is

Hiring teams write job descriptions as wishlists: every technology anyone could think of, often with more years of experience than the technology has existed. Applicants use AI to write resumes that mirror the wishlist. Screening systems then match strings from one against the other. Every resume looks too good to be true, and the people who can do the job are filtered out for spelling a tool differently.

This project replaces that exchange with one closed loop:

- An organization describes the problem it needs solved, and the system turns that into a typed requirement.
- An applicant holds sealed evidence of work they have done, and can apply only to openings their evidence matches.

**Who it is for.** People who do the work and do not have the network. Roles filled through relationships, and most work that is not code, are out of scope.

**The bar.** Beat a keyword-matching applicant tracking system. The system covers the automated screen only. Whether a person is telling the truth about their work is settled in a normal interview, as it is today.

## Where things stand

The evidence engine is built and tested. Nothing on the organization side exists yet.

| Area | State |
|---|---|
| Ingestion: pull-request and direct-push units, session-log parsing, attribution of session turns to units, dated price table | Built |
| Durability: 14 and 21 day rework, net new duplication, fix and revert cascades, amortized cost | Built |
| Ownership: import-bound technology fingerprints, structural versus small config changes, degree of authorship, active quarters, shipping signals | Built |
| Sealing: salted Merkle tree, selectively disclosable credential per month, hash chain between months, Bitcoin timestamps, offline verifier | Built |
| Delivery: read-only tool server with typed outputs, input sanitizer, leak check | Built |
| Commit signing with a device key registered to the forge account | On for this repository |
| Common language: technology families and kinds of problem | Not built |
| Organization side: typed requirement, wishlist report, signing | Not built |
| Credits, intake, review | Not built |
| Demo data: mock organization and applicants | Not built (a small test fixture exists) |

Known limits of what is built: only Claude Code logs are parsed; clone detection finds exact clones only; signals that depend on CODEOWNERS or signed policy are reported as absent; evidence exists only for work that lands in a repository, and only while the person still has access to it.

## The demo, step by step

The proof of concept is this loop, run end to end on demo data. It is not a tool for applying anywhere real.

**Organization side**

1. An organization takes part. Its repositories are analyzed and its people's work is sealed.
2. A hiring team pastes a job posting, or describes the problem in its own words.
3. The system reads the posting and reports back: the listed technologies grouped into families, any impossible asks (more years than a technology has existed), and the kinds of problem the list appears to describe. It shows what the resulting requirement will and will not look for.
4. The team sets its levers, confirms, and signs the typed requirement. It is timestamped, so the criteria cannot change after seeing who applied.

**Applicant side**

5. Sealed evidence of a kind of work mints credits of that kind.
6. The applicant sees which openings those credits can be spent on. For the others, the applicant sees which kind of evidence is missing.
7. The applicant spends a credit: a signed statement naming the opening, with only the disclosures the opening asks for.

**Back at the organization**

8. Intake verifies the evidence, the account and device behind it, and that the credit has not been spent before. This is the gate.
9. Review sorts and explains the applications by the levers the team set. A person chooses whom to interview.

The same applicants are also run through a plain keyword matcher against the original posting, so the difference is visible.

## Decisions

### Scope

- **One closed loop with both sides.** The credential is not meant to be useful on its own. It matters only inside the system.
- **The automated screen only.** Deeper checking belongs to the interview.
- **No education and no job titles.** The same title means different jobs at different companies. What someone built, owned and shipped describes the role they fit.
- **Work that is not code is out of scope.**
- **AI session logs are optional.** Durability and ownership come from git alone. Cost and working style appear when logs exist.

### Trust

- **Organizations take part on both ends.** A company that hires through the system also lets it verify the work done in its own repositories. That is the incentive the design bets on: better applicants in exchange for vouching for your own people's records.
- **For the proof of concept, one organization is assumed to take part.** That run happens on the machine that holds the private repositories, and nothing from it is published.
- **Results from private repositories do not leave that machine** unless the organization that owns them takes part. Public demo data is synthetic.
- **Identity is a forge account plus its known devices.** No identity verification service. A device is identified by its SSH key, which the forge publishes for the account. Commit author names and addresses are unsigned text and identify nothing. Linking several accounts to one person, and recovering a lost key through the forge account, come later.

### Evidence and levers

- **Figures describe a working style. They are not a score.** There is no right answer between a hands-on engineer and one who delegates heavily and invests in context and tooling. The record shows where someone sits, and the organization chooses what it is looking for.
- **Solo work counts.** Building something alone to earn credits for a kind of role is legitimate, and is the route in for someone changing fields. Collaboration is reported as metadata. An organization that wants evidence of working with AI inside a team, which is where careless generation shows, can require it.
- **Reference ranges come from public open-source repositories.** A lever needs a scale: what low, typical and high look like for each figure. Anyone can reproduce them.
- **Location is a signed claim**, typed and never free text, disclosed per application.

### Organization side

- **Start from the problem.** The system translates what a hiring team says it wants into a requirement matched against evidence of people working on that kind of problem, so that "we need dashboards" does not become "hire a data scientist".
- **The first kinds of work covered are derived from code**, not from a list of job titles: whatever the first participating workspace contains.
- **Levers are set by the organization** when it signs the requirement. Each is marked required or preferred. A required lever can exclude an application; a preferred one only changes the order. Both are known before anyone applies.

### Credits

- **Applications are paid for with credits, not money.** A credit is bound to its holder, cannot be transferred or bought, and expires.
- **Credits are earned by kind of work.** Sealed evidence of a kind of work mints credits of that kind, and they can be spent only on openings that ask for it.
- **A credit does two jobs.** It verifies the applicant's account, and it proves that their evidence maps to the opening. Spending one is the proof of a match.
- **The gate is the only automatic rejection** apart from required levers: without matching verified evidence there is nothing to spend.

## Build order

Each step names the existing code it builds on. The next piece of work is the first unfinished step.

0. **Private-term scan as a command and git hook.** Small. It guards this public repository, and should not depend on anyone remembering to run it. Reuses `leak_terms` and `leak_check` in `src/powr/deliver/publish.py`. Match short terms on word boundaries; today they also match inside ordinary words.
1. **Common language.** Give each technology a family and the kinds of problem it is used to solve, in `rules/default.toml` and for the config technologies recognised in `src/powr/ownership/fingerprint.py`. Closely related technologies (React and Preact, for example) share a family, so a requirement for one accepts evidence of another at a stated distance. Add a coverage report that lists technologies found in a workspace with no tags. Add a table of technology first-release dates, with sources, for the impossible-ask check.
2. **Evidence by kind of work in the sealed record.** Per-unit technology tags exist in the `unit_tech` table (`src/powr/ownership/doa.py`) but are not in the sealed unit records (`build_unit_records` in `src/powr/durability/metrics.py`). Add them from the next sealed month on. Sealed months are never rewritten, so earlier months mint credits from the technology summary each credential already carries.
3. **Lever data.** Collaboration context: number of other contributors, share of units reviewed or merged by someone else, organization-owned or personal. This starts from the unit and commit tables built in `src/powr/ingest/git_index.py`, with review and merge data from the forge. Working-style signals where logs exist, from `src/powr/ingest/sessions.py`: human turns per unit, share of work delegated, corrections, time from first turn to merge. Investment in context from git: changes to agent instructions, skills and tool configuration.
4. **Mock organization and applicants.** Grow the generator in `tests/fixtures/make_fixture_repo.py` into a demo builder: one team repository, some personal repositories, several applicants with different profiles, and dates chosen for the demo. The content is invented and covers data pipelines, data models, infrastructure, API services, web frontend and agent tooling. Sealed with the simulated clock that `seal(..., now=, stamp=False)` in `src/powr/seal/epoch.py` already supports, and marked as demo data.
5. **Organization side.** The typed requirement: kinds of problem, families with accepted distance, kind of change (new or maintaining, structural or small), ownership level, levers, logistics. A command that drafts one from a posting or a description, the wishlist report, and signing. Deterministic first. Drafting with a model is an optional later step, and posting text is treated as untrusted input throughout.
6. **Credits.** Minting by kind of work, the signed spend, a countersignature from a device key checked against the account's published keys, and a local list of spent credits. Signing reuses `src/powr/seal/keys.py` and `src/powr/seal/sdjwt.py`.
7. **Intake and review.** Reuses `verify_bundle` in `src/powr/verify/verifier.py` and `present` in `src/powr/seal/epoch.py`. Adds the gate, the review by levers with typed reasons, and the keyword-matcher baseline.
8. **Live run on a real private profile**, on the machine that holds it. Nothing is published.
9. **Reference ranges** from a fixed set of public repositories.
10. **Demo interface.** How the loop is shown is decided after it works.

## Parked

Set aside because it is not on the path to the demo. Each can be picked up later.

- **Public profile site and `did:web` hosting.** The credential is no longer meant to stand alone. The site builder and its leak check remain.
- **Ethereum timestamp on chain, and mainnet.** The off-chain attestation chain is signed and verifies; putting it on chain needs a funded wallet and adds nothing to the demo.
- **Revocation list.** Needed before real use, not for a demo.
- **zkTLS proof** of what the forge reports. Attaching a proof works; generating and verifying one does not.
- **Pull-request maturity metric.**
- **Key rotation and recovery.** Later, through the forge account.
- **A GitHub App that an organization installs**, which is how a real organization would take part: it lets the analyzer run on the organization's repositories and lets the organization post openings.
- **A shared list of spent credits, and its privacy.** A real deployment needs every receiver to see spent credits without revealing where anyone applied. Two established approaches: single-use anonymous tokens from an issuer (Privacy Pass, RFC 9576 to 9578), and rate-limiting nullifiers.
- **A response deadline for organizations**, with the credit returned if no decision arrives. A proposal to make the commitment run both ways.
- **Logs from other coding assistants.**
- **Inference receipts signed in a trusted environment**, so cost figures do not rest on local log files.
- **Red-team run against a live screening model.** The tests prove that a history with planted instructions produces the same outputs as a clean one. This becomes relevant again when a model drafts requirements.
- **Automatic monthly sealing.** Sealing is run by hand for now (see below).

## Open questions

- How many credits does a piece of evidence mint, and when do they expire?
- What is the least evidence that counts as a kind of work?
- Which levers exist? Candidates: collaboration, working style, durability, ownership level, kind of change, recency, shipping, logistics.
- What stops a participating organization from inflating its own people's records?
- What does a person keep when they leave a participating organization?
- What does an applicant see of a review?
- Who maintains the families and kinds of problem, and how are disputes settled?
- Should a signed requirement carry a compensation range, so a mismatch between what is asked and what is offered is visible before anyone applies?
- Charging applicants is restricted in a number of places, and automated screening is regulated. What does a real deployment need beyond never selling credits and keeping a record that can be audited?

## Sealing reminder

A month closes 22 days after it ends, so that every 21-day window in it is complete. It is flagged as sealed late if it is sealed more than 14 days after closing. `powr seal` seals every closed month that is not yet sealed. Evidence can only be produced while access to the repository remains, so a record that is not sealed before access ends is lost.
