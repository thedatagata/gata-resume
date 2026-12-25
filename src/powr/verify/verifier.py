"""Verify a presentation bundle without access to the vault or the repositories.

Checks, per epoch: the signature against the issuer's key, every disclosure against the
digests in the credential, and the timestamp proof against the credential's hash. Across
epochs: consecutive calendar months, consecutive sequence numbers, and each credential
naming the hash of the one before it. Optionally: individual unit records against the
epoch's Merkle root.

What this cannot detect is said in the report: a chain whose newest epochs were withheld
looks complete, so the verifier reports when the next epoch was due.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from powr.seal import keys, sdjwt
from powr.seal.canonical import leaf_hash, sha256_hex, verify_proof
from powr.seal.epoch import OTS, _next_month, ots_digest
from powr.util import parse_ts


@dataclass
class Report:
    checks: list[tuple[str, str, str]] = field(default_factory=list)  # (status, name, detail)

    def add(self, ok: bool | None, name: str, detail: str = "") -> bool:
        self.checks.append(("pass" if ok else "warn" if ok is None else "FAIL", name, detail))
        return bool(ok)

    @property
    def ok(self) -> bool:
        return all(s != "FAIL" for s, _, _ in self.checks)

    def render(self) -> str:
        lines = [f"[{s:4}] {n}{': ' + d if d else ''}" for s, n, d in self.checks]
        lines.append("RESULT: " + ("verified" if self.ok else "NOT verified"))
        return "\n".join(lines)


def _ots_status(proof: Path) -> str:
    p = subprocess.run([*OTS, "info", str(proof)], capture_output=True, text=True)
    if p.returncode != 0:
        return "unreadable"
    if "BitcoinBlockHeaderAttestation" in p.stdout:
        return "bitcoin block attested (confirming it needs a Bitcoin node)"
    return "pending: submitted to calendars, not yet in a Bitcoin block"


def verify_bundle(bundle: Path, now: datetime | None = None, check_ots_status: bool = False) -> tuple[Report, dict]:
    """Verify the bundle at ``bundle``. Returns the report and the disclosed claims per epoch."""
    now = now or datetime.now(UTC)
    report = Report()
    claims_by_epoch: dict[str, dict] = {}
    chain_file = bundle / "chain.json"
    if not report.add(chain_file.exists(), "bundle has a chain index"):
        return report, claims_by_epoch
    epochs = [e["epoch"] for e in json.loads(chain_file.read_text())["epochs"]]
    issuer = previous_root = previous_epoch = None
    eas_entries: dict[str, list] = {}
    for position, epoch in enumerate(epochs, 1):
        path = bundle / epoch / "credential.sdjwt"
        if not report.add(path.exists(), f"{epoch} credential present"):
            continue
        text = path.read_text()
        jwt = text.split("~")[0]
        root = sha256_hex(jwt.encode())
        try:
            unverified = json.loads(keys.b64url_decode(jwt.split(".")[1]))
            claims = sdjwt.verify(text, keys.public_key_from_did(unverified["issuer"]))
        except Exception as e:  # noqa: BLE001 - every failure here is a verification failure
            report.add(False, f"{epoch} signature and disclosures", str(e))
            previous_root, previous_epoch = root, epoch
            continue
        report.add(True, f"{epoch} signature and disclosures", f"{claims['_undisclosed']} claims left concealed")
        subject, meta = claims["credentialSubject"], claims["credentialSubject"]["epoch"]
        claims_by_epoch[epoch] = claims
        issuer = issuer or claims["issuer"]
        report.add(claims["issuer"] == issuer and subject["id"] == issuer, f"{epoch} same issuer as the rest of the chain")
        report.add(meta["id"] == epoch, f"{epoch} credential is for this month", meta["id"])
        report.add(meta["sequenceNumber"] == position, f"{epoch} sequence number", f"{meta['sequenceNumber']} at position {position}")
        if position == 1:
            report.add(meta["previousEpochRoot"] is None, f"{epoch} is the genesis epoch")
        else:
            report.add(previous_epoch is not None and _next_month(previous_epoch) == epoch,
                       f"{epoch} follows {previous_epoch} with no month missing")
            report.add(meta["previousEpochRoot"] == previous_root, f"{epoch} links to the previous credential")
        if meta["sealedRetroactively"]:
            report.add(None, f"{epoch} sealed retroactively", f"sealed {meta['sealedAt']}, closed {meta['closedAt']}")
        proof = bundle / epoch / "credential.jwt.ots"
        if proof.exists():
            ok = ots_digest(proof) == root
            status = _ots_status(proof) if ok and check_ots_status else ""
            report.add(ok, f"{epoch} timestamp proof commits to this credential", status)
        else:
            report.add(None, f"{epoch} has no timestamp proof", "nothing bounds when this credential was made")
        anchors_file = bundle / epoch / "anchors.json"
        if anchors_file.exists():
            anchors = json.loads(anchors_file.read_text())
            for network, anchor in sorted(anchors.get("eas", {}).items()):
                eas_entries.setdefault(network, []).append((epoch, root, position, anchor))
            from powr.seal import zktls

            for ok, name, detail in zktls.check(bundle / epoch, anchors):
                report.add(ok, f"{epoch} {name}", detail)
        previous_root, previous_epoch = root, epoch

    if eas_entries:
        from powr.seal import anchor_eas

        for network, entries in sorted(eas_entries.items()):
            try:
                for ok, name, detail in anchor_eas.check(entries):
                    report.add(ok, f"{name} ({network})", detail)
            except Exception as e:  # noqa: BLE001 - a helper failure is a failed check, not a crash
                report.add(False, f"Ethereum attestations ({network})", str(e))

    if claims_by_epoch:
        last = claims_by_epoch[max(claims_by_epoch)]["credentialSubject"]["epoch"]
        due = parse_ts(last["nextEpochDueBy"])
        if now > due:
            report.add(None, "chain head is stale", f"the next epoch was due by {last['nextEpochDueBy']}; newer epochs may have been withheld")
        else:
            report.add(True, "chain head is current", f"next epoch due by {last['nextEpochDueBy']}")

    proofs_file = bundle / "unit-proofs.json"
    if proofs_file.exists():
        for p in json.loads(proofs_file.read_text()):
            c = claims_by_epoch.get(p["epoch"])
            ok = c is not None and verify_proof(
                leaf_hash(p["salt"], p["record"]), p["index"], p["size"], p["path"],
                bytes.fromhex(c["credentialSubject"]["unitsMerkleRoot"]),
            ) and p["size"] == c["credentialSubject"]["unitCount"]
            report.add(ok, f"{p['epoch']} unit record {p['index']} is in the sealed set")
    return report, claims_by_epoch
