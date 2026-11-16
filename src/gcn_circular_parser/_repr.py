"""Compact shell representations; formatting never changes stored values."""

from datetime import tzinfo
from decimal import Decimal
from enum import Enum
from functools import cache

from pydantic import BaseModel


def decimal_repr(value: Decimal) -> str:
    """Display six significant digits, marking actual rounding."""
    if not value.is_finite():
        return str(value)
    text = format(value, ".6g")
    return f"≈{text}" if Decimal(text) != value else text


def enum_repr(value: Enum) -> str:
    """Display an enum's class and member name."""
    return f"{type(value).__name__}.{value.name}"


def _value_repr(value: object) -> str:
    """Format a value using compact decimal, enum, and timezone previews."""
    if value is Ellipsis:
        return "..."
    if isinstance(value, Decimal):
        return decimal_repr(value)
    if isinstance(value, Enum):
        return enum_repr(value)
    if isinstance(value, tzinfo):
        return repr(value.tzname(None) or str(value))
    return repr(value)


@cache
def _policies():
    """Return the expanded fields and display units for each model type."""
    # Resolve types only when rendering, after the model modules have loaded.
    from . import claims
    from . import normalized as n

    expanded = {
        n.DetectionTime: {"value"},
        n.T90: {"value", "uncertainty"},
        n.T50: {"value", "uncertainty"},
        n.Magnitude: {"value", "uncertainty", "band", "system"},
        n.Redshift: {"value", "uncertainty", "method"},
        n.HEFlux: {"value", "unit", "uncertainty", "is_peak"},
        n.HEFluence: {"value", "uncertainty"},
        n.RadioFlux: {"value", "unit", "uncertainty", "measurement", "frequency"},
        n.Localization: {"geometry"},
        n.Polygon: {"center"},
        n.SystematicMixture: set(),
        claims.Claim: {"subject"},
    }
    units = {
        n.T90: "s",
        n.T50: "s",
        n.RelativeTime: "s",
        n.HEFluence: "erg/cm²",
        n.EnergyBand: "keV",
        n.FrequencyRange: "GHz",
        n.SkyPosition: "deg",
        n.Circle: "deg",
        n.Rectangle: "deg",
        n.Ellipse: "deg",
        n.Annulus: "deg",
        n.RadialSystematic: "deg",
        n.SystematicMixtureComponent: "deg",
    }
    return expanded, units


def _display_fields(items, model_type: type):
    """Yield nonempty fields, abbreviating details and adding display units."""
    expanded, units = _policies()
    visible = expanded.get(model_type)
    for name, item in items:
        if name == "type":
            continue
        if item is None or (isinstance(item, (list, tuple, dict)) and not item):
            continue
        show = isinstance(item, (list, tuple)) or visible is None or name in visible
        yield name, item if show else Ellipsis
    if model_type in units:
        yield "unit", units[model_type]


def _compact(value: object, items, model_type: type | None = None) -> str:
    """Build a compact model repr from its display fields."""
    model_type = model_type or type(value)
    parts = [f"{name}={_value_repr(item)}" for name, item in _display_fields(items, model_type)]
    return f"{model_type.__name__}({', '.join(parts)})"


class _ReprText:
    """Keep scalar formatting intact while Rich lays out surrounding objects."""

    def __init__(self, value: object):
        """Store a value for custom scalar formatting in Rich."""
        self.value = value

    def __repr__(self) -> str:
        """Return the wrapped value's compact preview."""
        return _value_repr(self.value)


def _rich_value(value: object):
    """Wrap custom scalars for Rich, including those inside sequences."""
    if value is Ellipsis or isinstance(value, (Decimal, Enum, tzinfo)):
        return _ReprText(value)
    if isinstance(value, list):
        return [_rich_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_rich_value(item) for item in value)
    return value


def _rich_fields(items, model_type: type):
    """Yield display fields with values prepared for Rich."""
    for name, value in _display_fields(items, model_type):
        yield name, _rich_value(value)


def model_repr(value: BaseModel) -> str:
    """Return a compact model repr, keeping Pydantic's repr for subjects."""
    from . import claims

    if isinstance(value, claims.Subject):
        return BaseModel.__repr__(value)
    model_type = claims.Claim if isinstance(value, claims.Claim) else type(value)
    return _compact(value, ((name, getattr(value, name)) for name in type(value).model_fields), model_type)


def model_str(value: BaseModel) -> str:
    """Return a compact model string, keeping Pydantic's str for subjects."""
    from . import claims

    if isinstance(value, claims.Subject):
        return BaseModel.__str__(value)
    return model_repr(value)


def parsed_repr(value) -> str:
    """Display a parsed result with its claims."""
    return f"Parsed(claims={value.claims!r})"


def model_rich_repr(value: BaseModel):
    """Yield model fields for Rich to wrap and indent."""
    from . import claims

    if isinstance(value, claims.Subject):
        yield from value.__repr_args__()
        return
    model_type = claims.Claim if isinstance(value, claims.Claim) else type(value)
    yield from _rich_fields(((name, getattr(value, name)) for name in type(value).model_fields), model_type)


def parsed_rich_repr(value):
    """Expose a parsed result's claims for Rich to wrap and indent."""
    yield "claims", value.claims
