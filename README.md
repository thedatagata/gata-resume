# powr

## Why this is worth working on

- **The problem is structural.** Applying now costs nothing, so resumes as free text have stopped carrying information. Something has to replace them, and both sides are unhappy enough to try alternatives.
- **The core idea holds without the machinery.** Work out what someone can do from what they did, work out what a company needs from the problem it describes, and match the two in a shared vocabulary. That stays sound even if the credits, sealing and blockchain pieces all change.
- **It pays off for you even at long odds.** As a marketplace that changes hiring, the odds are long, and the reason is employer adoption, not the concept. But the building is itself the kind of evidence the project argues for, and what you learn along the way is useful whether or not it becomes a product.

Where this is heading, and what gets built next, is in [ROADMAP.md](ROADMAP.md).

## What exists today

A résumé that can be checked. `powr` measures what a developer actually shipped, from their own git history and AI-agent logs, and seals the result into a chain of signed monthly credentials that a hiring team or an AI screening agent can verify without trusting the developer, and without seeing private code.

It does not try to prove a human typed the code. Most code is written with AI now. It measures the things that still separate good engineering from fast typing:

| Question | How it is measured |
|---|---|
| Does the code last? | Share of added lines rewritten within 14 and 21 days, followed forward per pull request |
| Was it copy-paste? | Clones that did not exist before the pull request, on the lines it added |
| Did it need fixing? | Reverts and fix pull requests linked back to what they repaired |
| What did the AI cost? | Tokens per pull request at published list prices, plus the cost of its later fixes |
| Do you own the technology, or just work near it? | Commit share, Degree of Authorship and active quarters per technology, credited only where your added lines use what the file imports |
| Did it ship? | Production deployments and release runs that contain your merges |

## What is proven, and what is not

| Claim | Basis | Limit |
|---|---|---|
| The record is unaltered, in order, with no month missing | Ed25519 signature; each credential names the hash of the one before | Withheld *newest* months look like a short chain; the verifier reports when the next one was due |
| The record existed by a given time | OpenTimestamps (Bitcoin); EAS attestation on Base | A month sealed long after it closed is marked `sealedRetroactively` |
| The figures for a public repository are right | Anyone can re-run the pinned analyzer and compare unit records against the sealed Merkle root | Only for repositories the verifier can read |
| The figures for a private repository are right | Self-attested and sealed | Not independently checkable without a countersignature or a web proof |
| A fix was caused by an earlier change | Tier 1: explicit revert or reference. Tier 2: blame-based (SZZ) | Tier 2 has a published error rate near 12%, and misses fixes that only add lines |
| AI token spend is complete | Local agent logs, deduplicated | Sessions that were never logged, or logs already deleted, are invisible |

Rates are always published with their numerators and denominators. There is no composite score.

## How it works

```
git history, pull requests, agent session logs          (stay on your machine)
        │
   ingest ──► units (merged PRs and direct pushes), turns, attribution
        │
   analyze ──► rework, duplication, fix cascades, amortized AI cost      (monthly epochs)
   ownership ─► technology table, shipping signals
        │
   seal ──► one signed, selectively disclosable credential per month, chained
        │       anchors: OpenTimestamps, EAS on Base
        │
   present ─► a bundle with only the disclosures you choose
        │
   verify / serve / publish ──► CLI verifier, read-only MCP server, static site
```

Private inputs and outputs live in a vault (`~/.powr`), never in this repository. The config file there names your repositories and identities; see `config.example.toml`.

## Quick start

```bash
uv sync
cp config.example.toml ~/.powr/config.toml     # then edit it
uv run powr doctor                             # tools, flags, log retention
uv run powr archive  --profile private         # copy agent logs into the vault
uv run powr ingest   --profile private
uv run powr analyze  --profile private
uv run powr ownership --profile private
uv run powr seal     --profile private         # signs and timestamps closed months
uv run powr anchor-eas --profile private       # off-chain attestations; add --timestamp once the wallet is funded
uv run powr present  --profile private --out /tmp/bundle
uv run powr verify   /tmp/bundle
uv run powr serve    --bundle /tmp/bundle      # MCP server over stdio
```

Keep your agent logs. Claude Code deletes transcripts after 30 days unless `cleanupPeriodDays` is raised in `~/.claude/settings.json`; `powr doctor` checks this.

## Method notes

- **Units.** A unit is a merged pull request, or a commit pushed straight to the default branch. Direct pushes are counted, not hidden.
- **Lines that count.** Code and configuration only. Data, lockfiles, generated files, documentation, blank lines, comment-only lines and punctuation-only lines are excluded. Rules: `src/powr/durability/lines.py`.
- **Rework.** For each unit, the exact lines it added are followed along the default branch. A line gone within the window was reworked, by the same author (self) or someone else (third party). Rewrites by a change titled as a refactor are reported separately. A window is complete when it ended before the repository was last fetched.
- **Attribution of AI sessions.** Sessions are tied to pull requests by the paths and commands in their tool calls, not by the branch name in the log, because sessions often start in a main clone while the work happens in a worktree. Spend that maps to no merged pull request is reported as unmerged-branch work or overhead.
- **Ownership.** For code, a technology is credited only when the file imports its SDK *and* the developer's added lines refer to a name bound by that import. For configuration, each change is classed as structural (the shape of the document changed) or leaf (only values changed). Rules: `rules/default.toml`.
- **Absent signals.** A repository with no CODEOWNERS file or no recorded deployments yields `null` with a reason, never zero.
- **Agent-safe delivery.** Tool results and published claims contain numbers, booleans, timestamps, hashes and closed-vocabulary identifiers. Untrusted repository text (commit messages, branch names, file names) is never copied into an output, tool inputs are validated and never echoed, and a final filter rejects any string that is not identifier-shaped.

## Tests

```bash
uv run pytest
```

Every test runs against a synthetic repository built by `tests/fixtures/make_fixture_repo.py`, with known rework, clones, reverts, an owned technology and a tangential one. The same history is also built with prompt-injection payloads planted in commit messages, pull request text, branch names, file names (including zero-width characters), a code comment and an author name; the tests require identical measurements and no trace of the payloads in any delivered artifact.

## Status

This is a proof of concept. Working: ingestion, attribution, durability, ownership, shipping signals, sealing, OpenTimestamps, off-chain EAS attestation chain, presentation and verification, MCP server, site builder with leak check.

Not done yet:

- On-chain EAS timestamp (`multiTimestamp`): implemented, needs a funded wallet.
- zkTLS: `powr` can attach and hash-check a proof made with TLSNotary or Reclaim; it does not generate or verify one.
- Revocation list (Bitstring Status List) and pull-request maturity are not implemented.
- Only Claude Code logs are parsed. Clone detection is exact clones only.
- The red-team suite proves that injected and clean histories produce identical outputs; it does not query a live screening model.

[ROADMAP.md](ROADMAP.md) has the full status by phase, the order for finishing these, and the direction after v1.

## What changed when the design met a real workflow

- Joining sessions to pull requests by branch name failed outright; path and command evidence was needed.
- Default log retention had already deleted most of the telemetry the design assumed would exist.
- None of the governance signals the design leaned on (CODEOWNERS, GitOps overlays, signed policy) existed, so shipping is measured from deployments and release runs instead.
- Explicit fix references were rare, so most cascade links are heuristic and labelled as such.
- A dormant repository never "matured" under a commit-based clock; windows have to be measured against when the repository was last observed.

## License

Copyright (C) 2026 thedatagata

powr is free software, licensed under the GNU Affero General Public License, version 3 only (`AGPL-3.0-only`). See [LICENSE](LICENSE).

You may run, study, change and share it, including at a company and for hiring. If you distribute it, or run a modified version as a service that other people use over a network, you must make the source of your version available to them under the same license.
