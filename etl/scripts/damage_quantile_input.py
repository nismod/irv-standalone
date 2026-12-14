"""Parse direct-damage quantiles supplied by the analysis pipeline."""

from decimal import Decimal
from math import isfinite
from numbers import Real

from map.damage_quantiles import DAMAGE_QUANTILE_FIELDS


QUANTILE_SUFFIXES = tuple(field.removeprefix("damage_") for field in DAMAGE_QUANTILE_FIELDS)


def integer_dimension(value, name):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer: {value!r}")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be an integer: {value!r}") from exc
    if not isinstance(value, str) and parsed != value:
        raise ValueError(f"{name} must be an integer: {value!r}")
    return parsed


def finite_amount(value, name):
    if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
        raise ValueError(f"{name} must be a finite, nonnegative number")
    amount = float(value)
    if not isfinite(amount) or amount < 0:
        raise ValueError(f"{name} must be a finite, nonnegative number")
    return amount


def parse_quantile_values(values, estimated, key):
    """Return None for an absent result, or all five fields for a supplied one."""
    if estimated is not None and not isinstance(estimated, bool):
        raise ValueError(f"Invalid estimate flag for {key}: use a boolean")
    if all(value is None for value in values):
        if estimated is None:
            return None
        if not estimated:
            return dict.fromkeys(DAMAGE_QUANTILE_FIELDS)
    if estimated is False or any(value is None for value in values):
        raise ValueError(f"Supply five quantiles or explicitly mark {key} as unestimated")
    amounts = [finite_amount(value, f"quantile for {key}") for value in values]
    if any(lower > upper for lower, upper in zip(amounts, amounts[1:])):
        raise ValueError(f"Damage quantiles must be nondecreasing for {key}")
    return dict(zip(DAMAGE_QUANTILE_FIELDS, amounts))
