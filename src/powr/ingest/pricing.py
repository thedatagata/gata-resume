"""Price turns at published API list prices.

Prices come from a dated table in ``pricing/`` copied from the provider's published
price list. They give an *API-equivalent* cost: what the same tokens would cost at
list price, which is not what a flat-rate subscription actually charges.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

PRICING_DIR = Path(__file__).resolve().parents[3] / "pricing"
CLASSES = ("input", "cache_read", "cache_write_5m", "cache_write_1h", "output")
PROMPT_CLASSES = ("input", "cache_read", "cache_write_5m", "cache_write_1h")


@dataclass(frozen=True)
class PriceTable:
    version: str
    source: str
    models: dict[str, dict]  # model -> rates per token class, plus optional tiers
    modifiers: dict[str, float]

    def usd(self, model: str, tokens: dict[str, int], speed: str = "", geo: str = "") -> float | None:
        """API-equivalent USD for one turn, or ``None`` if the model is not in the table."""
        rates = self.models.get(model)
        if rates is None:
            return None
        long = rates.get("long_context")
        if long and sum(tokens[c] for c in PROMPT_CLASSES) > long["threshold"]:
            rates = {**rates, **long}
        usd = sum(tokens[c] * rates[c] for c in CLASSES) / 1_000_000
        if speed == "fast":
            usd *= rates.get("fast_multiplier", 1.0)
        if geo == "us":
            usd *= self.modifiers.get("inference_geo_us", 1.0)
        return usd


def load(path: Path | None = None) -> PriceTable | None:
    """Load ``path`` or the newest table in ``pricing/``; ``None`` if there is none."""
    if path is None:
        tables = sorted(PRICING_DIR.glob("*.toml"))
        if not tables:
            return None
        path = tables[-1]
    raw = tomllib.loads(path.read_text())
    return PriceTable(
        version=raw["version"],
        source=raw.get("source", ""),
        models=raw.get("models", {}),
        modifiers=raw.get("modifiers", {}),
    )
