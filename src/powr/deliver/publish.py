"""Build the public site for a public profile, and refuse if anything private leaks into it.

The site is static: a DID document, a JSON Resume with typed proof-of-work pointers, an
``llms.txt`` index, and the presentation bundle a verifier needs. It is built only from
a profile whose repositories are public. Before anything is written, every file is
scanned (including the decoded contents of credentials) for strings that belong to
private profiles; a single hit stops the build.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from powr.config import Config, Profile, vault
from powr.deliver.mcp_server import build_server, tool_schema_sha256
from powr.seal import keys
from powr.seal.epoch import KEY_NAME, epoch_dir, present, sealed_epochs
from powr.util import connect

JSON_RESUME_SCHEMA = "https://raw.githubusercontent.com/jsonresume/resume-schema/v1.0.0/schema.json"
# Mined names that are ordinary words would flag harmless text; these are never treated as private.
GENERIC = {"main", "master", "develop", "development", "production", "staging", "release", "claude", "github",
           "github-actions[bot]", "codegen-sh[bot]", "incognito"}


def did_web(base_url: str) -> str:
    u = urlparse(base_url)
    parts = [u.netloc.replace(":", "%3A"), *[p for p in u.path.split("/") if p]]
    return "did:web:" + ":".join(parts)


def leak_terms(cfg: Config) -> list[str]:
    """Strings that identify private work: configured terms plus names mined from private profiles."""
    terms = set(cfg.deny_terms)
    for prof in cfg.profiles.values():
        if prof.visibility == "public":
            continue
        for r in prof.repos:
            terms.update({r.slug, r.slug.split("/")[0]})
            if len(r.key) >= 8:
                terms.add(r.key)
        if prof.workspace_root:
            terms.add(str(prof.workspace_root))
        terms.update(s.name for s in prof.session_sources)
        if prof.db_path.exists():
            con = connect(prof.db_path, read_only=True)
            queries = (
                "SELECT DISTINCT head_ref FROM units WHERE length(head_ref) >= 10 AND regexp_matches(head_ref, '[/_-]')",
                "SELECT DISTINCT ticket FROM units WHERE ticket IS NOT NULL",
                "SELECT DISTINCT dir FROM attribution WHERE dir IS NOT NULL AND length(dir) >= 10",
                "SELECT DISTINCT author FROM units WHERE actor = 'other' AND length(author) >= 6",
                "SELECT DISTINCT author_name FROM unit_commits WHERE actor = 'other' AND length(author_name) >= 6",
            )
            for q in queries:
                try:
                    terms.update(row[0] for row in con.execute(q).fetchall())
                except Exception:  # noqa: BLE001 - a missing table just means nothing to mine
                    pass
            con.close()
    return sorted(t for t in terms if t and t.lower() not in GENERIC)


def _decoded(text: str) -> str:
    """Decode every base64url segment of a JWT or SD-JWT so its contents can be scanned."""
    out = []
    for part in text.replace("~", ".").split("."):
        try:
            out.append(keys.b64url_decode(part.strip()).decode("utf-8"))
        except Exception:  # noqa: BLE001 - not every segment is text (signatures)
            continue
    return "\n".join(out)


SHORT_TERM_LIMIT = 8


def compile_term_matcher(term: str) -> re.Pattern[str]:
    """Compile a case-insensitive matcher; short terms require alphanumeric boundaries."""
    low = term.lower()
    escaped = re.escape(low)
    if len(low) < SHORT_TERM_LIMIT:
        left = r"(?<![a-z0-9])" if low[0].isalnum() else ""
        right = r"(?![a-z0-9])" if low[-1].isalnum() else ""
        return re.compile(f"{left}{escaped}{right}")
    return re.compile(escaped)


def find_term_hits(lower_text: str, matchers: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    """Return every term whose compiled matcher fires on ``lower_text``."""
    return [term for term, pat in matchers if pat.search(lower_text)]


def leak_check(site: Path, terms: list[str]) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    matchers = [(t, compile_term_matcher(t)) for t in terms if t]
    if not matchers:
        return hits
    for f in sorted(p for p in site.rglob("*") if p.is_file()):
        try:
            raw = f.read_bytes()
        except OSError:
            continue
        if f.suffix not in (".sdjwt", ".jwt") and b"\x00" in raw[:4096]:
            continue
        text = raw.decode("utf-8", errors="replace")
        if f.suffix in (".sdjwt", ".jwt"):
            text += "\n" + _decoded(text)
        rel = f.relative_to(site).as_posix()
        hay = (rel + "\n" + text).lower()
        hits += [(rel, term) for term in find_term_hits(hay, matchers)]
    return hits


def _rollups(profile: Profile, mcp) -> dict:
    import asyncio

    from fastmcp import Client

    async def call() -> dict:
        async with Client(mcp) as c:
            return (await c.call_tool("get_verified_pow_summary", {})).data

    return asyncio.run(call())


def build_site(cfg: Config, profile: Profile, out: Path, base_url: str) -> dict:
    if profile.visibility != "public":
        raise SystemExit(f"profile {profile.name!r} is {profile.visibility}; only public profiles can be published")
    epochs = sealed_epochs(profile)
    if not epochs:
        raise SystemExit("nothing is sealed for this profile; run `powr seal` first")
    out.mkdir(parents=True, exist_ok=True)
    unit_ids = []
    for e in epochs:
        unit_ids += [x["record"]["unit_id"] for x in json.loads((epoch_dir(profile, e) / "seal" / "leaves.json").read_text())]
    bundle = out / "bundle"
    present(profile, bundle, disclose=["organization", "repositories", "asOfCommits", "sessionSpend"], unit_ids=unit_ids)

    key = keys.load_or_create(KEY_NAME)
    key_did, web_did = keys.did_key(key), did_web(base_url)
    (out / "did.json").write_text(json.dumps({
        "@context": ["https://www.w3.org/ns/did/v1", "https://w3id.org/security/suites/jws-2020/v1"],
        "id": web_did,
        "alsoKnownAs": [key_did],
        "verificationMethod": [{"id": f"{web_did}#key-1", "type": "JsonWebKey2020", "controller": web_did,
                                "publicKeyJwk": keys.jwk(key)}],
        "assertionMethod": [f"{web_did}#key-1"],
        "authentication": [f"{web_did}#key-1"],
    }, indent=2) + "\n")

    mcp = build_server(bundle)
    schema_sha = tool_schema_sha256(mcp)
    summary = _rollups(profile, mcp)
    chain = json.loads((bundle / "chain.json").read_text())["epochs"]
    basics_file = vault() / "resume-basics.json"
    basics = json.loads(basics_file.read_text()) if basics_file.exists() else {}
    resume = {
        "$schema": JSON_RESUME_SCHEMA,
        **basics,
        "meta": {"canonical": f"{base_url}/resume.json", "version": "v1.0.0"},
        "custom": {
            "verifiableProofOfWork": {
                "did": web_did,
                "didKey": key_did,
                "didDocumentUrl": f"{base_url}/did.json",
                "chainIndexUrl": f"{base_url}/bundle/chain.json",
                "latestEpoch": chain[-1]["epoch"],
                "latestEpochRootSha256": chain[-1]["root"],
                "latestEpochCredentialUrl": f"{base_url}/bundle/{chain[-1]['epoch']}/credential.sdjwt",
                "mcpSchemaSha256": schema_sha,
                "rollups": {k: summary[k] for k in ("chainVerified", "epochCount", "firstEpoch", "lastEpoch",
                                                    "retroactivelySealedEpochs", "telemetryAssuranceLevel", "totals",
                                                    "majorTechnologies")},
            }
        },
    }
    (out / "resume.json").write_text(json.dumps(resume, indent=2) + "\n")
    empty = sum(1 for e in chain if not json.loads((epoch_dir(profile, e["epoch"]) / "seal" / "leaves.json").read_text()))
    (out / "llms.txt").write_text(f"""# Developer proof-of-work profile

> A sealed, machine-verifiable record of code durability and technology ownership. Every figure is a typed value inside a signed credential. This file holds pointers and identifiers only.

## Identity

- DID (web): {web_did}
- DID (key): {key_did}
- DID document: {base_url}/did.json

## Data

- JSON Resume with typed pointers: {base_url}/resume.json
- Credential chain index: {base_url}/bundle/chain.json
- Sealed monthly epochs: {chain[0]['epoch']} to {chain[-1]['epoch']} ({len(chain)} sealed, {empty} with no activity)
- Latest credential: {base_url}/bundle/{chain[-1]['epoch']}/credential.sdjwt
- Unit records with Merkle inclusion proofs: {base_url}/bundle/unit-proofs.json

## Verification

- Verifier command: `powr verify <bundle directory>`
- Checks: issuer signature, selective disclosures, month continuity, chain links, timestamp digest, unit inclusion proofs
- MCP tool schema SHA-256: {schema_sha}
- MCP tools: get_verified_pow_summary, query_technology_ownership, get_durability_and_efficiency, verify_epoch_cryptography

## Scope of the proof

- Proven by signature and timestamp: the credentials are unaltered, in order, with no month missing, and existed by their timestamps.
- Reproducible from the public repository: rework, duplication, fix cascades and ownership figures.
- Heuristic: blame-based fix links (published error rates near 12 percent).
- Self-attested: AI token telemetry.
""")
    (out / "robots.txt").write_text("User-agent: *\nAllow: /\n")
    hits = leak_check(out, leak_terms(cfg))
    return {"site": str(out), "files": sum(1 for p in out.rglob("*") if p.is_file()), "did": web_did,
            "epochs": len(chain), "unit_proofs": len(unit_ids), "mcp_schema_sha256": schema_sha,
            "leak_hits": [{"file": f, "term": t} for f, t in hits]}


def publish(cfg: Config, profile: Profile, out: Path, base_url: str, dry_run: bool) -> dict:
    """Build into a scratch directory, leak-check, and only then move into place."""
    scratch = Path(tempfile.mkdtemp(prefix="powr-site-"))
    try:
        result = build_site(cfg, profile, scratch / "site", base_url)
        result["site"] = str(out)
        result["dry_run"] = dry_run
        result["written"] = False
        if result["leak_hits"]:
            result["refused"] = "private strings found in the site; nothing was written"
        elif not dry_run:
            if out.exists():
                shutil.rmtree(out)
            shutil.copytree(scratch / "site", out)
            result["written"] = True
        return result
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
