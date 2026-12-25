"""Seal monthly epochs into a chain of signed, selectively disclosable credentials.

One credential per calendar month, from the first month with any activity to the last
month that has closed. A month closes ``CLOSE_AFTER_DAYS`` after it ends so the 21-day
stability windows of its units are complete. Each credential carries the root of the
previous one, so a missing month shows up as a broken chain; months with no activity are
sealed too, as empty epochs.

What a seal proves: the credential existed, unaltered, by the time of its timestamp, and
came from the holder of the signing key. What it does not prove: that the measurements
inside are right. An epoch sealed long after it closed is marked ``sealedRetroactively``
because its timestamp says nothing about when the work happened.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from powr import __version__
from powr.config import Config, Profile, vault
from powr.seal import keys, sdjwt
from powr.seal.canonical import leaf_hash, merkle_proof, merkle_root, sha256_hex
from powr.util import git, iso

CLOSE_AFTER_DAYS = 22
RETROACTIVE_AFTER_DAYS = 14
KEY_NAME = "default"
CONCEALED = ("organization", "repositories", "asOfCommits", "sessionSpend")
OTS = ["uvx", "--python", "3.12", "--from", "opentimestamps-client==0.8.0", "ots"]
PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _month_bounds(epoch: str) -> tuple[datetime, datetime]:
    y, m = int(epoch[:4]), int(epoch[5:7])
    start = datetime(y, m, 1, tzinfo=UTC)
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=UTC)
    return start, end


def _next_month(epoch: str) -> str:
    return _month_bounds(epoch)[1].strftime("%Y-%m")


def epoch_dir(profile: Profile, epoch: str) -> Path:
    return vault() / "epochs" / profile.name / epoch


def sealed_epochs(profile: Profile) -> list[str]:
    base = vault() / "epochs" / profile.name
    return sorted(d.name for d in base.iterdir() if (d / "seal" / "credential.jwt").exists()) if base.exists() else []


def epoch_root(profile: Profile, epoch: str) -> str:
    return sha256_hex((epoch_dir(profile, epoch) / "seal" / "credential.jwt").read_bytes())


def source_tree_sha256() -> str:
    """Digest of the analyzer's own source, rules and price tables.

    It pins exactly what code produced a seal even when the working tree is not
    committed: anyone holding the same files can recompute it.
    """
    h = hashlib.sha256()
    files = sorted(
        f for pattern in ("src/powr/**/*.py", "rules/*.toml", "pricing/*.toml", "pyproject.toml", "uv.lock")
        for f in PROJECT_ROOT.glob(pattern) if f.is_file()
    )
    for f in files:
        h.update(f.relative_to(PROJECT_ROOT).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def _analyzer() -> dict:
    commit = git(PROJECT_ROOT, "rev-parse", "--verify", "-q", "HEAD", check=False).strip() or "uncommitted"
    dirty = bool(git(PROJECT_ROOT, "status", "--porcelain", check=False).strip())
    lock = PROJECT_ROOT / "uv.lock"
    return {
        "name": "powr",
        "version": __version__,
        "sourceCommit": commit + ("+dirty" if dirty and commit != "uncommitted" else ""),
        "sourceTreeSha256": source_tree_sha256(),
        "lockSha256": sha256_hex(lock.read_bytes()) if lock.exists() else None,
    }


def enrollment(profile: Profile) -> dict:
    """The fixed set of repositories this chain covers. Created once, at genesis."""
    base = vault() / "epochs" / profile.name
    public, private = base / "enrollment.json", base / "enrollment.private.json"
    if public.exists():
        return {"public": json.loads(public.read_text()), "private": json.loads(private.read_text())}
    salt = secrets.token_hex(16)
    labels = {r.key: f"repo_{i}" for i, r in enumerate(sorted(profile.repos, key=lambda r: r.key), 1)}
    pub = {
        "schema": "powr-enrollment/1",
        "repositories": [
            {"label": labels[r.key], "slugSha256": sha256_hex((salt + r.slug).encode()), "visibility": profile.visibility}
            for r in sorted(profile.repos, key=lambda r: r.key)
        ],
        "telemetrySources": len(profile.session_sources),
    }
    priv = {"salt": salt, "labels": labels, "slugs": {labels[r.key]: r.slug for r in profile.repos}}
    base.mkdir(parents=True, exist_ok=True)
    public.write_text(json.dumps(pub, indent=2, sort_keys=True) + "\n")
    private.write_text(json.dumps(priv, indent=2, sort_keys=True) + "\n")
    return {"public": pub, "private": priv}


def _relabel(rows: list[dict], labels: dict[str, str]) -> list[dict]:
    return [{**r, "repo": labels.get(r["repo"], "repo_unknown")} for r in rows]


def _empty_metrics(epoch: str) -> dict:
    return {"epoch": epoch, "empty": True, "units": {"merged": 0}}


def seal(cfg: Config, profile: Profile, now: datetime | None = None, stamp: bool = True) -> dict:
    """Seal every closed, unsealed epoch in order. Sealed epochs are never rewritten."""
    now = now or datetime.now(UTC)
    base = vault() / "epochs" / profile.name
    with_data = sorted(d.name for d in base.iterdir() if (d / "epoch-metrics.json").exists()) if base.exists() else []
    if not with_data:
        return {"profile": profile.name, "sealed": [], "reason": "no analysis output; run `powr analyze` first"}
    done = sealed_epochs(profile)
    months, m = [], with_data[0]
    while _month_bounds(m)[1] + timedelta(days=CLOSE_AFTER_DAYS) <= now:
        months.append(m)
        m = _next_month(m)
    todo = [m for m in months if m not in done]
    if done and todo and todo[0] < done[-1]:
        raise SystemExit(f"epoch {todo[0]} precedes the sealed chain head {done[-1]}; sealed history cannot be amended")

    key = keys.load_or_create(KEY_NAME)
    did = keys.did_key(key)
    enr = enrollment(profile)
    labels = enr["private"]["labels"]
    enrollment_sha = sha256_hex((base / "enrollment.json").read_bytes())
    own_path = base / "ownership.json"
    ownership = json.loads(own_path.read_text()) if own_path.exists() else None
    analyzer = _analyzer()
    if ownership:
        analyzer["rulesSha256"] = ownership["method"]["rulesSha256"]

    sealed = []
    for i, epoch in enumerate(todo):
        d = epoch_dir(profile, epoch)
        out = d / "seal"
        out.mkdir(parents=True, exist_ok=True)
        metrics = json.loads((d / "epoch-metrics.json").read_text()) if (d / "epoch-metrics.json").exists() else _empty_metrics(epoch)
        records = json.loads((d / "units.json").read_text()) if (d / "units.json").exists() else []
        leaves = [{"salt": secrets.token_hex(16), "record": r} for r in records]
        hashes = [leaf_hash(x["salt"], x["record"]) for x in leaves]
        start, end = _month_bounds(epoch)
        closes = end + timedelta(days=CLOSE_AFTER_DAYS)
        sequence = len(done) + i + 1
        previous = epoch_root(profile, (done + todo[:i])[-1]) if sequence > 1 else None
        spend = metrics.pop("sessionSpend", None)
        subject = {
            "id": did,
            "epoch": {
                "id": epoch,
                "sequenceNumber": sequence,
                "periodStart": iso(start),
                "periodEnd": iso(end - timedelta(seconds=1)),
                "closedAt": iso(closes),
                "sealedAt": iso(now),
                "sealedRetroactively": now > closes + timedelta(days=RETROACTIVE_AFTER_DAYS),
                "nextEpochDueBy": iso(_month_bounds(_next_month(epoch))[1] + timedelta(days=CLOSE_AFTER_DAYS + RETROACTIVE_AFTER_DAYS)),
                "previousEpochRoot": previous,
                "enrollmentSha256": enrollment_sha,
                "analyzer": analyzer,
            },
            "unitsMerkleRoot": merkle_root(hashes).hex(),
            "unitCount": len(leaves),
            "durabilityAndEfficiency": metrics,
            "organization": sorted({s.split("/")[0] for s in enr["private"]["slugs"].values()}),
            "repositories": enr["private"]["slugs"],
            "sessionSpend": spend,
        }
        if ownership and i == len(todo) - 1:  # ownership is a snapshot as of this seal, not per month
            subject["technologyOwnership"] = {
                "asOf": iso(now),
                "method": ownership["method"],
                "technologies": _relabel(ownership["technologies"], labels),
                "productionShipping": _relabel(ownership["shipping"], labels),
            }
            subject["asOfCommits"] = {labels.get(k, k): v for k, v in ownership["asOfCommit"].items()}
        subject, disclosures = sdjwt.conceal(subject, [c for c in CONCEALED if subject.get(c) is not None])
        payload = {
            "@context": ["https://www.w3.org/ns/credentials/v2"],
            "type": ["VerifiableCredential", "DeveloperProofOfWorkEpochCredential"],
            "issuer": did,
            "validFrom": iso(now),
            "credentialSubject": subject,
            "cnf": {"jwk": keys.jwk(key)},
        }
        jwt = sdjwt.issue(payload, key, kid=did)
        (out / "credential.jwt").write_text(jwt)
        (out / "disclosures.json").write_text(json.dumps(disclosures, indent=2, sort_keys=True) + "\n")
        (out / "leaves.json").write_text(json.dumps(leaves, indent=2, sort_keys=True) + "\n")
        sealed.append({"epoch": epoch, "sequenceNumber": sequence, "root": sha256_hex(jwt.encode()), "units": len(leaves)})

    stamped = False
    if stamp and sealed:
        files = [str(epoch_dir(profile, s["epoch"]) / "seal" / "credential.jwt") for s in sealed]
        stamped = subprocess.run([*OTS, "stamp", *files], capture_output=True).returncode == 0
    return {"profile": profile.name, "issuer": did, "sealed": sealed, "timestamped": stamped,
            "not_yet_closed": [m] if (base / m / "epoch-metrics.json").exists() else []}


def present(profile: Profile, out: Path, disclose: list[str] | None = None, unit_ids: list[str] | None = None) -> dict:
    """Export a presentation bundle: the whole chain, with only the chosen disclosures.

    Nothing private leaves the vault unless named in ``disclose`` (concealed claim names)
    or ``unit_ids`` (individual unit records, exported with Merkle inclusion proofs).
    """
    disclose, unit_ids = disclose or [], set(unit_ids or [])
    out.mkdir(parents=True, exist_ok=True)
    chain, proofs = [], []
    for epoch in sealed_epochs(profile):
        src = epoch_dir(profile, epoch) / "seal"
        jwt = (src / "credential.jwt").read_text()
        all_disclosures = json.loads((src / "disclosures.json").read_text())
        chosen = [all_disclosures[name] for name in disclose if name in all_disclosures]
        dst = out / epoch
        dst.mkdir(exist_ok=True)
        (dst / "credential.sdjwt").write_text(sdjwt.serialize(jwt, chosen))
        if (src / "credential.jwt.ots").exists():
            shutil.copy2(src / "credential.jwt.ots", dst / "credential.jwt.ots")
        if (src / "anchors.json").exists():
            shutil.copy2(src / "anchors.json", dst / "anchors.json")
            for proof in json.loads((src / "anchors.json").read_text()).get("zktlsProofs", []):
                stored = vault() / "epochs" / profile.name / "zktls" / proof["file"]
                if stored.exists():
                    shutil.copy2(stored, dst / proof["file"])
        if unit_ids:
            leaves = json.loads((src / "leaves.json").read_text())
            hashes = [leaf_hash(x["salt"], x["record"]) for x in leaves]
            for i, x in enumerate(leaves):
                if x["record"]["unit_id"] in unit_ids:
                    proofs.append({"epoch": epoch, "index": i, "size": len(leaves), "salt": x["salt"],
                                   "record": x["record"], "path": merkle_proof(hashes, i)})
        chain.append({"epoch": epoch, "root": sha256_hex(jwt.encode())})
    (out / "chain.json").write_text(json.dumps({"schema": "powr-chain/1", "epochs": chain}, indent=2) + "\n")
    if proofs:
        (out / "unit-proofs.json").write_text(json.dumps(proofs, indent=2, sort_keys=True) + "\n")
    return {"out": str(out), "epochs": len(chain), "disclosed": disclose, "unit_proofs": len(proofs)}


def upgrade_timestamps(profile: Profile) -> dict:
    """Ask the calendars for completed Bitcoin attestations and store them in the proofs."""
    proofs = sorted((vault() / "epochs" / profile.name).glob("*/seal/credential.jwt.ots")) + sorted(profile.archive.glob("*.ots"))
    results = {}
    for proof in proofs:
        p = subprocess.run([*OTS, "upgrade", str(proof)], capture_output=True, text=True)
        text = (p.stdout + p.stderr).lower()
        results[str(proof.relative_to(vault()))] = "complete" if "success" in text or "already" in text else "pending"
    return results


def ots_digest(path: Path) -> str | None:
    """The SHA-256 digest an OpenTimestamps proof commits to, or ``None`` if unreadable."""
    magic = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
    data = path.read_bytes()
    if not data.startswith(magic) or len(data) < len(magic) + 34 or data[len(magic) + 1] != 0x08:
        return None
    return data[len(magic) + 2 : len(magic) + 34].hex()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
