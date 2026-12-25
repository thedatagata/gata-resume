"""Second anchor: Ethereum Attestation Service on Base.

For every sealed epoch an *off-chain* EAS attestation is signed with a dedicated wallet.
It carries the epoch's sequence number and root, and its ``refUID`` is the attestation of
the previous epoch, so the attestations form their own chain. Signing is free and
offline. Putting the attestation UIDs on chain (``multiTimestamp``) costs gas and gives a
block time; that step needs the wallet to hold a little ETH on the chosen network.

Division of labour with the Bitcoin anchor: OpenTimestamps says *when* a credential
existed and needs no wallet; EAS gives a typed, signed, queryable record with an explicit
link between epochs. Neither says the measurements are right.

Nothing here sends anything but hashes off the machine.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time

from powr.config import Profile
from powr.seal import keys
from powr.seal.epoch import PROJECT_ROOT, epoch_dir, epoch_root, sealed_epochs

HELPER = PROJECT_ROOT / "anchors" / "eas" / "anchor.mjs"
EAS_ADDRESS = "0x4200000000000000000000000000000000000021"  # EAS predeploy on OP-stack chains
REGISTRY_ADDRESS = "0x4200000000000000000000000000000000000020"
SCHEMA = "uint64 sequenceNumber,bytes32 epochRoot,bytes32 analyzerDigest,bytes32 enrollmentDigest"
NETWORKS = {
    "base-sepolia": {"chainId": 84532, "rpcUrl": "https://sepolia.base.org"},
    "base": {"chainId": 8453, "rpcUrl": "https://mainnet.base.org"},
}
WALLET_SERVICE = "powr-eas-wallet"
ZERO = "0x" + "00" * 32


def available() -> bool:
    return HELPER.exists() and (HELPER.parent / "node_modules").exists() and shutil.which("node") is not None


def _node(command: str, request: dict) -> dict:
    p = subprocess.run(["node", str(HELPER), command], input=json.dumps(request).encode(), capture_output=True, check=False)
    try:
        reply = json.loads(p.stdout or b"{}")
    except ValueError:
        reply = {"error": p.stderr.decode(errors="replace")[:300] or "helper produced no output"}
    if "error" in reply:
        raise RuntimeError(f"EAS helper {command}: {reply['error']}")
    return reply


def wallet() -> tuple[str, str]:
    """Return ``(private_key, address)`` of the dedicated attestation wallet, creating it once."""
    secret = keys.secret_get(WALLET_SERVICE, "default")
    if secret is None:
        created = _node("new-wallet", {})
        keys.secret_set(WALLET_SERVICE, "default", created["privateKey"].encode())
        return created["privateKey"], created["address"]
    key = secret.decode()
    return key, _node("address", {"privateKey": key})["address"]


def _anchors(profile: Profile, epoch: str) -> dict:
    f = epoch_dir(profile, epoch) / "seal" / "anchors.json"
    return json.loads(f.read_text()) if f.exists() else {}


def _save(profile: Profile, epoch: str, anchors: dict) -> None:
    (epoch_dir(profile, epoch) / "seal" / "anchors.json").write_text(json.dumps(anchors, indent=2, sort_keys=True) + "\n")


def _subject(profile: Profile, epoch: str) -> dict:
    jwt = (epoch_dir(profile, epoch) / "seal" / "credential.jwt").read_text()
    return json.loads(keys.b64url_decode(jwt.split(".")[1]))["credentialSubject"]


def attest(profile: Profile, network: str = "base-sepolia", eas_version: str | None = None) -> dict:
    """Sign off-chain attestations for sealed epochs that do not have one on ``network`` yet."""
    net = NETWORKS[network]
    epochs = sealed_epochs(profile)
    have = [e for e in epochs if network in _anchors(profile, e).get("eas", {})]
    todo = [e for e in epochs if e not in have]
    if not todo:
        return {"network": network, "attested": [], "already": len(have)}
    if have and todo[0] < have[-1]:
        raise SystemExit("an earlier epoch has no attestation but a later one does; the attestation chain cannot be patched")
    private_key, address = wallet()
    version = eas_version or _node("eas-version", {"rpcUrl": net["rpcUrl"], "easAddress": EAS_ADDRESS})["version"]
    items = []
    for e in todo:
        meta = _subject(profile, e)["epoch"]
        items.append({"epoch": e, "sequenceNumber": meta["sequenceNumber"], "epochRoot": epoch_root(profile, e),
                      "analyzerDigest": meta["analyzer"]["sourceTreeSha256"], "enrollmentDigest": meta["enrollmentSha256"],
                      "time": int(time.time())})
    start = _anchors(profile, have[-1])["eas"][network]["uid"] if have else ZERO
    signed = _node("sign", {"privateKey": private_key, "chainId": net["chainId"], "easAddress": EAS_ADDRESS,
                            "easVersion": version, "schema": SCHEMA, "startRefUid": start, "items": items})
    for a in signed["attestations"]:
        anchors = _anchors(profile, a["epoch"])
        anchors.setdefault("eas", {})[network] = {
            "chainId": net["chainId"], "easAddress": EAS_ADDRESS, "schema": SCHEMA, "schemaUid": signed["schemaUid"],
            "attester": signed["attester"], "uid": a["uid"], "refUID": a["refUID"], "attestation": a["attestation"],
            "timestampTx": None,
        }
        _save(profile, a["epoch"], anchors)
    return {"network": network, "attester": address, "schemaUid": signed["schemaUid"],
            "attested": [a["epoch"] for a in signed["attestations"]], "already": len(have)}


def timestamp(profile: Profile, network: str = "base-sepolia") -> dict:
    """Put the UIDs of attestations that are not yet on chain into one ``multiTimestamp`` transaction."""
    net = NETWORKS[network]
    private_key, address = wallet()
    pending = [(e, _anchors(profile, e)) for e in sealed_epochs(profile)]
    pending = [(e, a) for e, a in pending if network in a.get("eas", {}) and not a["eas"][network]["timestampTx"]]
    if not pending:
        return {"network": network, "address": address, "timestamped": [], "reason": "nothing pending"}
    wei = int(_node("balance", {"rpcUrl": net["rpcUrl"], "address": address})["wei"])
    if wei == 0:
        return {"network": network, "address": address, "funded": False, "pending": [e for e, _ in pending],
                "reason": f"the wallet holds no ETH on {network}; fund {address} and run this again"}
    tx = _node("timestamp", {"privateKey": private_key, "rpcUrl": net["rpcUrl"], "easAddress": EAS_ADDRESS,
                             "uids": [a["eas"][network]["uid"] for _, a in pending]})["txHash"]
    for e, a in pending:
        a["eas"][network]["timestampTx"] = tx
        _save(profile, e, a)
    return {"network": network, "address": address, "funded": True, "txHash": tx, "timestamped": [e for e, _ in pending]}


def check(entries: list[tuple[str, str, int, dict]]) -> list[tuple[bool | None, str, str]]:
    """Verify a chain of attestations for one network.

    ``entries`` is ``[(epoch, credential_root_hex, position, anchor)]`` in chain order.
    Returns ``(ok, name, detail)`` triples for a verification report; ``ok`` is ``None``
    for warnings.
    """
    if not entries:
        return []
    if not available():
        return [(None, "Ethereum attestations present but not checked", "the EAS helper is not installed")]
    results = _node("verify", {"schema": SCHEMA, "attestations": [
        {"attester": a["attester"], "attestation": a["attestation"]} for _, _, _, a in entries]})["results"]
    out: list[tuple[bool | None, str, str]] = []
    previous_uid, attester = ZERO, entries[0][3]["attester"]
    for (epoch, root, position, anchor), r in zip(entries, results, strict=True):
        bound = r["valid"] and r["fields"]["epochRoot"].lower() == "0x" + root and int(r["fields"]["sequenceNumber"]) == position
        out.append((bound and anchor["attester"] == attester, f"{epoch} Ethereum attestation is signed and names this credential",
                    f"chain {r['chainId']}"))
        out.append((r["refUID"].lower() == previous_uid.lower(), f"{epoch} Ethereum attestation refers to the previous one", ""))
        if not anchor.get("timestampTx"):
            out.append((None, f"{epoch} Ethereum attestation is not yet timestamped on chain", "signed off-chain only"))
        previous_uid = r["uid"]
    return out
