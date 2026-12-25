"""Attach a zkTLS (web proof) to a sealed chain.

A zkTLS proof shows that a response really came from a named HTTPS server while hiding
the parts you choose, such as the authorization header. Here its purpose is narrow: to
let a third party confirm activity totals for private repositories straight from the
forge, instead of taking the developer's word.

powr does not generate these proofs. Generating one needs either a TLSNotary prover and
an independent notary, or a Reclaim application id and secret; both are set up by the
developer. This module records a proof produced that way next to the chain and reports
it during verification. powr checks the file's hash; checking the proof itself is done
with the provider's own verifier, and the report says so.

Until a proof is attached, private-repository figures in a credential are self-attested
and sealed, which is what the credential's telemetry assurance level states.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from powr.config import Profile, vault
from powr.seal.epoch import epoch_dir, sealed_epochs

PROVIDERS = ("tlsnotary", "reclaim")

# The request a proof should cover: counts only, no repository names. Reveal just the
# numbers under data.viewer.contributionsCollection and redact the Authorization header.
GITHUB_TOTALS_ENDPOINT = "api.github.com/graphql"
GITHUB_TOTALS_QUERY = (
    "query($from: DateTime!, $to: DateTime!) { viewer { contributionsCollection(from: $from, to: $to) { "
    "restrictedContributionsCount totalCommitContributions totalPullRequestContributions "
    "totalPullRequestReviewContributions } } }"
)
CLAIM_TYPES = ("github_contribution_totals", "provider_usage_total")


def attach(profile: Profile, proof: Path, provider: str, claim_type: str) -> dict:
    """Store ``proof`` in the vault and reference it from the newest sealed epoch."""
    if provider not in PROVIDERS or claim_type not in CLAIM_TYPES:
        raise SystemExit(f"provider must be one of {PROVIDERS} and claim type one of {CLAIM_TYPES}")
    epochs = sealed_epochs(profile)
    if not epochs:
        raise SystemExit("nothing is sealed for this profile")
    digest = hashlib.sha256(proof.read_bytes()).hexdigest()
    store = vault() / "epochs" / profile.name / "zktls"
    store.mkdir(parents=True, exist_ok=True)
    name = f"{claim_type}-{digest[:16]}{proof.suffix or '.proof'}"
    shutil.copy2(proof, store / name)
    anchors_file = epoch_dir(profile, epochs[-1]) / "seal" / "anchors.json"
    anchors = json.loads(anchors_file.read_text()) if anchors_file.exists() else {}
    entry = {"provider": provider, "claimType": claim_type, "proofSha256": digest, "file": name,
             "targetEndpoint": GITHUB_TOTALS_ENDPOINT if claim_type == "github_contribution_totals" else None}
    proofs = [p for p in anchors.get("zktlsProofs", []) if p["proofSha256"] != digest] + [entry]
    anchors["zktlsProofs"] = proofs
    anchors_file.write_text(json.dumps(anchors, indent=2, sort_keys=True) + "\n")
    return {"epoch": epochs[-1], **entry}


def check(bundle_epoch_dir: Path, anchors: dict) -> list[tuple[bool | None, str, str]]:
    """Report attached proofs for a verification report."""
    out: list[tuple[bool | None, str, str]] = []
    for p in anchors.get("zktlsProofs", []):
        f = bundle_epoch_dir / p["file"]
        if not f.exists():
            out.append((None, f"zkTLS proof referenced but not included ({p['claimType']})", p["provider"]))
            continue
        ok = hashlib.sha256(f.read_bytes()).hexdigest() == p["proofSha256"]
        out.append((ok, f"zkTLS proof file matches its recorded hash ({p['claimType']})", p["provider"]))
        if ok:
            out.append((None, "zkTLS proof contents are not checked here", f"verify with the {p['provider']} verifier"))
    return out
