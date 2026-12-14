"""Stable scenario keys shared by model creation and API lookups."""

import json
from decimal import Decimal


def canonical_parameter_key(values):
    # PostgreSQL stores the decimal number emitted by the JSON encoder.
    # Converting a large float directly to int can expose binary rounding.
    return _encode_parameter_key(values, lambda value: int(Decimal(str(value))))


def legacy_parameter_key(values):
    """Preserve the float conversion used by older migrations."""
    return _encode_parameter_key(values, int)


def _encode_parameter_key(values, integral_float_to_int):
    def normalize(value):
        # JSON numbers do not distinguish between 2 and 2.0. In particular,
        # JavaScript serializes both as 2, including inside arrays and objects.
        if isinstance(value, float) and value.is_integer():
            return integral_float_to_int(value)
        if isinstance(value, dict):
            return {name: normalize(item) for name, item in value.items()}
        if isinstance(value, list):
            return [normalize(item) for item in value]
        return value

    return json.dumps(normalize(values), sort_keys=True, separators=(",", ":"))
