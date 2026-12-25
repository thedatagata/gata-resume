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
8. Turn the pre-push private-term scan into a command and a git hook, so the check that guards this public repository does not depend on anyone remembering it. Match short private terms on word boundaries; today they also match inside ordinary words.

## Deferred from v1

- Inference receipts signed inside a trusted execution environment, so token telemetry does not rest on local log files.
- Employer countersignature of an epoch.
- Ingestion for other coding assistants.
- gittuf and other signed-policy sources for ownership.
- Publishing aggregates derived from private repositories.

## Direction: a two-sided system

Everything in this section is under discussion. Nothing here is decided.

The premise: applying for a job now costs nothing, so volume has replaced intent. Receivers answer with automated filtering, applicants answer by gaming the filters, and each side blames the other. v1 addresses one half of that, by giving the applicant something that cannot be inflated. The rest of the system has three parts.

### 1. A complete machine-readable resume

Today the credential is the evidence section of a resume, not a whole one. It proves how durable someone's code was, which technologies they owned, whether it shipped, and what the AI assistance cost. For a screening agent to decide whether a person is worth a conversation, it also needs:

- **Career facts.** Roles, dates, employers, education, location, work authorization, availability. These are self-attested today. Each field should carry an assurance level: self-attested, document-backed, or signed by an issuer.
- **Binding to a person.** The credential proves control of a signing key and a set of git identities. It does not prove who holds the key. It needs a link to an accountable person or account, such as a forge account proof or a countersignature from an employer or institution.
- **Baselines.** A rework rate means nothing without a reference population. Publish distributions by language, repository size and team size so a value can be read as a percentile. Until then, figures are comparable only within one person's history.
- **A shared vocabulary.** Map technology fingerprints onto a public skills classification (ESCO, O*NET) so a job requirement and a piece of evidence use the same terms.
- **Scope and seniority.** System size, blast radius, incident work, reviews given, design ownership. Some of this is measurable from deployments and reviews; some needs statements from other people.
- **Work that is not code.** Leadership, mentoring, product judgment. This needs signed attestations from peers or managers, with the same selective disclosure as the rest.
- **Independent assurance for private work.** Results from private repositories are produced on the applicant's own machine. The verifier can check that they were not altered and when they were sealed, not that they are true. That needs an employer countersignature or an analyzer run in a trusted environment.
- **Resistance to gaming.** Once a metric gates interviews it will be optimized. Publish what each metric cannot distinguish, and keep the underlying evidence available alongside any score.

### 2. Application credits

A credit that is spent to submit an application, so that applying has a cost again without charging money.

- **Not a currency.** Bound to the holder's key and not transferable, never sold, and expiring. A transferable credit becomes a market in application slots.
- **Where credits come from.** Each epoch sealed on time grants a fixed allowance. Epochs sealed late grant none; the sealing clock already flags them.
- **Spending.** The applicant signs a spend that names the job posting. The receiver checks the credential chain and checks that the credit has not been spent before.

The hard parts:

- **Double spending.** Stopping one credit being used at two receivers needs a spent-list that all receivers can see: a shared registry, or attestations on a public chain. The existing attestation chain is a natural place to attach this.
- **Privacy.** A public record of where someone applied is unacceptable, since a current employer could read it. The spent-list must show only an opaque number per spend. Two established approaches: anonymous single-use tokens from an issuer (Privacy Pass, RFC 9576 to 9578), and rate-limiting nullifiers, which allow a fixed number of anonymous actions per period.
- **Fake identities.** Keys are free to create, so an allowance per key is worthless unless the key is tied to something scarce. A history sealed on time is hard to backdate, but fabricated histories can be run forward in time. This depends on binding to a person (above).
- **Fairness.** People with no measurable history, such as new graduates and career changers, need another route to an allowance, for example a flat base allowance per verified person.
- **Law.** Charging applicants a fee is restricted in a number of jurisdictions, which is one more reason credits must never be sold. Automated screening is itself regulated (bias audits, high-risk classification), so the receiving side has to be designed for audit from the start.

A proposal to make it symmetric: the receiver commits too. A posting is signed and timestamped with a response deadline. If no decision arrives by the deadline the credit returns to the applicant, and each receiver's response rate becomes a public, verifiable figure.

### 3. The receiving side

- **Job requirement spec.** A typed document: required and optional evidence, thresholds, skill terms from that classification. Signed and timestamped by the employer before applications open, so criteria cannot be changed after seeing who applied.
- **Intake.** Accepts a presentation bundle and a credit spend, runs the verifier, and rejects anything that does not verify.
- **Assessment.** Deterministic rules over typed fields first. Model judgment only over typed data, never over free text, which is the same stance that keeps prompt injection out of the applicant side. Every decision returns structured reasons the applicant can read.
- **Audit log.** Decisions sealed the same way epochs are, so a bias audit can be run on a record that was not edited afterward.

### Suggested first step

Build the smallest loop that touches both sides: a signed job requirement spec, an intake command that verifies a bundle against it, and a credit spend checked against a local spent-list. Leave private credits and the shared registry until that loop works.

### Open questions

- Who runs the spent-list, and who pays for it?
- What ties a signing key to one person without asking for a government identity document?
- What is the base allowance, and what does a month of sealed work add to it?
- Which parts of a decision does the applicant get to see?
- Does the receiver have to hold credentials at all, or can it keep only the proof that it verified one?
