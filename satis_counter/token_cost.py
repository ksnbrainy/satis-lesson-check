"""A price sheet and the cost of token counts at it, in whole nano-USD.

Vendored from Satis by the add-on's build: only what the nightly counter uses. Do not edit here.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from typing import Any

from .money import usd_to_nanousd

METHOD = "token-cost-four-classes-v1"


#: The classes, in the order they are printed. `input` is input that was neither read from nor
#: written to a cache.
CLASSES = ("input", "cache_write", "cache_read", "output")


_PER = 1_000_000


class TokenCostError(ValueError):
    """A price sheet or a usage record that cannot be priced; the message names the field."""


@dataclass(frozen=True)
class PriceSheet:
    """USD per million tokens for each class, as stated by `source` on `as_of` (free text, shown as given)."""

    nanousd_per_million: Mapping[str, int]
    as_of: str
    source: str

    @classmethod
    def from_mapping(cls, stated: Mapping[str, Any]) -> "PriceSheet":
        """`{"usd_per_million_tokens": {"input": "3", "cache_write": "3.75", "cache_read": "0.30",
        "output": "15"}, "as_of": "2026-12-01", "source": "the provider's price page"}`. Prices are
        strings or whole numbers, never floats; all four classes are required (state "0" for a class
        that is free, so that a class left out by mistake is not priced at nothing)."""
        prices = stated.get("usd_per_million_tokens")
        if not isinstance(prices, Mapping):
            raise TokenCostError("price sheet: `usd_per_million_tokens` must be an object of four prices")
        unknown = sorted(set(prices) - set(CLASSES))
        if unknown:
            raise TokenCostError(
                f"price sheet: unknown token class {unknown[0]!r} (classes: {', '.join(CLASSES)})"
            )
        held = {}
        for name in CLASSES:
            if name not in prices:
                raise TokenCostError(f'price sheet: no price for `{name}` (state "0" if it is free)')
            value = prices[name]
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise TokenCostError(
                    f"price sheet: the price for `{name}` must be a string or a whole number"
                )
            try:
                usd = Decimal(value)
            except InvalidOperation:
                raise TokenCostError(f"price sheet: the price for `{name}` is not a number") from None
            if not usd.is_finite() or usd < 0:
                raise TokenCostError(f"price sheet: the price for `{name}` must be finite and not negative")
            nano = usd_to_nanousd(usd)
            if Decimal(nano) != usd * 1_000_000_000:
                raise TokenCostError(f"price sheet: the price for `{name}` has more than nine decimal places")
            held[name] = nano
        as_of, source = stated.get("as_of"), stated.get("source")
        if not isinstance(as_of, str) or not as_of.strip():
            raise TokenCostError("price sheet: `as_of` (the date the prices were read) is required")
        if not isinstance(source, str) or not source.strip():
            raise TokenCostError("price sheet: `source` (where the prices were read) is required")
        return cls(held, as_of.strip(), source.strip())


def tokens(usage: Mapping[str, Any]) -> dict[str, int]:
    """The four counts of one call. A class left out counts 0; a count is a whole number, not negative."""
    unknown = sorted(set(usage) - set(CLASSES))
    if unknown:
        raise TokenCostError(f"usage: unknown token class {unknown[0]!r} (classes: {', '.join(CLASSES)})")
    counts = {}
    for name in CLASSES:
        value = usage.get(name, 0)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise TokenCostError(f"usage: `{name}` must be a whole number of tokens, not negative")
        counts[name] = value
    return counts


def _nanousd(weighted: int) -> int:
    return int((Decimal(weighted) / _PER).to_integral_value(rounding=ROUND_HALF_EVEN))


def cost(calls: Iterable[Mapping[str, Any]], sheet: PriceSheet) -> dict[str, Any]:
    """What a run of calls (a session, or one side of an exam) costs, by class.

    `cache_read_share_of_input` is the share of all input tokens that were cache reads: beside a
    cost it says how much of that cost rests on the cache staying warm. `None` with no input.
    """
    totals = dict.fromkeys(CLASSES, 0)
    count = 0
    for usage in calls:
        for name, value in tokens(usage).items():
            totals[name] += value
        count += 1
    weighted = {name: totals[name] * sheet.nanousd_per_million[name] for name in CLASSES}
    input_tokens = totals["input"] + totals["cache_write"] + totals["cache_read"]
    return {
        "method": METHOD,
        "calls": count,
        "tokens": totals,
        "input_tokens": input_tokens,
        "cache_read_share_of_input": (totals["cache_read"] / input_tokens) if input_tokens else None,
        # Per class for reading; the total is rounded once from the exact sum, so it can differ
        # from the sum of the rounded classes by a few nano-USD.
        "nanousd_by_class": {name: _nanousd(weighted[name]) for name in CLASSES},
        "nanousd": _nanousd(sum(weighted.values())),
        "prices_as_of": sheet.as_of,
        "prices_source": sheet.source,
    }
