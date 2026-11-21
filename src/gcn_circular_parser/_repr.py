"""Shell representations for parsed results and their nested models."""

from decimal import Decimal
from enum import Enum

from pydantic import BaseModel
from rich.pretty import pretty_repr


def enum_repr(value: Enum) -> str:
    """Display an enum's class and member name."""
    return f"{type(value).__name__}.{value.name}"


def model_repr(value: object) -> str:
    """Lay out nested fields with indentation when they exceed one line."""
    return pretty_repr(value)


def model_rich_repr(value: BaseModel):
    """Show populated fields with exact decimal values rendered as strings."""
    for name, item in value.__repr_args__():
        if name != "type" and item is not None:
            yield name, str(item) if isinstance(item, Decimal) else item


_QUANTITY_FIELD_ORDER = {
    "value": 0,
    "geometry": 0,
    "unit": 1,
    "instruments": 3,
    "references": 4,
}


def quantity_rich_repr(value: BaseModel):
    """Show the measurement first and its provenance last."""
    yield from sorted(model_rich_repr(value), key=lambda field: _QUANTITY_FIELD_ORDER.get(field[0], 2))


def view_rich_repr(value):
    """Display the claims selected by this parsed view."""
    yield "selected", value.selected
