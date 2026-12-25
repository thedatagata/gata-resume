"""Selective-disclosure JWT (SD-JWT, RFC 9901) with an EdDSA signature.

Only what this project needs: issuing a credential in which chosen top-level claims of
an object are replaced by salted digests, presenting it with a subset of disclosures,
and verifying. The signature primitive comes from ``cryptography``; this module does
the encoding the RFC specifies and nothing else.

Serialization: ``<jwt>~<disclosure>~<disclosure>~`` with a trailing ``~`` (no key
binding). A disclosure is ``base64url(json([salt, name, value]))`` and its digest is
``base64url(sha256(ascii(disclosure)))``.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from powr.seal.keys import b64url, b64url_decode

TYP = "vc+sd-jwt"


def _digest(disclosure: str) -> str:
    return b64url(hashlib.sha256(disclosure.encode("ascii")).digest())


def _compact(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def conceal(obj: dict, names: list[str]) -> tuple[dict, dict[str, str]]:
    """Replace ``names`` in ``obj`` by digests. Returns the new object and name -> disclosure."""
    out = {k: v for k, v in obj.items() if k not in names}
    disclosures: dict[str, str] = {}
    for name in names:
        if name in obj:
            disclosures[name] = b64url(_compact([b64url(secrets.token_bytes(16)), name, obj[name]]))
    if disclosures:
        out["_sd"] = sorted(_digest(d) for d in disclosures.values())
    return out, disclosures


def issue(payload: dict, key: Ed25519PrivateKey, kid: str) -> str:
    """Sign ``payload`` (already containing any ``_sd`` arrays) and return the JWT."""
    header = {"alg": "EdDSA", "typ": TYP, "kid": kid}
    body = {**payload, "_sd_alg": "sha-256"}
    signing_input = b64url(_compact(header)) + "." + b64url(_compact(body))
    return signing_input + "." + b64url(key.sign(signing_input.encode("ascii")))


def serialize(jwt: str, disclosures: list[str]) -> str:
    return "~".join([jwt, *disclosures]) + "~"


def _reveal(node: Any, by_digest: dict[str, tuple[str, Any]], used: set[str]) -> Any:
    if isinstance(node, list):
        return [_reveal(v, by_digest, used) for v in node]
    if not isinstance(node, dict):
        return node
    out = {k: _reveal(v, by_digest, used) for k, v in node.items() if k != "_sd"}
    for d in node.get("_sd", []):
        if d in by_digest:
            name, value = by_digest[d]
            if name in out:
                raise ValueError(f"disclosure would overwrite claim {name!r}")
            out[name] = _reveal(value, by_digest, used)
            used.add(d)
    return out


def verify(sd_jwt: str, public_key: Ed25519PublicKey) -> dict:
    """Verify signature and disclosures; return the claims with disclosed values restored.

    Raises ``ValueError`` if the signature is wrong or a disclosure matches no digest.
    The result has ``_undisclosed`` set to the number of digests left concealed.
    """
    parts = sd_jwt.split("~")
    jwt, disclosures = parts[0], [p for p in parts[1:] if p]
    try:
        h, p, s = jwt.split(".")
        header = json.loads(b64url_decode(h))
        if header.get("alg") != "EdDSA":
            raise ValueError("unexpected signature algorithm")
        public_key.verify(b64url_decode(s), f"{h}.{p}".encode("ascii"))
    except InvalidSignature as e:
        raise ValueError("signature does not verify") from e
    payload = json.loads(b64url_decode(p))
    if payload.get("_sd_alg", "sha-256") != "sha-256":
        raise ValueError("unsupported digest algorithm")
    by_digest: dict[str, tuple[str, Any]] = {}
    for d in disclosures:
        arr = json.loads(b64url_decode(d))
        if not (isinstance(arr, list) and len(arr) == 3):
            raise ValueError("malformed disclosure")
        by_digest[_digest(d)] = (arr[1], arr[2])
    used: set[str] = set()
    claims = _reveal(payload, by_digest, used)
    if used != set(by_digest):
        raise ValueError("a disclosure does not match any digest in the credential")
    claims.pop("_sd_alg", None)
    claims["_undisclosed"] = _count_sd(payload) - len(used)
    return claims


def _count_sd(node: Any) -> int:
    if isinstance(node, list):
        return sum(_count_sd(v) for v in node)
    if isinstance(node, dict):
        return len(node.get("_sd", [])) + sum(_count_sd(v) for k, v in node.items() if k != "_sd")
    return 0
