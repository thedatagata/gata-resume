# Roadmap

This file records what the project is for, what exists, what gets built next, and what has been set aside. Read it before starting work. Update it when a step is finished or a decision changes.

## What this is

Hiring teams write job descriptions as wishlists: every technology anyone could think of, often with more years of experience than the technology has existed. Applicants use AI to write resumes that mirror the wishlist. Screening systems then match strings from one against the other. Every resume looks too good to be true, and the people who can do the job are filtered out for spelling a tool differently.

This project replaces that exchange with one closed loop:

- An organization describes the problem it needs solved, and the system turns that into a typed requirement.
- An applicant holds sealed evidence of work they have done, and can apply only to openings their evidence matches.

**Who it is for.** People who do the work and do not have the network. Roles filled through relationships, and most work that is not code, are out of scope.

**Who it starts with.** Independent and fractional engineers, and engineers who are building companies. They are often on both sides at once: looking for work and looking for people. An opening can be a scoped piece of work or a full-time role. Scoped work comes first, because it is easier to describe as a problem and comes up more often.

**The bar.** Beat a keyword-matching applicant tracking system. The system covers the automated screen only. Whether a person is telling the truth about their work is settled in a normal interview, as it is today.

## Where things stand

The evidence engine is built and tested. Confirmation by an organization, and everything on the organization side, does not exist yet.

| Area | State |
|---|---|
| Ingestion: pull-request and direct-push units, session-log parsing, attribution of session turns to units, dated price table | Built |
| Durability: 14 and 21 day rework, net new duplication, fix and revert cascades, amortized cost | Built |
| Ownership: import-bound technology fingerprints, structural versus small config changes, degree of authorship, active quarters, shipping signals | Built |
| Sealing: salted Merkle tree, selectively disclosable credential per month, hash chain between months, Bitcoin timestamps, offline verifier | Built |
| Delivery: read-only tool server with typed outputs, input sanitizer, leak check | Built |
| Commit signing with a device key registered to the forge account | On for this repository |
| Confirmation: recompute check, confirmation signed by an organization, GitHub App | Not built |
| Common language: technology families and kinds of problem | Not built |
| Organization side: typed requirement, wishlist report, signing | Not built |
| Credits, application slots, intake, review, answers | Not built |
| Explain your work: questions drawn from the applicant's own history | Not built |
| Blind matching | Not built |
| Demo data: mock organization and applicants | Not built (a small test fixture exists) |

Known limits of what is built: only Claude Code logs are parsed; clone detection finds exact clones only; signals that depend on CODEOWNERS or signed policy are reported as absent; evidence exists only for work that lands in a repository, and only while the person still has access to it; the set of repositories a record covers is fixed when the record starts; and no command yet re-runs the analyzer against someone else's record and compares the two.

## How it spreads

Hiring happens too rarely to spread a tool. Finishing a piece of work happens often, so the request to confirm it is what carries the system from one organization to the next.

1. An engineer finishes work and asks the client or team to confirm it.
2. The organization installs a GitHub App on the repositories it chooses. The system finds that engineer's contributions there and recomputes the figures.
3. Someone at the organization signs. The engineer keeps the confirmation, including after leaving.
4. The organization is now set up. It can describe a problem and post an opening.
5. Answering the people who apply earns its own people the right to apply elsewhere.

The second way in is the posting checker, for someone who joins on evidence alone. They paste a posting found anywhere and see its impossible asks, the problem it appears to describe, and which of their evidence matches. A posting checked this way is never listed as an opening unless the organization behind it claims it.

## The demo, step by step

The proof of concept is this loop, run end to end on demo data. It is not a tool for applying anywhere real.

**Organization side**

1. An engineer asks an organization to confirm their work. The organization's repositories are analyzed, the figures are recomputed, and someone other than the engineer signs the result.
2. The organization, now set up, pastes a job posting or describes the problem in its own words.
3. The system reads the posting and reports back: the listed technologies grouped into families, any impossible asks (more years than a technology has existed), and the kinds of problem the list appears to describe. It shows what the resulting requirement will and will not look for.
4. The team sets its levers, confirms, and signs the typed requirement. It is timestamped, so the criteria cannot change after seeing who applied.

**Applicant side**

5. Sealed evidence of a kind of work mints credits of that kind, and gives the applicant a few application slots to start with.
6. The applicant sees which openings those credits can be spent on. For the others, the applicant sees which kind of evidence is missing.
7. The applicant spends a credit and a slot: a signed statement naming the opening, with only the disclosures the opening asks for. The applicant can add short explanations of two or three decisions in their own recent work.

**Back at the organization**

8. Intake verifies the evidence, the account and device behind it, and that neither the credit nor the slot has been spent before. This is the gate.
9. Review sorts and explains the applications by the levers the team set. The applicant's explanations go to the interviewer, with suggested follow-up questions. A person chooses whom to interview.
10. Every applicant gets a decision and a reason by the deadline. Answering on time earns the organization's people application slots.

**Between the two**

11. Optionally, someone who wants to apply to more places does a round of blind matching: whether a set of skills fits a problem, with nothing that says whose skills or whose problem. That earns slots too, and tunes the matching.

The same applicants are also run through a plain keyword matcher against the original posting, so the difference is visible.

## Decisions

### Scope

- **One closed loop with both sides.** The credential is not meant to be useful on its own. It matters only inside the system.
- **Evidence is the invite.** Anyone with matching sealed evidence can join. Nobody needs an invitation or an organization, because either rule would rebuild the network advantage this project is meant to remove.
- **The normal route for an applicant is short: seal, explain, apply.** Every extra step loses people, so anything beyond that is optional and only adds more places to apply.
- **The automated screen only.** Deeper checking belongs to the interview.
- **No education and no job titles.** The same title means different jobs at different companies. What someone built, owned and shipped describes the role they fit.
- **Work that is not code is out of scope.**
- **AI session logs are optional.** Durability and ownership come from git alone. Cost and working style appear when logs exist.

### Trust

- **Organizations take part on both ends.** A company that hires through the system also lets it verify the work done in its own repositories. That is the incentive the design bets on: better applicants in exchange for vouching for your own people's records.
- **An organization confirms facts, not opinions.** A confirmation says that this account merged this work here, and that the figures recompute. It is not a reference and does not say whether the work was good.
- **Nobody confirms themselves.** A confirmation names the role of the person who signed it. If the signer and the engineer are the same account, it is marked self-confirmed and counts as solo work.
- **A confirmation belongs to the engineer.** It stays valid after they leave the organization.
- **AI cost figures are always self-reported.** They come from the engineer's own logs, so an organization has nothing to check them against.
- **One record per client.** An application can present several records. A confirmation request to one client never reveals another.
- **For the proof of concept, one organization is assumed to take part.** That run happens on the machine that holds the private repositories, and nothing from it is published.
- **Results from private repositories do not leave that machine** unless the organization that owns them takes part. Public demo data is synthetic.
- **Identity is a forge account plus its known devices.** No identity verification service. A device is identified by its SSH key, which the forge publishes for the account. Commit author names and addresses are unsigned text and identify nothing. Linking several accounts to one person, and recovering a lost key through the forge account, come later.

### Evidence and levers

- **Figures describe a working style. They are not a score.** There is no right answer between a hands-on engineer and one who delegates heavily and invests in context and tooling. The record shows where someone sits, and the organization chooses what it is looking for.
- **Solo work counts.** Building something alone to earn credits for a kind of role is legitimate, and is the route in for someone changing fields. Collaboration is reported as metadata. An organization that wants evidence of working with AI inside a team, which is where careless generation shows, can require it.
- **Reference ranges come from public open-source repositories.** A lever needs a scale: what low, typical and high look like for each figure. Anyone can reproduce them.
- **Location is a signed claim**, typed and never free text, disclosed per application.

### Explain your work

Access to a repository shows that the work landed. It does not show whether the person was steering or approving whatever the AI produced. A few questions about their own history help an interviewer find out.

- **It is not a test.** Explanations are not graded, never disqualify anyone, and earn no slots. The AI that wrote the code could also pass a quiz about it. The check is the interview, where the person has to talk about the same decisions.
- **The questions come from what the analyzer measured**: a change that was reverted, repaired by a later fix, or heavily reworked. For example: "This was reverted six days later. What went wrong?" Only recent work is used, because people forget.
- **Answer once, use many times.** The same explanations can go with every application.
- **The applicant is in control.** They choose which questions to answer and see exactly what is sent, which matters most for private client work.
- **Explanations go to a person, never to the automated review.** They are free text from an applicant, so they are treated as untrusted input.

### Organization side

- **Start from the problem.** The system translates what a hiring team says it wants into a requirement matched against evidence of people working on that kind of problem, so that "we need dashboards" does not become "hire a data scientist".
- **The first kinds of work covered are derived from code**, not from a list of job titles: whatever the first participating workspace contains.
- **Levers are set by the organization** when it signs the requirement. Each is marked required or preferred. A required lever can exclude an application; a preferred one only changes the order. Both are known before anyone applies.

### Credits and slots

An application uses one credit and one slot. They are separate because they mean different things: a credit says the evidence matches, and a slot says the person has taken part.

- **Applications are paid for with credits and participation, not money.** A credit is bound to its holder, cannot be transferred or bought, and expires.
- **Credits are earned by kind of work.** Sealed evidence of a kind of work mints credits of that kind, and they can be spent only on openings that ask for it.
- **A credit does two jobs.** It verifies the applicant's account, and it proves that their evidence maps to the opening. Spending one is the proof of a match.
- **The gate is the only automatic rejection** apart from required levers: without matching verified evidence there is nothing to spend.
- **Everyone who qualifies starts with a few slots.** More are earned by taking part, on either side. Like credits, slots cannot be sold or transferred. They are a counter, not a coin, and need no blockchain.
- **An organization earns slots by answering.** Each applicant gets a decision and a reason by the deadline. Yes and no earn the same, so there is no reward for waving people through. In return the organization gets the review of each applicant's record.

What each side does, and what it earns:

| Side | Action | Who it helps | Slots |
|---|---|---|---|
| Hiring | Post an opening and answer the people who apply | Everyone looking for work | Most |
| Hiring | Install the app and confirm someone's work | That engineer, and whoever hires them | Some |
| Applying | Seal each month on time | Mostly the applicant | One a month at most |
| Applying | Explain your work | The applicant and the interviewer | None; the application is stronger |
| Applying, optional | Share a public record | Reference ranges and blind matching | Once |
| Applying, optional | Blind matching | The matching | Some |

- **The monthly slot is flat.** A month earns it if it holds real work and was sealed on time. Volume earns nothing extra, because paying for volume would pay people to generate commits. A late seal cannot show when the work happened, and is already flagged `sealedRetroactively`.
- **Only the first confirmation between any two accounts earns slots**, so that friends gain nothing by confirming each other repeatedly.
- **A public record is evidence anyone can check without permission.** That is what someone with a portfolio and no opening brings. Sharing it is opt-in.

### Blind matching

The question is always the same: do these skills, taken from contributions, fit this problem?

- **It is optional.** Nobody has to do it to apply.
- **It never touches a live application.** Answers only tune the matching. No organization sees them, and nobody rates another organization's applicants.
- **Nothing identifies anyone.** Only typed skills and kinds of problem are shown: no names, no organizations, no free text, and no combination rare enough to point to a person.
- **Nobody is shown an opening they applied to.** They would be rating their own competition. They are shown the same kind of work instead.
- **Answers are checked** against planted pairs with known answers, and against what organizations later decide. Agreeing with the majority earns nothing extra, because that rewards guessing the crowd.
- **A real decision earns more than a blind answer.** An AI can produce blind answers, and those teach the system little.
- **The first thing tuned is the common language**: how far apart two technologies are, and which kinds of problem they solve. No model has to be trained to start.

## Build order

Each step names the existing code it builds on. The next piece of work is the first unfinished step.

0. **Private-term scan as a command and git hook.** Small. It guards this public repository, and should not depend on anyone remembering to run it. Reuses `leak_terms` and `leak_check` in `src/powr/deliver/publish.py`. Match short terms on word boundaries; today they also match inside ordinary words.
1. **Recompute check.** A command that takes a presented record and a repository, re-runs the analyzer for that one account, and compares the two field by field. It separates what git can show (merged work, lines, rework, clones, cascades) from what only the engineer's logs can (tokens, cost, session overlap). Builds on `verify_bundle` in `src/powr/verify/verifier.py`, the unit disclosures of `present` in `src/powr/seal/epoch.py`, and `build_unit_records` in `src/powr/durability/metrics.py`. The request has to carry the date the original was measured at, because the 14 and 21 day windows depend on it; `analyze(..., observed_at=)` already accepts one.
2. **Confirmation.** The engineer's request, the organization's signature over the recomputed result, and a line in the verifier saying who confirmed, in what role, and whether it was self-confirmed. It is stored beside the seal and names its hash. Sealed months are never rewritten. Signing reuses `src/powr/seal/keys.py` and `src/powr/seal/sdjwt.py`.
3. **GitHub App, first version.** Private, with no server, tried on a test organization. Once it is installed on chosen repositories, the tool uses the app's access to find an engineer's contributions and run steps 1 and 2. Reuses `fetch_prs` and `build_units` in `src/powr/ingest/git_index.py`. Ask for the least access that works, and say plainly that the app can read code.
4. **Common language.** Give each technology a family and the kinds of problem it is used to solve, in `rules/default.toml` and for the config technologies recognised in `src/powr/ownership/fingerprint.py`. Closely related technologies (React and Preact, for example) share a family, so a requirement for one accepts evidence of another at a stated distance. Add a coverage report that lists technologies found in a workspace with no tags. Add a table of technology first-release dates, with sources, for the impossible-ask check.
5. **Evidence by kind of work in the sealed record.** Per-unit technology tags exist in the `unit_tech` table (`src/powr/ownership/doa.py`) but are not in the sealed unit records (`build_unit_records` in `src/powr/durability/metrics.py`). Add them from the next sealed month on. Sealed months are never rewritten, so earlier months mint credits from the technology summary each credential already carries.
6. **Lever data.** Collaboration context: number of other contributors, share of units reviewed or merged by someone else, organization-owned or personal. This starts from the unit and commit tables built in `src/powr/ingest/git_index.py`, with review and merge data from the forge. Working-style signals where logs exist, from `src/powr/ingest/sessions.py`: human turns per unit, share of work delegated, corrections, time from first turn to merge. Investment in context from git: changes to agent instructions, skills and tool configuration.
7. **Mock organizations and applicants.** Grow the generator in `tests/fixtures/make_fixture_repo.py` into a demo builder: one team repository, some personal repositories, several applicants with different profiles, one person who is on both sides, and dates chosen for the demo. It also supplies the skill and problem pairs with known answers that blind matching needs. The content is invented and covers data pipelines, data models, infrastructure, API services, web frontend and agent tooling. Sealed with the simulated clock that `seal(..., now=, stamp=False)` in `src/powr/seal/epoch.py` already supports, and marked as demo data.
8. **Organization side.** The typed requirement: kinds of problem, families with accepted distance, kind of change (new or maintaining, structural or small), ownership level, levers, logistics, and for scoped work its length, hours and start. A command that drafts one from a posting or a description, the wishlist report, and signing. The same report is the posting checker for someone who has evidence and no organization. Deterministic first. Drafting with a model is an optional later step, and posting text is treated as untrusted input throughout.
9. **Credits and slots.** Minting credits by kind of work, the starting slots, the ways of earning more, the signed spend of one of each, a countersignature from a device key checked against the account's published keys, and a local list of what has been spent. Signing reuses `src/powr/seal/keys.py` and `src/powr/seal/sdjwt.py`.
10. **Explain your work.** A command that picks two or three recent units and writes a question for each from a fixed set of templates, filled only with typed facts: the revert, fix and rework counts in `build_unit_records` (`src/powr/durability/metrics.py`). It uses explicit links between a change and its fix (tier 1 in `src/powr/durability/cascades.py`), because the inferred ones are sometimes wrong. The applicant's answers are signed and stored for reuse, with suggested follow-ups for the interviewer.
11. **Intake, review and answers.** Reuses `verify_bundle` in `src/powr/verify/verifier.py` and `present` in `src/powr/seal/epoch.py`. Adds the gate, the review by levers with typed reasons, the keyword-matcher baseline, and the signed answer to each applicant with its deadline and the slots it earns.
12. **Blind matching.** Pairs of typed skills and typed problems from the mock data, with planted pairs whose answers are known; the check on answers; the slots earned; and a report proposing changes to the distances set in step 4. A person approves each change. It can also run on public postings read by the posting checker.
13. **Live run on a real private profile**, on the machine that holds it. Nothing is published. It includes a real confirmation if an organization agrees to give one, signed by someone other than the engineer.
14. **Reference ranges** from a fixed, published list of public repositories. Public records that applicants choose to share can be added to the list later.
15. **Demo interface.** How the loop is shown is decided after it works.

## Parked

Set aside because it is not on the path to the demo. Each can be picked up later.

- **Public profile site and `did:web` hosting.** The credential is no longer meant to stand alone. The site builder and its leak check remain.
- **Ethereum timestamp on chain, and mainnet.** The off-chain attestation chain is signed and verifies; putting it on chain needs a funded wallet and adds nothing to the demo.
- **Revocation list.** Needed before real use, not for a demo.
- **zkTLS proof** of what the forge reports. Attaching a proof works; generating and verifying one does not.
- **Pull-request maturity metric.**
- **Key rotation and recovery.** Later, through the forge account.
- **Running the GitHub App as a hosted service.** Step 3 runs from one machine. A service that reads other people's private code needs hosting, security work and a privacy policy.
- **A shared directory of openings.** In the demo, openings are local files.
- **Pooling blind answers from many people.** It needs a server and consent.
- **A shared list of spent credits, and its privacy.** A real deployment needs every receiver to see spent credits without revealing where anyone applied. Two established approaches: single-use anonymous tokens from an issuer (Privacy Pass, RFC 9576 to 9578), and rate-limiting nullifiers.
- **Logs from other coding assistants.**
- **Inference receipts signed in a trusted environment**, so cost figures do not rest on local log files.
- **Red-team run against a live screening model.** The tests prove that a history with planted instructions produces the same outputs as a clean one. This becomes relevant again when a model drafts requirements.
- **Automatic monthly sealing.** Sealing is run by hand for now (see below). Real use needs it: applicants earn by sealing on time, and a step they have to remember is one more reason to leave.

## Open questions

- **What is a slot worth before there are openings to spend it on?** This is the largest hole in the plan. Blind matching on public postings gives early members something to do, but not somewhere to apply. A confirmed record that can be shown to anyone by link would pay off on the first day, and would reverse the decision that the credential does not stand alone.
- Where does the analysis run once other organizations take part? The app has to read code; even read access to pull requests appears to include their diffs. Running inside the organization's own GitHub Actions would keep the code there.
- Who at an organization may confirm? By default GitHub [lets a repository admin install an app](https://docs.github.com/en/organizations/managing-programmatic-access-to-your-organization/limiting-oauth-app-and-github-app-access-requests-and-installations) that asks for no organization or administration permissions, without the owner.
- What stops openings that exist only to earn slots, or groups of friends confirming each other once each?
- How much effort will an applicant put up with? If most leave before applying, cut steps before adding rewards.
- How many slots does someone start with, what does each kind of participation earn, and how long is the deadline? If an answer never comes, are the credit and the slot returned?
- Will a founder confirm people's work if it makes them easier to hire away?
- How many credits does a piece of evidence mint, and when do they expire?
- What is the least evidence that counts as a kind of work?
- Which levers exist? Candidates: collaboration, working style, durability, ownership level, kind of change, recency, shipping, logistics.
- What stops a participating organization from inflating its own people's records? Recomputing the figures and naming the signer's role help, but do not stop collusion.
- Who maintains the families and kinds of problem? Disputes are settled by blind answers and real decisions, but someone has to approve the changes.
- Should a signed requirement carry a compensation range, so a mismatch between what is asked and what is offered is visible before anyone applies?
- Charging applicants is restricted in a number of places, and automated screening is regulated. What does a real deployment need beyond never selling credits and keeping a record that can be audited? A pending US case, Kistler v. Eightfold, argues that a vendor's applicant scores are consumer reports. The review here gives no score and a person decides, but get legal advice before any real use.

## Sealing reminder

A month closes 22 days after it ends, so that every 21-day window in it is complete. It is flagged as sealed late if it is sealed more than 14 days after closing. `powr seal` seals every closed month that is not yet sealed. Evidence can only be produced while access to the repository remains, so a record that is not sealed before access ends is lost.
