"""Canonical JSON and Merkle trees: the two things every hash in a seal rests on.

Canonical JSON follows RFC 8785 (JCS) for the value domain used here: object keys are
ASCII and sorted, there is no insignificant whitespace, strings are UTF-8 with minimal
escaping, and numbers are integers or decimals rounded to four places (a whole-valued
decimal is written as an integer, as JCS requires). Values outside that domain raise.

The Merkle tree is the RFC 6962 construction: a leaf hash is ``SHA-256(0x00 || data)``
and an interior hash is ``SHA-256(0x01 || left || right)``, which prevents a leaf from
being passed off as an interior node. Each leaf is salted so that a low-entropy record
cannot be recovered from its hash by guessing.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any


def _normalize(value: Any) -> Any:
    if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value) or abs(value) >= 1e15:
            raise ValueError(f"number outside the canonical domain: {value!r}")
        r = round(value, 4)
        return int(r) if r == int(r) else r
    if isinstance(value, dict):
        for k in value:
            if not isinstance(k, str) or not k.isascii():
                raise ValueError(f"object keys must be ASCII strings: {k!r}")
        return {k: _normalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    raise ValueError(f"type not allowed in canonical JSON: {type(value).__name__}")


def jcs(value: Any) -> bytes:
    """Canonical UTF-8 encoding of ``value``."""
    return json.dumps(_normalize(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def leaf_hash(salt_hex: str, record: Any) -> bytes:
    return hashlib.sha256(b"\x00" + bytes.fromhex(salt_hex) + jcs(record)).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def _split(n: int) -> int:
    """Largest power of two strictly less than ``n``."""
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def merkle_root(leaves: list[bytes]) -> bytes:
    """RFC 6962 Merkle tree hash over already-hashed leaves."""
    if not leaves:
        return hashlib.sha256(b"").digest()
    if len(leaves) == 1:
        return leaves[0]
    k = _split(len(leaves))
    return _node(merkle_root(leaves[:k]), merkle_root(leaves[k:]))


def merkle_proof(leaves: list[bytes], index: int) -> list[str]:
    """Audit path for ``leaves[index]``: sibling hashes from the leaf up, hex encoded."""
    if len(leaves) <= 1:
        return []
    k = _split(len(leaves))
    if index < k:
        return merkle_proof(leaves[:k], index) + [merkle_root(leaves[k:]).hex()]
    return merkle_proof(leaves[k:], index - k) + [merkle_root(leaves[:k]).hex()]


def verify_proof(leaf: bytes, index: int, size: int, path: list[str], root: bytes) -> bool:
    """Check an RFC 6962 audit path (RFC 9162 section 2.1.3.2)."""
    if index >= size:
        return False
    fn, sn, r = index, size - 1, leaf
    for p in path:
        if sn == 0:
            return False
        sibling = bytes.fromhex(p)
        if fn % 2 == 1 or fn == sn:
            r = _node(sibling, r)
            while fn % 2 == 0 and fn != 0:
                fn >>= 1
                sn >>= 1
        else:
            r = _node(r, sibling)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == root
