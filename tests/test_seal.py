from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime

import pytest

from powr.durability.metrics import analyze
from powr.ownership.pipeline import run as run_ownership
from powr.seal import keys, sdjwt
from powr.seal.canonical import jcs, leaf_hash, merkle_proof, merkle_root, verify_proof
from powr.seal.epoch import present, seal, sealed_epochs
from powr.verify.verifier import verify_bundle

NOW = datetime(2026, 12, 25, tzinfo=UTC)


def test_canonical_json():
    assert jcs({"b": 1, "a": [True, None, "x"]}) == b'{"a":[true,null,"x"],"b":1}'
    assert jcs({"n": 2.0, "p": 19.05, "q": 0.1 + 0.2}) == b'{"n":2,"p":19.05,"q":0.3}'
    assert jcs({"s": "caf\u00e9 \n"}) == '{"s":"caf\u00e9 \\n"}'.encode()
    with pytest.raises(ValueError):
        jcs({"x": float("nan")})
    with pytest.raises(ValueError):
        jcs({"x": object()})


def test_merkle_proofs_for_every_size_and_position():
    for size in range(1, 10):
        leaves = [leaf_hash(f"{i:032x}", {"i": i}) for i in range(size)]
        root = merkle_root(leaves)
        for i in range(size):
            path = merkle_proof(leaves, i)
            assert verify_proof(leaves[i], i, size, path, root)
            assert not verify_proof(leaf_hash(f"{i:032x}", {"i": i + 100}), i, size, path, root)
            if size > 1:
                assert not verify_proof(leaves[i], (i + 1) % size, size, path, root)


def test_did_key_round_trip_and_sd_jwt(fixture):
    key = keys.load_or_create("unit-test")
    assert keys.load_or_create("unit-test").sign(b"x") == key.sign(b"x")  # same key on second load
    did = keys.did_key(key)
    assert did.startswith("did:key:z6Mk")
    public = keys.public_key_from_did(did)
    subject, disclosures = sdjwt.conceal({"public": 1, "employer": "Acme", "repos": {"repo_1": "acme/widgets"}}, ["employer", "repos"])
    assert "employer" not in subject and len(subject["_sd"]) == 2
    jwt = sdjwt.issue({"issuer": did, "credentialSubject": subject}, key, kid=did)
    hidden = sdjwt.verify(sdjwt.serialize(jwt, []), public)
    assert "employer" not in hidden["credentialSubject"] and hidden["_undisclosed"] == 2
    shown = sdjwt.verify(sdjwt.serialize(jwt, [disclosures["employer"]]), public)
    assert shown["credentialSubject"]["employer"] == "Acme" and shown["_undisclosed"] == 1
    forged = keys.b64url(json.dumps(["salt", "employer", "Other Corp"]).encode())
    with pytest.raises(ValueError):
        sdjwt.verify(sdjwt.serialize(jwt, [forged]), public)
    other = keys.load_or_create("someone-else")
    with pytest.raises(ValueError):
        sdjwt.verify(sdjwt.serialize(jwt, []), other.public_key())


@pytest.fixture(scope="module")
def bundle(fixture, tmp_path_factory):
    analyze(fixture["cfg"], fixture["profile"], with_duplication=False, observed_at=fixture["observed_at"])
    run_ownership(fixture["cfg"], fixture["profile"], online=False)
    summary = seal(fixture["cfg"], fixture["profile"], now=NOW, stamp=False)
    out = tmp_path_factory.mktemp("bundle")
    present(fixture["profile"], out, disclose=["repositories"], unit_ids=["widgets#1", "widgets#24"])
    return summary, out


def test_chain_seals_every_month_including_empty_ones(fixture, bundle):
    summary, _ = bundle
    epochs = [s["epoch"] for s in summary["sealed"]]
    assert epochs == [f"2026-{m:02d}" for m in range(1, 12)]  # January through November, February onward mostly empty
    assert [s["sequenceNumber"] for s in summary["sealed"]] == list(range(1, 12))
    assert sealed_epochs(fixture["profile"]) == epochs
    again = seal(fixture["cfg"], fixture["profile"], now=NOW, stamp=False)
    assert again["sealed"] == []  # sealed epochs are never rewritten


def test_bundle_verifies_and_reveals_only_what_was_chosen(bundle):
    _, out = bundle
    report, claims = verify_bundle(out, now=NOW)
    assert report.ok, report.render()
    jan = claims["2026-01"]["credentialSubject"]
    assert jan["repositories"] == {"repo_1": "acme/widgets"}
    assert "organization" not in jan and "sessionSpend" not in jan
    assert jan["durabilityAndEfficiency"]["rework"]["addedLines21dCohort"] == 63
    assert jan["epoch"]["sealedRetroactively"] is True and claims["2026-11"]["credentialSubject"]["epoch"]["sealedRetroactively"] is False
    latest = claims["2026-11"]["credentialSubject"]["technologyOwnership"]["technologies"]
    assert {r["repo"] for r in latest} == {"repo_1"}  # labels, not repository names
    assert "acme" not in (out / "2026-03" / "credential.sdjwt").read_text().split("~")[0]
    assert sum(1 for s, n, _ in report.checks if s == "pass" and "unit record" in n) == 2


def _copy(src, tmp_path):
    dst = tmp_path / "b"
    shutil.copytree(src, dst)
    return dst


def test_altering_a_revealed_unit_record_fails(bundle, tmp_path):
    b = _copy(bundle[1], tmp_path)
    proofs = json.loads((b / "unit-proofs.json").read_text())
    proofs[0]["record"]["self21"] = 0
    (b / "unit-proofs.json").write_text(json.dumps(proofs))
    report, _ = verify_bundle(b, now=NOW)
    assert not report.ok and any(s == "FAIL" and "unit record" in n for s, n, _ in report.checks)


def test_dropping_a_month_fails(bundle, tmp_path):
    b = _copy(bundle[1], tmp_path)
    chain = json.loads((b / "chain.json").read_text())
    chain["epochs"] = [e for e in chain["epochs"] if e["epoch"] != "2026-03"]
    (b / "chain.json").write_text(json.dumps(chain))
    report, _ = verify_bundle(b, now=NOW)
    failed = [n for s, n, _ in report.checks if s == "FAIL"]
    assert not report.ok and any("no month missing" in n for n in failed) and any("links to the previous" in n for n in failed)


def test_editing_a_signed_claim_fails(bundle, tmp_path):
    b = _copy(bundle[1], tmp_path)
    path = b / "2026-01" / "credential.sdjwt"
    jwt, *rest = path.read_text().split("~")
    h, p, s = jwt.split(".")
    payload = json.loads(keys.b64url_decode(p))
    payload["credentialSubject"]["durabilityAndEfficiency"]["rework"]["reworkRate21dPct"] = 0.0
    forged = ".".join([h, keys.b64url(json.dumps(payload).encode()), s])
    path.write_text("~".join([forged, *rest]))
    report, _ = verify_bundle(b, now=NOW)
    assert not report.ok and any(s == "FAIL" and "signature" in n for s, n, _ in report.checks)
    # ...and the next month no longer links to it either.
    assert any(s == "FAIL" and n.startswith("2026-02 links") for s, n, _ in report.checks)


def test_withholding_the_newest_epochs_is_reported(bundle, tmp_path):
    b = _copy(bundle[1], tmp_path)
    chain = json.loads((b / "chain.json").read_text())
    chain["epochs"] = chain["epochs"][:6]
    (b / "chain.json").write_text(json.dumps(chain))
    report, _ = verify_bundle(b, now=NOW)
    assert report.ok  # nothing in the bundle is false...
    assert any(s == "warn" and "stale" in n for s, n, _ in report.checks)  # ...but the verifier says it is out of date


def test_ethereum_attestation_chain(fixture, bundle, tmp_path):
    from powr.seal import anchor_eas

    if not anchor_eas.available():
        pytest.skip("the EAS helper is not installed (npm install in anchors/eas)")
    first = anchor_eas.attest(fixture["profile"], "base-sepolia", eas_version="1.4.1-beta.3")
    assert first["attested"] == [f"2026-{m:02d}" for m in range(1, 12)] and first["attester"].startswith("0x")
    assert anchor_eas.attest(fixture["profile"], "base-sepolia", eas_version="1.4.1-beta.3")["attested"] == []
    out = tmp_path / "with-eas"
    present(fixture["profile"], out)
    report, _ = verify_bundle(out, now=NOW)
    names = [(s, n) for s, n, _ in report.checks if "Ethereum" in n]
    assert report.ok and sum(1 for s, n in names if s == "pass" and "names this credential" in n) == 11
    assert sum(1 for s, n in names if s == "pass" and "refers to the previous one" in n) == 11
    assert any(s == "warn" and "not yet timestamped on chain" in n for s, n in names)
    # Point one attestation at a different credential: its signature no longer matches.
    f = out / "2026-03" / "anchors.json"
    doc = json.loads(f.read_text())
    msg = doc["eas"]["base-sepolia"]["attestation"]["message"]
    msg["data"] = msg["data"][:-1] + ("0" if msg["data"][-1] != "0" else "1")
    f.write_text(json.dumps(doc))
    tampered, _ = verify_bundle(out, now=NOW)
    assert not tampered.ok and any(s == "FAIL" and n.startswith("2026-03 Ethereum") for s, n, _ in tampered.checks)


def test_attached_zktls_proof_is_carried_and_hash_checked(fixture, bundle, tmp_path):
    from powr.seal import zktls

    proof = tmp_path / "totals.proof"
    proof.write_text('{"placeholder": "a proof produced by an external prover"}')
    entry = zktls.attach(fixture["profile"], proof, "tlsnotary", "github_contribution_totals")
    assert entry["epoch"] == "2026-11" and len(entry["proofSha256"]) == 64
    out = tmp_path / "with-proof"
    present(fixture["profile"], out)
    report, _ = verify_bundle(out, now=NOW)
    assert report.ok
    assert any(s == "pass" and "zkTLS proof file matches" in n for s, n, _ in report.checks)
    assert any(s == "warn" and "not checked here" in n for s, n, _ in report.checks)  # powr does not vouch for it
    (out / "2026-11" / entry["file"]).write_text("swapped")
    swapped, _ = verify_bundle(out, now=NOW)
    assert not swapped.ok
