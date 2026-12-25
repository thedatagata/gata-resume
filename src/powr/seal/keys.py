"""Signing keys: Ed25519, kept in the operating system keychain, named by ``did:key``.

The private key never touches the project directory. On macOS it lives in the login
keychain; elsewhere, or when ``POWR_KEYSTORE=file`` is set, in a 0600 file in the vault.
"""

from __future__ import annotations

import base64
import os
import subprocess
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from powr.config import vault

SERVICE = "powr-signing-key"
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_ED25519_MULTICODEC = b"\xed\x01"


def b58encode(data: bytes) -> str:
    n = int.from_bytes(data, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    return "1" * (len(data) - len(data.lstrip(b"\x00"))) + out


def b58decode(text: str) -> bytes:
    n = 0
    for ch in text:
        n = n * 58 + _B58.index(ch)
    body = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return b"\x00" * (len(text) - len(text.lstrip("1"))) + body


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def public_bytes(key: Ed25519PrivateKey | Ed25519PublicKey) -> bytes:
    pub = key.public_key() if isinstance(key, Ed25519PrivateKey) else key
    return pub.public_bytes(Encoding.Raw, PublicFormat.Raw)


def did_key(key: Ed25519PrivateKey | Ed25519PublicKey) -> str:
    return "did:key:z" + b58encode(_ED25519_MULTICODEC + public_bytes(key))


def public_key_from_did(did: str) -> Ed25519PublicKey:
    if not did.startswith("did:key:z"):
        raise ValueError(f"only did:key identifiers can be resolved offline: {did}")
    raw = b58decode(did[len("did:key:z"):])
    if raw[:2] != _ED25519_MULTICODEC or len(raw) != 34:
        raise ValueError("did:key is not an Ed25519 key")
    return Ed25519PublicKey.from_public_bytes(raw[2:])


def jwk(key: Ed25519PrivateKey | Ed25519PublicKey) -> dict:
    return {"kty": "OKP", "crv": "Ed25519", "x": b64url(public_bytes(key))}


def _use_keychain() -> bool:
    return sys.platform == "darwin" and os.environ.get("POWR_KEYSTORE", "keychain") != "file"


def _file(service: str, name: str):
    return vault() / "keys" / f"{service}.{name}"


def secret_get(service: str, name: str) -> bytes | None:
    """Read a secret from the keychain (or the vault key file when the keychain is not used)."""
    if _use_keychain():
        p = subprocess.run(["security", "find-generic-password", "-s", service, "-a", name, "-w"], capture_output=True, check=False)
        return base64.b64decode(p.stdout.strip()) if p.returncode == 0 else None
    f = _file(service, name)
    return base64.b64decode(f.read_text().strip()) if f.exists() else None


def secret_set(service: str, name: str, secret: bytes) -> None:
    encoded = base64.b64encode(secret).decode()
    if _use_keychain():
        subprocess.run(["security", "add-generic-password", "-s", service, "-a", name, "-w", encoded, "-U"],
                       check=True, capture_output=True)
        return
    f = _file(service, name)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.touch(mode=0o600)
    f.write_text(encoded)


def load_or_create(name: str) -> Ed25519PrivateKey:
    """Return the signing key called ``name``, generating and storing it on first use."""
    seed = secret_get(SERVICE, name)
    if seed is None:
        key = Ed25519PrivateKey.generate()
        secret_set(SERVICE, name, key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()))
        return key
    return Ed25519PrivateKey.from_private_bytes(seed)
