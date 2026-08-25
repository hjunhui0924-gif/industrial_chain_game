from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

TWO_PLACES = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")
QUANTITY_PLACES = Decimal("0.0001")


def D(value: object) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def quantize_ratio(value: Decimal) -> Decimal:
    return value.quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


def quantize_quantity(value: Decimal) -> Decimal:
    """Keep sub-unit recipe consumption visible without changing money precision."""
    return value.quantize(QUANTITY_PLACES, rounding=ROUND_HALF_UP)


def clamp(value: Decimal, minimum: Decimal, maximum: Decimal) -> Decimal:
    return max(minimum, min(value, maximum))


def to_jsonable(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: to_jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_jsonable(item) for item in value]
    if hasattr(value, "model_dump"):
        return to_jsonable(value.model_dump())
    return value


def dumps(value: object) -> str:
    return json.dumps(to_jsonable(value), ensure_ascii=False)


def average(values: Iterable[Decimal], default: Decimal = Decimal("0")) -> Decimal:
    items = list(values)
    if not items:
        return default
    return sum(items, Decimal("0")) / Decimal(len(items))
