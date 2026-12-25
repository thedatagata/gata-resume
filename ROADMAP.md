# Roadmap

This file records where the project stands, what is left to finish, and where it is heading. It is the place to look before starting work, and the place to update when an item is finished or the direction changes.

The proof of concept (v1) was planned in six phases, and all six have been built. It has been run end to end on a private multi-repository workspace and on one public repository. What remains of v1 is a short list of unfinished items, listed below. Everything after that is new scope.

## Where v1 stands

| Phase | Built | Still open |
|---|---|---|
| 0. Preserve evidence | Session-log archive with a timestamped manifest, `powr doctor` | Nothing |
| 1. Ingestion and correlation | Pull-request and direct-push units, session parsing with de-duplication, evidence correlator (session turns to worktree to branch to pull request), dated price table | Only Claude Code logs are parsed |
| 2. Durability | 14 and 21 day cohort rework, net new duplication, fix and revert cascades (explicit links and heuristic blame), amortized cost per stable unit | Pull-request maturity metric. Clone detection is exact clones only |
| 3. Ownership | Import-bound technology fingerprints, structural versus leaf config changes, degree of authorship, 5% floor, active ownership quarters, shipping signals | Signals that depend on CODEOWNERS or signed policy are reported as absent, not measured |
| 4a. Credential and Bitcoin anchor | Salted Merkle tree, SD-JWT credential per monthly epoch, hash chain between epochs, enrollment manifest, OpenTimestamps, offline verifier | Revocation list (Bitstring Status List) |
| 4b. Ethereum anchor | Off-chain EAS attestation chain signed and verified on Base Sepolia | Schema registration and on-chain timestamp (needs a funded wallet), then Base mainnet. The credential does not yet name the attester address |
| 4c. zkTLS | Attach a proof and check its hash | Generating and verifying a proof. Needs TLSNotary with an independent notary, or a Reclaim application |
| 5. Delivery | JSON Resume, `llms.txt`, `did:web` document, read-only MCP server with four typed tools, input sanitizer, leak check on publish | The red-team test proves injected and clean histories give identical outputs; it has not been run against a live screening model |
| 6. Presentation | README write-up, public profile site built locally | Site not deployed. Career basics for the resume not supplied |

## Finishing v1

In rough order of value:

1. Deploy the public profile site (GitHub Pages) so the `did:web` identity resolves.
2. Fund the attestation wallet on Base Sepolia, register the schema, and timestamp the epoch chain on chain. Repeat on Base mainnet.
3. Put the attester address in the credential so the two anchors refer to each other.
4. Add the revocation list.
5. Run the red-team suite against a live screening model, using fixture data only.
6. Produce one zkTLS proof and add verification for it.
7. Add the pull-request maturity metric.
8. Bind the credential key to a registered device key, and verify it against the account's published keys. Commits in this repository are signed with a device key from this point on.
9. Add working style signals from the session logs.
10. Turn the pre-push private-term scan into a command and a git hook, so the check that guards this public repository does not depend on anyone remembering it. Match short private terms on word boundaries; today they also match inside ordinary words.

## Deferred from v1

- Inference receipts signed inside a trusted execution environment, so token telemetry does not rest on local log files.
- Employer countersignature of an epoch.
- Ingestion for other coding assistants.
- gittuf and other signed-policy sources for ownership.
- Publishing aggregates derived from private repositories.

## Direction: a two-sided system

The premise: applying for a job now costs nothing, so volume has replaced intent. Receivers answer with automated filtering, applicants answer by gaming the filters, and each side blames the other. v1 addresses one half of that, by giving the applicant something that cannot be inflated.

**Who it is for.** People who do the work and do not have the network. Roles that are filled through relationships (senior leadership, and most work that is not code) are out of scope: those candidates do not depend on a resume.

### Decided (2026-12-25)

- **No education and no job titles.** They are not collected. Past work is represented by the sealed evidence, not by a list of roles. Verifying them could be added later; it is not planned.
- **Metrics describe a working style; they are not a score.** There is no right answer between a hands-on engineer and one who delegates heavily and invests in context and tooling. The credential reports where someone sits, and the employer chooses what it is looking for.
- **Identity for the proof of concept is a forge account plus its known devices.** No identity verification service. A person may work from several machines; they all tie back to one account. Linking several accounts to one verified person is future work.
- **Work that is not code is out of scope.**
- **The bar is a keyword-matching applicant tracking system.** The aim is better signal than a resume alone gives today. It does not have to account for everything about a person.
- **Fit comes from evidence, not titles.** The same title means different jobs at different companies. What someone built, owned and shipped describes the role they fit.
- **Location is a signed claim.** Self-reported, but signed along with the rest and disclosed per application.
- **The receiving side starts from the problem.** A hiring team describes what it needs solved. The system translates that into a requirement that is matched against evidence of people working on that kind of problem, so that "we need dashboards" does not turn into "hire a data scientist".
- **Applications are paid for with credits**, not money. The mechanism is still open (section 2).

### 1. A complete machine-readable resume

Today the credential is the evidence section of a resume. It proves how durable someone's code was, which technologies they owned, whether it shipped, and what the AI assistance cost. What a screening agent still needs, given the decisions above:

- **Logistics as signed claims.** Location, time zone, work authorization and availability. Typed values (country and region codes, a time zone name, fixed choices), never free text, so they cannot carry instructions to a screening model. To decide: seal them with each epoch, or sign them at application time. Location describes the present, so application time fits better.
- **Working style signals.** Durability shows whether work held up, not how it was made: a hands-off engineer with good context and a hands-on one can both have low rework. Involvement is better read from the session logs: human turns per merged unit, the share of work delegated to subagents, corrections and interruptions, planning before editing, and time from first turn to merge. Investment in context is readable from git: changes to agent instructions, skills, hooks and tool configuration. Report these as a second axis beside durability. Like token telemetry, they rest on local logs and cover only the period the logs cover.
- **Reference ranges.** A lever needs a scale. Publish what low, typical and high look like for each figure, by language, repository size and team size. Descriptive bands, not a ranking.
- **A common language.** Evidence is read from what the code imports and calls, not from words someone typed, so spelling variants of a technology name cannot cause a miss. Two layers are still needed on top. Families: closely related technologies (React and Preact, for example) are grouped, so a requirement for one accepts evidence of another at a stated distance. Problem types: each technology is tagged with the kinds of problem it is used to solve, so evidence can be matched to a problem and not only to a tool. Both belong in the fingerprint rules, mapped where possible onto a public skills classification (ESCO, O*NET).
- **Only what lands in a repository.** Work done inside hosted tools that keep nothing in git leaves no evidence. The record covers the parts of a job that are code and configuration.
- **Scope.** System size, blast radius, incident work and reviews given, where they can be measured from deployments and reviews.
- **Identity binding.** The account side exists: pull-request authorship comes from the forge, and the `did:web` document sits at an address only the account can publish to. The device side does not. Commit author names and email addresses are unsigned text that anyone can set, so they identify nothing. A device is identified by its SSH key, and the forge already publishes the keys registered to an account. To do: sign commits with the device key, have a registered device key countersign the credential key, and have the verifier check that key against the account's published keys.
- **Independent assurance for private work.** Results from private repositories are produced on the applicant's own machine. The verifier can check that they were not altered and when they were sealed, not that they are true. That needs an employer countersignature or an analyzer run in a trusted environment.
- **Sealing as you go.** Evidence can only be produced while the person still has access to the repository. Work at a former employer cannot be added afterward, so the record starts when sealing starts.
- **Resistance to gaming.** Once a figure gates interviews it will be optimized. Publish what each one cannot distinguish, and keep the underlying evidence available alongside it.

The principles behind sections 2 and 3 are decided (see above). The mechanisms described in them are proposals.

### 2. Application credits

A credit that is spent to submit an application, so that applying has a cost again without charging money.

- **Not a currency.** Bound to the holder's key and not transferable, never sold, and expiring. A transferable credit becomes a market in application slots.
- **Where credits come from.** Each epoch sealed on time grants a fixed allowance. Epochs sealed late grant none; the sealing clock already flags them.
- **Spending.** The applicant signs a spend that names the job posting. The receiver checks the credential chain and checks that the credit has not been spent before.

The hard parts:

- **Double spending.** Stopping one credit being used at two receivers needs a spent-list that all receivers can see: a shared registry, or attestations on a public chain. The existing attestation chain is a natural place to attach this.
- **Privacy.** A public record of where someone applied is unacceptable, since a current employer could read it. The spent-list must show only an opaque number per spend. Two established approaches: anonymous single-use tokens from an issuer (Privacy Pass, RFC 9576 to 9578), and rate-limiting nullifiers, which allow a fixed number of anonymous actions per period.
- **Fake identities.** Keys are free to create, so an allowance per key is worthless unless the key is tied to something scarce. For the proof of concept the allowance hangs on a forge account with a history sealed on time. That is hard to backdate, but accounts are cheap and fabricated histories can be run forward in time, so a real deployment needs a stronger tie to one person.
- **Fairness.** People with no measurable history, such as new graduates and career changers, need another route to an allowance, for example a flat base allowance per verified person.
- **Law.** Charging applicants a fee is restricted in a number of jurisdictions, which is one more reason credits must never be sold. Automated screening is itself regulated (bias audits, high-risk classification), so the receiving side has to be designed for audit from the start.

A proposal to make it symmetric: the receiver commits too. A posting is signed and timestamped with a response deadline. If no decision arrives by the deadline the credit returns to the applicant, and each receiver's response rate becomes a public, verifiable figure.

### 3. The receiving side

Companies have no common language for the talent they need, so they fall back on titles and credentials. The receiving side exists to replace that step.

- **Start from the problem.** The hiring team says what needs solving, in its own words. No title, degree or years of experience.
- **Translate into a typed requirement.** Problem types, technology families, the kind of work (building new or maintaining, structural changes or small ones), the level of ownership, and logistics. A model may draft the translation from the team's description.
- **The team confirms it.** Before anything opens, the system shows the team what the requirement will and will not look for: which kinds of evidence satisfy it, and which common assumptions it leaves out. This is where a request for dashboards is shown to describe modelling and reporting work, not research. The team signs the typed requirement, and it is timestamped, so the criteria cannot change after seeing who applied.
- **Intake.** Accepts a presentation bundle and a credit spend, runs the verifier, and rejects anything that does not verify.
- **Matching.** Deterministic rules over typed fields: is there evidence of this kind of problem, in this family of technology, at this level of ownership, and did it hold up. Model judgment only over typed data, never over free text, which is the same stance that keeps prompt injection out of the applicant side. Every result returns structured reasons the applicant can read.
- **Audit log.** Decisions sealed the same way epochs are, so a bias audit can be run on a record that was not edited afterward.

### Suggested order of work

1. Add families and problem types to the fingerprint rules.
2. Define the typed requirement, and a command that drafts one from a plain description for a person to confirm and sign.
3. An intake command that verifies a bundle against a signed requirement and returns structured reasons.
4. A credit spend checked against a local spent-list. Leave private credits and the shared registry until this loop works.
5. Signed logistics claims.

### Open questions

- Who runs the spent-list, and who pays for it?
- Beyond a forge account and its devices, what ties several accounts to one person without asking for a government identity document?
- What is the base allowance, and what does a month of sealed work add to it?
- Which parts of a decision does the applicant get to see?
- Does the receiver have to hold credentials at all, or can it keep only the proof that it verified one?
- Should a signed requirement carry a compensation range, so a mismatch between what is asked and what is offered is visible before anyone applies?
- Who maintains the families and problem types, and how are disputes about them settled?
