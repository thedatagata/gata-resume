# `powr`: System Architecture, Data Flow, Cost Model & Ontological Brain Design

---

## 0. What `powr` Actually Is (Not an "NFT Resume")

`powr` is an open-source **Git-native engineering profile and problem-matching knowledge graph**. It turns real repository history into structured evidence and translates messy hiring problems into matching engineering capabilities—with zero black-box scores and zero leaked private code.

The cryptographic signing layer (`Ed25519`, `SD-JWT`, Merkle roots) is quiet infrastructure—like HTTPS or `git commit -S`—used solely so a reviewer or screening tool can verify a bundle was not altered after generation. There are no coins, no NFTs, and no required blockchain transactions.

---

## 1. End-to-End User & System Process Flow

```mermaid
sequenceDiagram
    actor Eng as Engineer (Candidate)
    participant CLI as powr CLI (Local Laptop)
    participant Vault as Local Vault (~/.powr)
    participant OrgCI as Org GitHub Action (Optional)
    participant Web as Static Web App (GitHub Pages - $0)
    actor HM as Hiring Manager

    Note over Eng,Vault: 1. SUPPLY SIDE — Runs 100% locally. Private code never leaves laptop.
    Eng->>CLI: powr inspect --repo <path> (or full ingest -> analyze -> ownership -> seal)
    CLI->>Vault: Reads local git bare mirror + optional Claude JSONL logs
    CLI->>Vault: Computes durability, structural ownership, harness/guardrails, breadth -> DuckDB
    CLI-->>Eng: Outputs dossier.json (powr-dossier/1) + optional signed bundle

    Note over Eng,OrgCI: 2. OPTIONAL FACT CONFIRMATION — Zero-leak inside org boundary.
    Eng->>OrgCI: Requests factual confirmation at handoff (pinned head_sha + observed_at)
    OrgCI->>OrgCI: Recomputes git metrics inside org repo (code never leaves GitHub)
    OrgCI-->>Eng: Reviewer signs confirmation.json (facts only, not an opinion)

    Note over HM,Web: 3. DEMAND SIDE — Runs in browser JS or local CLI ($0 backend).
    HM->>Web: Pastes messy JD OR plain-English problem statement
    Web->>Web: Extracts technologies, flags impossible asks & role misdiagnoses via Ontology Graph
    HM->>Web: Adjusts working-style levers + required comp range
    Web-->>HM: Outputs problem-spec.json (powr-problem-spec/1)

    Note over Eng,HM: 4. MATCHING & INTERVIEW PREP — Auditable, zero composite score.
    Eng->>Web: Drops local dossier.json (stays in browser memory, zero upload) OR sends bundle
    Web->>Web: Runs Ontological Matcher + side-by-side Keyword ATS comparison + Explain-Your-Work brief
    Web-->>HM: Shows typed fit/gaps, family distances, working-style profile & 3 interview prompts
    HM->>Eng: Conducts human interview armed with real architectural questions
```

---

## 2. Full System Architecture & Data Flow

```mermaid
flowchart TB
    subgraph Laptop["Engineer's Machine ($0 — Private Boundary)"]
        GIT["Local Git Clones\n(Private or Public Repos)"]
        LOGS["Optional Agent Logs\n(Claude Code JSONL)"]
        CLI["powr Python CLI\nTree-sitter · DuckDB · jscpd · Ed25519"]
        VAULT["~/.powr/ Vault (NEVER pushed)\n- mirrors/*.git\n- tables/*.duckdb\n- raw/claude/*.jsonl\n- epochs/YYYY-MM/seal/"]
        DOSSIER["Exported Artifacts (Safe to Share)\n- dossier.json (powr-dossier/1)\n- bundle/ (SD-JWT + Merkle proofs)\n- Read-only MCP Server (stdio)"]

        GIT --> CLI
        LOGS --> CLI
        CLI <--> VAULT
        VAULT --> DOSSIER
    end

    subgraph Repo["Public GitHub Repo ($0 — Shared Source of Truth)"]
        RULES["rules/\n- default.toml (AST imports)\n- technologies.toml (families, dates, distances)\n- problems.toml (problem classes, diagnostics)"]
        GRAPH["graph/ (Next Evolution: The Brain)\n- capabilities + edges (Parquet / JSON)\n- Built from public OSS + JD + Registry APIs"]
        SCHEMAS["schemas/\n- powr-dossier-v1.schema.json\n- powr-problem-spec-v1.schema.json"]
        RULES --> EXPORT["Compiled ontology.json\n(Single source of truth for Python & JS)"]
        GRAPH --> EXPORT
    end

    subgraph Pages["GitHub Pages Static Web App ($0/mo — Zero Backend)"]
        EXPORT --> APP["Browser App (HTML / CSS / ES Modules)"]
        APP --> KILL["ATS vs. powr Kill-Shot Demo"]
        APP --> JDBS["Live JD BS Detector & Spec Builder"]
        APP --> MATCHER["Local Dossier Dropzone & Matcher\n(Runs 100% in browser RAM)"]
        DOSSIER -.->|"Drag & drop locally\n(no network upload)"| MATCHER
    end

    subgraph Org["Hiring Org Boundary ($0 to powr)"]
        ACTION["Org-Hosted GitHub Action\n(Recompute + Reviewer Sign)"]
        OPENING["problem-spec.json\n(Hosted in org repo or PR-validated feed)"]
        ACTION -.->|"Signed confirmation.json"| DOSSIER
        OPENING -.-> APP
    end
```

---

## 3. Data Capture, Privacy & Storage Inventory

Every piece of data has a strict boundary so private source code, client names, and raw prompts never leak:

| Data Item | What Is Captured | Where It Lives | Leaves Laptop? | Technologies Used |
|---|---|---|---|---|
| **Git bare mirrors** | Full commit graph, diffs, file blobs for analysis | `~/.powr/mirrors/*.git` | **Never** | `git` CLI |
| **Agent session logs** | Token counts, timestamps, tool file paths & worktree commands (**prompt prose & code discarded**) | `~/.powr/raw/claude/` → `tables/*.duckdb` | **Never** | Python JSONL parser + DuckDB |
| **Analysis tables** | Units (PRs/direct pushes), 14d/21d rework, clones, cascades, DOA, `unit_tech`, working style | `~/.powr/tables/<profile>.duckdb` | **Never** | DuckDB, `tree-sitter`, `jscpd` |
| **Sealed monthly epochs** | Salted Merkle root of unit records + Ed25519 SD-JWT + hash chain + optional `.ots` proof | `~/.powr/epochs/<profile>/YYYY-MM/seal/` | Only chosen disclosures via `present` | `cryptography` (Ed25519), SHA-256, OpenTimestamps |
| **`dossier.json` (`powr-dossier/1`)** | Typed numbers, closed-vocab tech IDs, families, layers, harness/guardrail counts, solo/team flags | User's chosen path (or shared with hiring team) | **Opt-in only** (zero repo text, passes `sanitize.enforce`) | Python JSON + sanitizer |
| **`problem-spec.json` (`powr-problem-spec/1`)** | Inferred problems, diagnostics, impossible asks, tech families + max distances, levers, comp range | Local file, org repo, or PR-validated JSON feed | **Public / shared by org** | Python CLI or Browser JS |
| **Shared Ontology & Brain** | Technologies, families, capabilities, symptoms, release dates, pairwise distances, diagnostics | `rules/*.toml` + compiled `ontology.json` in GitHub repo | **Public open-source** | TOML, JSON, DuckDB/Parquet |
| **Org confirmation** | Fact digest recomputed at pinned `head_sha` + `observed_at` + reviewer role & signature | Stored beside seal (`confirmation.json`) | **Opt-in** (contains zero code/diffs) | GitHub Actions + Ed25519 |

---

## 4. Technology Stack & Cost Breakdown

### Mode A: Decentralized Launch Architecture — **$0 / month**

| Component | Technology | Monthly Cost | Why It Costs $0 |
|---|---|---|---|
| **Local Evidence Engine** | Python 3.12, DuckDB, `tree-sitter-language-pack`, `jscpd`, `cryptography`, `fastmcp` | **$0** | Runs on the engineer's laptop |
| **Interactive Web App** | Static HTML / CSS / Vanilla ES Modules hosted on **GitHub Pages** | **$0** | Free static hosting for public repos; matching runs in browser RAM |
| **Ontology & Brain Storage** | TOML / Parquet / JSON files committed to GitHub | **$0** | Version-controlled in Git; contributors improve it via PRs |
| **Org Work Confirmation** | Reusable **GitHub Action** running inside the *client's* repo | **$0** | Client's GitHub Actions runner pays the compute; code never leaves their org |
| **Decentralized Openings Feed** | Public GitHub repo + GitHub Action validator → GitHub Pages JSON | **$0** | Homebrew-tap model; PR merges validate schema & comp range |
| **Optional LLM JD Translation** | **BYOK** (user's own Anthropic/OpenAI key) or **local Ollama** | **$0** | User runs inference locally or with their own key |
| **Offline Brain Ingestion** | Python scripts + DuckDB running locally or on scheduled GitHub Actions | **$0** | Pulls from official free public JSON/YAML APIs |

### Mode B: Optional Scale-Up (Only If Traction Demands Hosted Services Later)

| Trigger | What You'd Add | Estimated Cost |
|---|---|---|
| Real multi-org directory with private applications & response SLAs | Edge API (Cloudflare Workers / Fly.io) + Postgres or Turso | **$5–$25 / month** |
| Hosted one-click LLM JD translator for non-technical recruiters | Rate-limited edge worker proxying a lightweight model | **$10–$30 / month** |
| Scheduled nightly OSS & JD ingestion at 100k+ scale | Scheduled GitHub Actions or single small VM | **$0–$10 / month** |

---

## 5. Building "The Brain": The Engineering Knowledge Graph & Translation Layer

Static `rules/*.toml` tables get `powr` off the ground cleanly with zero ML, catching explicit tool mentions, impossible asks, and known role misdiagnoses. To handle nuanced hiring-manager prose that names **symptoms instead of tools** (*"our exec dashboards never match billing, our production Postgres replica is overloaded by analyst queries, and we think we need a Data Scientist"*), the ontology grows into a **6-node Engineering Knowledge Graph**.

### The 6-Node Knowledge Graph Model

```mermaid
flowchart LR
    SYM["Hiring Symptom\n(e.g. 'Metrics disagree across BI tools',\n'Prod DB overloaded by analytics',\n'AI PRs breaking prod')"]
    PROB["Problem Archetype\n(e.g. 'raw_data_to_trusted_bi',\n'zero_to_one_data_platform',\n'production_agent_engineering')"]
    CAP["Engineering Capability\n(THE BRIDGE LAYER)\n- sql_lineage_and_testing\n- declarative_orchestration\n- analytical_warehouse_isolation\n- agent_harness_engineering"]
    TECH["Technology Node\n- dbt / SQLMesh\n- Dagster / Airflow / Prefect\n- DuckDB / BigQuery / Snowflake\n- Terraform / OpenTofu"]
    SIG["Git & Harness Evidence\n- Structural AST & config commits\n- Multi-quarter DOA\n- .coderabbit.yaml / .claude/skills/\n- CI contract & release workflows\n- Test co-change & 21d durability"]

    SYM -->|"INDICATES\n(weighted)"| PROB
    PROB -->|"REQUIRES\n(core / prerequisite)"| CAP
    TECH -->|"IMPLEMENTS\n(coverage weight)"| CAP
    SIG -->|"EVIDENCES\n(depth & recency)"| CAP
    SIG -->|"EVIDENCES"| TECH
    TECH <-->|"CO_OCCURS_WITH\n(learned from OSS)"| TECH
```

Hiring managers speak in **Symptoms & Problems**. Git histories speak in **Technologies & Structural Signals**. Both sides meet cleanly at **`Capability`** nodes—so an engineer who proved `declarative_orchestration` + `sql_lineage_and_testing` with `Dagster + dbt + DuckDB` matches a team whose problem requires those capabilities even if the team wrote `"Airflow + Snowflake"` or named no tools at all.

### How We Get the Data (5 Free, Official Public Sources — No Private Scraping)

You do **not** need private user accounts, LinkedIn scraping, or employee-to-title matching. Every dataset needed to populate and sharpen the Brain is exposed via official, free, public JSON/YAML feeds that a local Python + DuckDB batch script can ingest:

| # | Public Source | Exact Public Access Path ($0) | What the Brain Learns |
|---|---|---|---|
| **1** | **Public Open-Source Repos** | **GitHub REST/GraphQL API** (`gh api`, 5,000 req/hr) + **GH Archive** (`data.gharchive.org`) | Inspect manifests (`pyproject.toml`, `package.json`, `go.mod`, `*.tf`, `dbt_project.yml`, `.github/workflows/`, `CLAUDE.md`, `.cursorrules`) across thousands of OSS repos to compute real **`CO_OCCURS_WITH` tech distances** and **working-style reference ranges** |
| **2** | **Package Registries & Releases** | **PyPI JSON API** (`pypi.org/pypi/<pkg>/json`), **npm Registry** (`registry.npmjs.org/<pkg>`), **GitHub Releases API**, **CNCF Landscape** (`github.com/cncf/landscape`) | Authoritative **first-release dates** (scales impossible-ask checks to 500+ tools automatically), official categories, and successor/fork edges (`terraform -> opentofu`, `pandas -> polars`) |
| **3** | **Public Job Postings** | **Hacker News Algolia API** (`hn.algolia.com/api/v1/search` for *"Who is Hiring?"* threads — 10+ years of clean JSON posts) + public **Greenhouse/Lever** board JSON APIs (`boards-api.greenhouse.io/v1/boards/<slug>/jobs`) | Real hiring-manager **symptom phrasing**, alias vocabulary, title-vs-work misdiagnosis frequency, wishlist bloat baselines, and compensation bands by problem class |
| **4** | **Public Postmortems & Architecture Writing** | Curated public GitHub lists (e.g., `danluu/post-mortems`) and public engineering blog RSS feeds | High-signal **`Symptom -> Problem -> Prerequisite Capability`** edges distilled offline and reviewed via PR |
| **5** | **Community PRs & Blind RL Calibration** | Open-source GitHub PRs + post-launch anonymized pairwise judgments grounded against real org outcomes | Continuously refines distance weights, adds newly released tools, and fixes edge cases |

### The Hybrid Translation Layer

A proper ontological matcher strictly separates **natural-language understanding** from **candidate matching**:

```mermaid
flowchart LR
    PROSE["Messy Hiring Manager Prose\n(Untrusted Free Text)"] --> EXT["Stage 1: Structured Extraction\n(Deterministic Engine ALWAYS runs;\nOptional BYOK / Local Ollama LLM\nmaps prose -> ONLY valid Graph Node IDs)"]
    EXT -->|"Strict schema validation:\nrejects any ungrounded ID"| GRAPH["Stage 2: Deterministic Graph Engine\n- Traverses Symptom -> Problem -> Capability\n- Flags prerequisites & role misdiagnoses\n- Checks release dates for impossible asks\n- Expands capabilities -> equivalent tech families"]
    GRAPH --> SPEC["powr-problem-spec/1\n(Human-editable, transparent)"]
    SPEC --> MATCH["Stage 3: Deterministic Matcher\n- Matches Capability & Tech distances\n- Verifies structural depth (rejects superficial)\n- Evaluates Working-Style Levers\n- ZERO black-box score; 100% auditable path"]
```

- **Default offline mode ($0):** Deterministic parser (`src/powr/demand/translator.py`) runs with zero external calls.
- **Optional LLM grounding (BYOK / local Ollama):** Translates nuanced prose strictly into **existing Graph Node IDs** (cannot hallucinate tools or invent candidate scores).
- **Deterministic graph matching:** Candidate matching stays 100% deterministic, prompt-injection-proof, and score-free.

---

## 6. Phased Evolution of the Brain

1. **v0.2 Launch (Now — Sprints 1–4):** Ship the 80-technology / 9-problem-class ontology, `powr check-jd` / `powr match` / `powr demo`, the **$0 GitHub Pages Kill-Shot web app**, and frozen v1 JSON schemas.
2. **v0.3 — Public Registry & OSS Co-Occurrence Ingestion:** Local Python + DuckDB batch script pulling PyPI/npm/GitHub Releases + 2,000+ OSS manifests to compute data-driven tech distances and public working-style reference ranges.
3. **v0.4 — Capability Middle Layer + Optional BYOK/Ollama Grounding:** Add `rules/capabilities.toml` (~40–60 core capabilities) and optional `--llm` prose-to-node grounding on `powr check-jd`.
4. **v1.0 — HN/Public JD Corpus + RL Calibration Flywheel:** Batch-mine public *"Who is Hiring?"* archives to deepen symptom/diagnostic rules, paired with community PRs and blind pairwise RL calibration.
