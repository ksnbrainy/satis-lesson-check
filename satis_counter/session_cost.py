"""Reading the price file: USD per million tokens, by model name.

Vendored from Satis by the add-on's build: only what the nightly counter uses. Do not edit here.
"""

import json
from pathlib import Path

from .token_cost import PriceSheet, TokenCostError


class SessionCostError(ValueError):
    """A calls file or a price file that cannot be read; the message names the line or the field."""


def read_prices(path: Path) -> tuple[dict[str, PriceSheet], float | None]:
    """The price sheet of each model named, and the cache lifetime if the file states one."""
    try:
        stated = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        raise SessionCostError(f"{path}: cannot be read ({error})") from None
    except ValueError:
        raise SessionCostError(f"{path}: not a JSON object") from None
    if not isinstance(stated, dict) or not isinstance(stated.get("usd_per_million_tokens"), dict):
        raise SessionCostError(f"{path}: needs `usd_per_million_tokens`, an object of prices by model name")
    if not stated["usd_per_million_tokens"]:
        raise SessionCostError(f"{path}: `usd_per_million_tokens` names no model")
    sheets = {}
    for model, prices in stated["usd_per_million_tokens"].items():
        try:
            sheets[model] = PriceSheet.from_mapping(
                {
                    "usd_per_million_tokens": prices,
                    "as_of": stated.get("as_of"),
                    "source": stated.get("source"),
                }
            )
        except TokenCostError as error:
            raise SessionCostError(f"{path}, model {model!r}: {error}") from None
    lifetime = stated.get("cache_lifetime_seconds")
    if lifetime is not None and (
        isinstance(lifetime, bool) or not isinstance(lifetime, (int, float)) or not lifetime > 0
    ):
        raise SessionCostError(f"{path}: `cache_lifetime_seconds` must be a number greater than 0")
    return sheets, lifetime
