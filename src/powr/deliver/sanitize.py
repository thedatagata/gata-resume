"""Keep free text out of anything an AI agent will read.

Hiring pipelines are now a prompt-injection target, and a repository is full of text an
attacker (or an applicant) controls: commit messages, branch names, file names, pull
request bodies. The defence here has three layers:

1. Untrusted text is never copied into an output. Outputs are built from numbers,
   booleans and values drawn from closed vocabularies.
2. Tool inputs are validated against a strict pattern and a known vocabulary, and are
   never echoed back.
3. As a backstop, every string in an outgoing structure must look like an identifier,
   timestamp or hash: no whitespace, no punctuation that could form a sentence, no
   invisible characters. Anything else is replaced by a fixed marker and counted.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

# Zero-width, bidirectional-control, soft-hyphen, tag and other invisible code points.
INVISIBLE = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f"
    "\ufeff\uffa0\ufff9-\ufffb\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
SAFE_STRING = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+/@#=\-]{0,199}")
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9\-]{0,39}")
EPOCH_ID = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
REDACTED = "redacted_unsafe_string"


def strip_invisible(text: str) -> str:
    return _CONTROL.sub("", INVISIBLE.sub("", text))


def has_invisible(text: str) -> bool:
    return bool(INVISIBLE.search(text) or _CONTROL.search(text))


def clean_identifier(text: object, vocabulary: set[str] | None = None) -> str | None:
    """Return ``text`` if it is a plain identifier (and in ``vocabulary`` when given), else ``None``.

    Input that needed normalising to pass is rejected rather than repaired: a query that
    arrives with hidden characters is not a query we should guess the meaning of.
    """
    if not isinstance(text, str) or has_invisible(text) or unicodedata.normalize("NFKC", text) != text:
        return None
    if not IDENTIFIER.fullmatch(text):
        return None
    if vocabulary is not None and text not in vocabulary:
        return None
    return text


def clean_epoch(text: object, known: set[str]) -> str | None:
    if not isinstance(text, str) or not EPOCH_ID.fullmatch(text) or text not in known:
        return None
    return text


def enforce(value: Any) -> tuple[Any, int]:
    """Return ``value`` with every non-conforming string replaced, and how many were replaced."""
    if isinstance(value, bool) or value is None or isinstance(value, (int, float)):
        return value, 0
    if isinstance(value, str):
        return (value, 0) if SAFE_STRING.fullmatch(value) else (REDACTED, 1)
    if isinstance(value, dict):
        out, n = {}, 0
        for k, v in value.items():
            key = k if isinstance(k, str) and SAFE_STRING.fullmatch(k) else REDACTED
            n += key == REDACTED
            out[key], m = enforce(v)
            n += m
        return out, n
    if isinstance(value, (list, tuple)):
        items = [enforce(v) for v in value]
        return [v for v, _ in items], sum(m for _, m in items)
    return REDACTED, 1
