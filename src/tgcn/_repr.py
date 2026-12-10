"""Shell representations for typed circulars, views and their nested models."""

from enum import Enum

from pydantic import BaseModel
from rich.pretty import pretty_repr


def enum_repr(value: Enum) -> str:
    """Display an enum's class and member name."""
    return f"{type(value).__name__}.{value.name}"


def model_rich_repr(value: BaseModel):
    """Show populated fields and hide the type discriminator."""
    for name, item in value.__repr_args__():
        if name != "type" and item is not None:
            yield name, item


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


class Pretty:
    """Indented display for print, rich and Jupyter. `repr` stays on one line and
    shows missing field."""

    __rich_repr__ = model_rich_repr

    def __str__(self) -> str:
        return pretty_repr(self)

    def _repr_pretty_(self, p, cycle) -> None:
        """Let IPython and Jupyter show the indented layout."""
        p.text(str(self))


def view_rich_repr(value):
    """Display the claims selected by this parsed view."""
    yield "selected", value.selected
