# Roadmap

This file records what the project is for, what exists, what gets built next, and what has been set aside. Read it before starting work. Update it when a step is finished or a decision changes.

## What this is

Resumes are one-page compressions designed for a ten-second human skim. Job descriptions are wishlists assembled by teams that often do not know what capability they actually need. Applicants use AI to mirror the wishlist, screening systems match strings from one against the other, and honest builders lose to keyword stuffers.

This project replaces both sides of that exchange with **AI-native, typed objects** built to match each other in one shared, open-source ontology:

- **Proof-of-Work Object (candidate side).** Machine-verifiable engineering evidence derived from git history and optional AI-agent logs, without exposing private code.
- **Ontological Problem Object (hiring side).** A structured problem specification, working-style levers, and compensation range derived from the problem a team needs solved—not a job title or tool wishlist.

Specifically, the system is designed to resolve four signal failures that resumes and keyword ATS systems miss:

1. **Superficial tenure vs. real ownership.** Separating someone who claims *"five years of Kubernetes or Terraform"* after touching it twice from someone who shipped sustained, structural changes across multiple quarters.
2. **Vibe coders vs. AI-native solution architects.** Separating someone blindly accepting generated code from an architect who plans, builds agent harnesses and automated guardrails, steers agents like junior engineers, and ships durable multi-layer systems.
3. **Solo prototyping vs. team delivery.** Making clear whether work happened in a solo repository or inside a multi-contributor codebase with reviews, shared CI, and release discipline.
4. **Misdiagnosed hiring demand.** Catching when a team asks for a *"Data Scientist"* when the problem they describe actually requires an *"Analytics Engineer"* to model data and build the platform first.

**Who it is for.** Technically savvy early adopters who do the work and are ready to exit traditional resume/ATS hiring—starting with founding engineers, fractional engineers, and technical builders who are often on both sides of hiring at once. Open-source and contributor-driven: engineers should be able to run it on real repos or real job postings in minutes, share the output, and open pull requests to expand the shared ontology. Work that is not software/data/infrastructure engineering is out of scope for now.

**The bar.** Beat a keyword-matching applicant tracking system with higher-signal, transparent, non-scored evidence. The system covers the automated screen and interview preparation only; final hiring decisions stay human.

## Where things stand

The core local evidence and sealing engine, private-term leak guard, shared open-source ontology, zero-config working-style analyzer (`powr inspect`), Problem-First JD Translator (`powr check-jd`), AI-native matcher + Keyword ATS baseline (`powr match`), Explain-Your-Work interview brief (`powr brief`), and 4-persona Kill-Shot demo (`powr demo`) are built and tested. The $0 client-side GitHub Pages web app, frozen v1 JSON schemas, zero-leak organization confirmation, and reciprocal participation loop are next.

| Area | State |
|---|---|
| Ingestion: pull-request and direct-push units, session-log parsing, attribution of session turns to units, dated price table | Built |
| Durability: 14 and 21 day rework, net new duplication (`jscpd`), fix and revert cascades, amortized AI cost | Built |
| Ownership: import-bound technology fingerprints, structural vs. leaf config changes, degree of authorship, active quarters, shipping signals | Built |
| Sealing: salted Merkle tree, selectively disclosable SD-JWT per month, hash chain, Bitcoin OpenTimestamps, offline verifier | Built |
| Delivery: read-only MCP tool server with typed outputs, input sanitizer, static site builder with leak check | Built |
| Commit signing with a device key registered to the forge account | On for this repository |
| Private-term repository guard (CLI + git hook) | Built |
| Shared ontology: technology families, distances, first-release dates, diagnostic problem classes | Built |
| AI-orchestration, harness/guardrail, system-breadth, and collaboration signals (`powr inspect`) | Built |
| Problem-first JD translator, wishlist BS detector, and typed Problem Spec Object (`powr check-jd`) | Built |
| AI-native matcher, keyword-ATS baseline comparison, and Explain-Your-Work interview brief (`powr match`, `powr brief`) | Built |
| Zero-leak confirmation: deterministic recompute check, org signature, org-hosted GitHub Action / container | Not built |
| Reciprocal participation ledger and blind pairwise RL calibration | Not built |
| Multi-persona demo personas and broken JD fixtures (`powr demo`) | Built |

Known limits of what is built: only Claude Code logs are parsed; clone detection currently runs `--kind exact` only (missing Type-2/Type-3 AI clones); import-bound AST ownership misses SDKs wrapped behind internal helper modules; `rules/default.toml` currently covers ~35 technologies; signals that depend on `CODEOWNERS` or signed policy are reported as absent; evidence exists only for work that lands in a repository while access remains; the enrolled repository set is fixed at genesis; and no command yet recomputes and compares someone else's presented record.

## How it spreads

A two-sided hiring loop fails if it has zero value before both sides arrive—and an open-source movement fails if it requires a centralized cloud backend to try. Everything in v0.2 runs **100% locally on the user's machine or in their browser ($0 infrastructure)**, using Git and GitHub Pages as the decentralized transport layer:

1. **Instant GitHub hook — $0 Client-Side Web App & Problem-First JD Translator.** A zero-backend static web app on GitHub Pages (compiled directly from `rules/*.toml`) plus the local `powr` CLI let any engineer or hiring manager paste a real job posting (or plain-English problem) and immediately get impossible-ask flags, diagnostic capability corrections (e.g., *Data Scientist* vs. *Analytics Engineer*), working-style lever sliders, and a side-by-side **Keyword ATS vs. `powr` Kill-Shot** comparison. Engineers can also run `powr inspect --repo .` in seconds and drop their local `dossier.json` into the browser for private, zero-upload matching—and open 5-minute PRs to add their stack to the shared ontology.
2. **Day-1 standalone supply wedge — Contractor & Fractional Offboarding.** Hiring happens rarely, and full-time managers hesitate to help current employees leave. Finishing a scoped or fractional engagement happens constantly, and clients expect contractors to move on. At handoff, the engineer asks the client to run a pinned **GitHub Action / container inside the client's own repository**—private code and diffs never leave the client's boundary, and GitHub runs the compute for $0. Someone other than the engineer signs the factual recompute. The engineer keeps a portable, verifiable Proof-of-Work dossier (`powr-dossier/1`) they can show to any prospective client or hiring team immediately.
3. **Network effects — Decentralized Directory & RL Calibration On-Ramp.** Organizations can publish typed Problem Specs (`powr-problem-spec/1`) via their own repositories or PR-validated static JSON feeds (Homebrew-tap style, $0 hosting). Once both sides operate on the same two typed objects, organizations earn standing by confirming work and returning timely accept/reject decisions with typed reasons, while candidates without employer confirmations (such as new grads or solo portfolio builders) build standing via **blind pairwise RL calibration**.

## The two AI-native objects

### Proof-of-Work Object (candidate side)

Built on the existing `powr` durability, ownership, and sealing engine, extended with signals that capture *how* an engineer actually builds in the AI era—always reported as typed axes and raw numerators/denominators, never a single composite score:

- **Sustained structural ownership.** Commit share, Degree of Authorship, active quarters, qualifying units, and structural vs. leaf config changes—so touching a tool twice never looks like owning it.
- **Durability under iteration.** 14- and 21-day rework (self vs. third party, planned refactors separated), net new clones, and fix/revert cascades.
- **Harness & context engineering.** Sustained authorship and maintenance of agent instructions (`CLAUDE.md`, `AGENTS.md`, `.cursorrules`, ignore rules), custom reusable skills/prompts, MCP/tool configurations, and automated AI review policies (e.g., `.coderabbit.yaml`).
- **Deterministic quality & safety guardrails.** Secret scanners (e.g., `.gitleaks.toml`), code and domain linters (e.g., `ruff`, `.sqlfluff`), contract-validation CI workflows, staging/production release pipelines, and tests maintained alongside feature work.
- **Architectural planning & handoffs.** Tracked separately as a working-style signal (plans, audits, refactor specs, cutover docs) without inflating code-line durability metrics.
- **System-layer breadth vs. specialist depth.** Distinct architectural layers touched structurally (infrastructure as code, orchestration, ingestion, transformation/modeling, semantic/BI, backend services, web frontend, CI/CD, agent harness).
- **Solo vs. team context.** Number of human contributors, share of units reviewed or merged by someone else, shared CI/release workflows, and whether the record is organization-confirmed or solo-attested.
- **Working-style levers (optional, when session logs exist).** Delegation volume, human steering/correction patterns, time from first turn to merge, and amortized token/cost profile—explicitly supporting both an *AI-pilled architect orchestrating agents for team-sized solo output* and a *token-efficient hands-on specialist*.

Together, these axes avoid a crude "used AI vs. wrote by hand" binary and cleanly separate four real-world profiles:

| Profile | What git + harness signals show | What it tells a hiring team |
|---|---|---|
| **Domain-mastery AI-native architect** | Multi-contributor team delivery, multiple active quarters, 4+ architectural layers, full harness + deterministic guardrails (skills, AI review policy, secret scanning, linters, CI/release pipelines, high test co-change) | Can architect and own a production platform in their core domain while multiplying output with agents |
| **Disciplined builder in an unfamiliar domain** | Solo repo, 1 active quarter, high AI co-authorship, **still disciplined** (agent instructions, specs, linter, automated tests, red-team suite) — *this public `gata-resume` repository is a real, verifiable example built in an unfamiliar cryptography/blockchain domain* | High-agency 0-to-1 builder who can learn and ship tested software outside their home stack—without falsely claiming multi-quarter production ownership in that domain |
| **Hands-on specialist** | Lower AI delegation, deep multi-quarter structural ownership in 1–2 layers, team PR reviews, strong tests and guardrails | Deep specialist craft in a focused layer of the stack |
| **Unharnessed solo vibe coder / keyword stuffer** | Solo repo, AI-generated code, 0 harness pillars, 0 guardrails, 0 tests, superficial/leaf edits only | Can fool a keyword ATS by listing buzzwords, but immediately exposed by missing ownership and guardrails |

### Ontological Problem Object (hiring side)

A typed requirement built from the problem to be solved rather than a job title:

- **Problem classes & diagnostics.** Maps symptoms and stated goals to actual engineering problem classes (catching role misdiagnoses like *dashboards on raw data → Analytics Engineering / data platform*).
- **Technology families & distance.** Uses the shared ontology so related tools (e.g., React/Preact, Dagster/Airflow, DuckDB/Snowflake SQL) match at explicit distances instead of failing exact string checks.
- **Change & ownership profile.** Greenfield vs. maintenance, structural vs. leaf changes, solo 0-to-1 vs. multi-contributor team codebase.
- **Working-style levers.** Required vs. preferred settings across collaboration, harness/guardrail rigor, system breadth vs. depth, durability, and AI-orchestration style.
- **Logistics & compensation.** Required typed compensation or rate/budget range, scope length/hours (for fractional/scoped work), and typed location/timezone constraints.

## Decisions

### Scope

- **Standalone value first, closed loop second.** Both the portable confirmed Proof-of-Work dossier and the Problem-First JD Translator must be useful on Day 1 without waiting for a marketplace to exist, while sharing the exact schemas needed for closed-loop matching.
- **Open-source ontology as the community surface.** Technology families, first-release dates, and diagnostic problem rules live in clean, readable config files so engineers can add their own stacks via PR.
- **Evidence is the invite.** Anyone with sealed evidence can participate; nobody needs an invitation or a network introduction.
- **Automated screen and interview prep only.** Deeper judgment belongs in a human interview.
- **No education, no job titles, no composite score.** Titles mean different jobs at different companies, and single 0–100 scores invite Goodhart's Law and unnecessary legal risk. Figures describe a working style and verifiable history.
- **AI session logs are optional.** Git alone produces durability, ownership, harness/guardrail investment, system breadth, and collaboration context. Token spend and steering patterns appear when logs exist.
- **No new blockchain ceremony.** The existing Ed25519 SD-JWT, Merkle proof, and optional OpenTimestamps sealing engine is treated as done enough. Do not add on-chain writes, SSH countersigned spend ceremonies, or crypto-economic tokens where a plain signed JSON artifact or lightweight ledger suffices.

### Trust & confirmation

- **Private code never leaves the organization's boundary.** Organization confirmation runs inside the client/employer's own GitHub Actions or local container—never via a hosted third-party app pulling private diffs off-premise.
- **Organizations confirm facts, not opinions.** A confirmation states that this account merged this work in this repository and that the git-derived figures recompute at a pinned `head_sha` and `observed_at` timestamp. It is not a reference.
- **Nobody confirms themselves.** A confirmation records the signer's role; if signer and engineer are the same account, it is flagged `self_confirmed` and treated as solo work.
- **Solo work and confirmed team work are distinct tiers.** Solo work counts—it is the natural route for builders changing fields or shipping personal projects—but it is clearly labeled so an AI-generated solo toy repository cannot pass as confirmed production team delivery.
- **A confirmation belongs to the engineer.** It stays valid after an engagement or job ends.
- **AI cost and session figures are always self-reported.** They come from local agent logs and are separated from git-verifiable facts during recomputation.
- **One record per client/engagement.** An engineer can combine multiple records in a presentation without leaking one client to another.
- **Private results stay in the local vault (`~/.powr`).** Nothing derived from private repositories is ever committed to this public repository.

### Explain your work

Git history proves work landed; it does not prove whether a human architected and steered it or blindly clicked accept. Short, targeted questions prepare a human interviewer to test that directly.

- **Not a graded test.** Explanations are never scored, never disqualify anyone, and earn no credits. An AI could pass a written quiz; the real verification is the live conversation.
- **Deterministic, neutral triggers.** Questions are drawn from fixed templates filled strictly with typed facts—not only Tier-1 explicit reverts and fixes (which are rare in real repositories), but also high 21-day rework units, major structural config/architecture changes, and core owned subsystems (e.g., *"This subsystem was substantially reworked within 14 days—what changed in requirements or design?"*). Heuristic Tier-2 SZZ links are never used to accuse candidates of bugs.
- **Human-only isolation.** Applicant explanations are free text and therefore untrusted input; they go strictly to human interviewers and never into automated matching.
- **Answer once, reuse selectively.** The applicant chooses which prompts to answer and inspects every line before sharing.

### Organization side & matching

- **Start from the problem.** Translate raw wishlist JDs or plain-English problems into typed Problem Spec Objects, flagging impossible asks and capability misdiagnoses upfront.
- **Symmetrical transparency.** If candidates provide verifiable proof-of-work, organizations provide typed scope and a required compensation/budget range.
- **Editable before finalizing, transparent at intake.** Organizations can refine levers as they learn what they need, while applicants always see the exact required vs. preferred criteria their record is matched against.

### Reciprocal incentives & RL calibration

- **Participation, not pay-to-play.** Incentives reward real contributions to signal quality—never money.
- **Organizations earn standing by closing the loop.** Confirming engineering work and returning timely accept/reject decisions with typed reasons (where accept and reject earn equally, so there is no incentive to wave people through) builds organization standing.
- **Blind pairwise RL calibration as an on-ramp.** New grads, career switchers, and solo portfolio builders who lack employer confirmations can evaluate anonymized `(typed capability profile, typed problem spec)` pairs—with no names, orgs, or free text, and never for openings they applied to.
- **Grounded quality checks.** Calibration answers are checked against planted gold pairs with known answers and against real organization outcomes—not majority consensus—and generate human-reviewed proposals to tune ontology distances and matching weights.

## Build order

The next piece of work is the first unfinished item below. The immediate goal is a **4-sprint fast-ship decentralized launch (v0.2)** that locks the two canonical JSON schemas (`powr-dossier/1`, `powr-problem-spec/1`), proves the **Keyword ATS vs. `powr` Kill-Shot** on real job postings and diverse public repos, and ships a $0 client-side GitHub Pages app—before expanding into post-launch org confirmation and reciprocal RL layers.

### Sprint 1 — Repo Guard, Shared Ontology & AI-Native Working-Style Signals

- **1.1 Private-term scan CLI and git hook.** Small safety guard for this public repository. Reuse `leak_terms` and `leak_check` in `src/powr/deliver/publish.py`, upgrading short-term matching (`< 8` chars) to alphanumeric boundaries so ordinary words are not false-flagged, plus built-in secret, non-example email, and local-path checks installable as a `pre-commit` / `pre-push` git hook.
- **1.2 Shared open-source ontology.** Add `rules/technologies.toml` and `rules/problems.toml` (automatically hashed by `source_tree_sha256()` via `rules/*.toml`) with:
  - Technology families, architectural layers, aliases, and explicit pairwise distances covering 100% of `rules/default.toml`, `LANGUAGE_TECH`, and `CONFIG_TECHS` in `src/powr/ownership/fingerprint.py`, plus ~20 widely requested ecosystem neighbors.
  - Technology first-release dates with sources, powering the impossible-ask detector.
  - Diagnostic problem-class rules mapping stated goals/tool clusters to capability classes (e.g., dashboards + raw ingestion → Analytics Engineering / data platform).
  - `powr ontology {validate,coverage,distance,check-years,export-json}` including a standalone coverage report (`--repo PATH`) listing untagged third-party imports so contributors know exactly what to add via PR.
- **1.3 AI-orchestration, harness/guardrail, collaboration signals & zero-config `powr inspect`.** Add `src/powr/ownership/working_style.py` measuring harness/context engineering (Claude, Cursor, Copilot, Codex, Windsurf instructions, reusable skills, MCP configs, automated AI review policies), deterministic quality/safety guardrails (secret scanners, linters, CI/release workflows, test co-change), architectural specs/handoffs, system-layer breadth, and solo-vs-team collaboration context. Expose zero-config `powr inspect --repo PATH` emitting `powr-dossier/1` JSON directly from any local git repo without requiring `~/.powr/config.toml`.

### Sprint 2 — Problem-First JD Translator, Ontological Matcher & ATS Kill-Shot

- **2.1 Problem-First JD Translator & Wishlist BS Detector (`powr check-jd`).** Deterministic parser turning any pasted job posting or plain-English problem into `powr-problem-spec/1` with impossible asks, diagnostic role corrections, working-style levers, and required compensation/budget range. Validated on 15–25 real public JDs.
- **2.2 AI-Native Matcher & Keyword-ATS Baseline (`powr match`).** Match `powr-dossier/1` against `powr-problem-spec/1` using family distances and working-style levers with typed explanations and zero composite score—side-by-side against a plain keyword-matching ATS baseline.
- **2.3 Explain-Your-Work Interview Brief.** Generate 2–3 neutral architectural prompts from deterministic recent unit facts (Tier-1 links from `src/powr/durability/cascades.py`, high 21-day rework units, major structural changes, and core owned subsystems from `src/powr/durability/metrics.py` and `src/powr/ownership/doa.py`); strictly human-only isolation.
- **2.4 Multi-persona calibration & public OSS spot-check.** Validate working-style signals on 10–15 diverse public OSS repos (AI-native, team backend/data/infra/frontend, solo indie) and locally on a private core-domain profile (kept strictly in `~/.powr`, never published). Build the four canonical demo personas—a purely synthetic **Domain-Mastery AI-Native Architect** (calibrated locally without exposing private repos), a **Disciplined Builder in an Unfamiliar Domain** (grounded directly in this public `gata-resume` repo), a **Hands-On Specialist**, and an **Unharnessed Solo Vibe Coder / Keyword Stuffer**—for automated tests and the public demo.

### Sprint 3 — $0 Client-Side Decentralized Web App (GitHub Pages)

- **3.1 Static zero-backend web app (`site/`).** Clean HTML/CSS + vanilla ES modules powered by `ontology.json` exported from `rules/*.toml` (cross-language parity tested against Python):
  - **ATS vs. `powr` Kill-Shot:** 3 one-click real-world scenarios showing Keyword ATS getting fooled while `powr` surfaces the honest builder + interview prompts.
  - **Live JD BS Detector & Spec Builder:** Paste any real JD in-browser → instant impossible asks, diagnostic role correction, interactive Working-Style Lever sliders, comp range → download `problem-spec.json`.
  - **Local Dossier Dropzone:** Drop your own local `dossier.json` → 100% in-browser private matching + shareable AI-Native Working-Style Card (zero uploads, $0 server cost).

### Sprint 4 — Vision Lock & Launch Package

- **4.1 Frozen v1 JSON Schemas.** Add `schemas/powr-dossier-v1.schema.json` and `schemas/powr-problem-spec-v1.schema.json` enforced in `pytest` (locking no-composite-score and typed-fact axioms).
- **4.2 Contributor Rails & Launch README.** Add `CONTRIBUTING.md` (5-minute additive PR guides for technologies, release dates, role diagnostics, and coding-agent log parsers + explicit protocol axioms) and update `README.md` around the 30-second Kill-Shot and zero-config quickstart.

### Post-Launch Milestone 5 — Sealed Per-Unit Tags & Zero-Leak Org Confirmation

- **5.1 Per-unit technology tags & clone upgrade.** Write `unit_tech` tags into newly sealed unit leaves (`build_unit_records` in `src/powr/durability/metrics.py`) without rewriting earlier sealed epochs, and evaluate enabling Type-2/Type-3 clone kinds in `src/powr/durability/duplication.py` (versioned in `CONFIG_ID`).
- **5.2 Deterministic recompute check & signed factual confirmation.** Recompute git-verifiable figures at a pinned `head_sha` and `observed_at` (accounting for merge/squash/rebase), separating self-reported AI logs, and store the reviewer's signed confirmation beside the seal (`src/powr/seal/keys.py`, `src/powr/seal/sdjwt.py`).
- **5.3 Org-hosted GitHub Action / container.** Reusable GitHub Action so client organizations confirm fractional or team work inside their own GitHub boundary for $0 without private code leaving their repo.
- **5.4 Optional PR-comprehension check (CI/CD learning gate).** An optional GitHub Action / local CLI that reviews a PR diff and asks the author 3–4 architectural, blast-radius, and failure-mode questions (with teaching feedback on gaps) before requesting human review or merging—useful standalone for learning what AI agents ship, and optionally recordable as an extra signal/standing lever alongside proof-of-work commits.

### Post-Launch Milestone 6 — Decentralized Openings Feed, Reciprocal Loop & Blind RL Calibration

- **6.1 Decentralized openings feed & lightweight participation ledger.** PR-validated static JSON openings feeds (Homebrew-tap style on GitHub Pages) plus non-monetary tracking of confirmations and timely accept/reject decisions with typed reasons.
- **6.2 Blind pairwise RL calibration.** Anonymized `(typed capability profile, typed problem spec)` pairs with planted gold pairs and ground-truth org outcomes—giving new grads and solo builders an on-ramp while generating human-reviewed PR proposals to tune ontology distances and matching weights.

## Parked

Set aside because it adds friction or infrastructure not needed to prove the core protocol. Each can be revisited if real adoption demands it.

- **Third-party hosted GitHub App reading private code.** Replaced by an org-hosted GitHub Action / container so private code never leaves the client's boundary.
- **On-chain Ethereum/EAS timestamps and mainnet.** Off-chain signed chains already verify; on-chain writes add wallet friction without improving hiring signal.
- **Cryptographically frozen job requirements.** Teams legitimately refine criteria as they learn; transparency at intake matters more than locking specs forever.
- **SSH device-key countersigned spend tokens and Privacy Pass / RLN anonymous nullifiers.** Revisit only if a live multi-organization directory faces real spam or privacy-preserving rate-limiting needs.
- **zkTLS proof generation and verification.** Attachment and hash checking remain in `src/powr/seal/zktls.py`; end-to-end generation is deferred.
- **Hosted directory of openings and multi-user RL pooling server.** Local files and CLI workflows first.
- **Revocation list (Bitstring Status List) and key rotation/recovery.** Needed before large-scale live deployment, not for proving the protocol.
- **Pull-request maturity metric.**
- **Log parsers for additional coding assistants.** Claude Code first; architecture remains pluggable.
- **TEE-signed inference receipts** for non-self-reported AI cost telemetry.
- **Red-team run against a live screening model.** Prompt-injection invariance tests already pass deterministically; re-run against live models once optional LLM JD drafting is added.
- **Automatic scheduled monthly sealing.** Manual `powr seal` for now; automation comes once regular users depend on timely monthly epochs.

## Open questions

- **SDK wrapper indirection in `src/powr/ownership/fingerprint.py`.** Direct import-bound AST detection misses engineers who consume a technology through an internal wrapper module (`from app.db import query`). What lightweight graph or module-level propagation closes that gap without reintroducing false credit for merely working near a library?
- **Calibrating working-style reference ranges.** What public open-source repositories should anchor low / typical / high ranges for durability, harness investment, and system breadth so anyone can reproduce the baseline?
- **Anti-gaming once live.** When the reciprocal loop moves beyond local demos, what stops rubber-stamp rejections to meet deadlines, fake postings to farm standing, or reciprocal confirmation rings?
- **Open-source ontology governance.** Pull requests will grow technology families, release dates, and problem diagnostics—what review criteria and test cases keep the shared ontology clean as contributors add stacks?
- **Legal review before multi-party deployment.** Refusing to emit composite scores, keeping applicants in control of their own dossiers, and keeping hiring decisions human reduces exposure under theories like *Kistler v. Eightfold AI* (FCRA/ICRAA consumer-report claims), but employment-law review is still required before operating a live matching service.
- **GitHub Actions OIDC attestation upgrade.** Using `id-token: write` / `actions/attest` can cryptographically bind confirmations to an exact workflow and repository, though private-repo artifact attestations currently require GitHub Enterprise Cloud; keep reviewer-signed confirmations as the universal default.

## Sealing reminder

A month closes 22 days after it ends, so that every 21-day window in it is complete. It is flagged as sealed late if it is sealed more than 14 days after closing. `powr seal` seals every closed month that is not yet sealed. Evidence can only be produced while access to the repository remains, so a record that is not sealed before access ends is lost.
