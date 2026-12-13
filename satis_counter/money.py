"""Money as whole nano-USD.

Vendored from Satis by the add-on's build: only what the nightly counter uses. Do not edit here.
"""

from decimal import ROUND_HALF_EVEN, Decimal

NANOUSD_PER_USD = 1_000_000_000


def usd_to_nanousd(usd: Decimal | int | str) -> int:
    """Convert a USD amount to nano-USD, rounding half-even. Floats are refused: pass a `Decimal` or `str`."""
    if isinstance(usd, float):
        raise TypeError("usd_to_nanousd does not accept float; pass Decimal, int or str")
    return int((Decimal(usd) * NANOUSD_PER_USD).to_integral_value(rounding=ROUND_HALF_EVEN))
