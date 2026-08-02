"""FILE PURPOSE: reproducible cost estimation from pinned experiment rates.

Provider prices change too frequently to bake them into a benchmark release.
This module therefore combines observed token usage with rates explicitly stored
in the run configuration and manifest. It separates ordinary input, cached
input, cache-write input, and output tokens because providers may price those
categories differently. When rates are absent, it returns ``None`` rather than
inventing a zero-cost or stale-cost result.

The function estimates only token charges represented by the normalized
``Usage`` object. Tool fees, batch discounts, taxes, image-specific charges, or
provider billing adjustments require additional explicit fields before they can
be reported. Keeping the formula here makes pricing assumptions reviewable and
prevents provider adapters from quietly applying inconsistent economics.
"""

from __future__ import annotations

from typing import Any

from .clients import Usage


def estimate_cost(usage: Usage, pricing: dict[str, Any] | None) -> float | None:
    """Estimate USD using explicit per-million-token rates from the run config."""
    if not pricing:
        return None
    input_rate = float(pricing.get("input_per_million", 0))
    output_rate = float(pricing.get("output_per_million", 0))
    cached_rate = float(pricing.get("cached_input_per_million", input_rate))
    write_rate = float(pricing.get("cache_write_input_per_million", input_rate))
    ordinary = max(0, usage.input_tokens - usage.cached_input_tokens - usage.cache_write_input_tokens)
    total = (
        ordinary * input_rate
        + usage.cached_input_tokens * cached_rate
        + usage.cache_write_input_tokens * write_rate
        + usage.output_tokens * output_rate
    )
    return total / 1_000_000
