"""Print a circular with normalized quantities."""

from dataclasses import fields
from dataclasses import is_dataclass
from datetime import tzinfo
from datetime import UTC
from decimal import Decimal
from enum import Enum
import json

from pathlib import Path

import click

from gcn_circular_parser import normalized
from gcn_circular_parser import reported
from gcn_circular_parser import llm
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.segmenter import Segment

from .. import _configuration, _display, _pipeline
from .._circular import read_circular_source

DISPLAY_FIELD_NAMES: dict[type[object], dict[str, str]] = {
    normalized.EnergyBand: {"start": "start_keV", "end": "end_keV"},
    normalized.RelativeTime: {"offset": "offset_seconds"},
    normalized.T90: {"value": "value_seconds", "uncertainty": "uncertainty_seconds"},
    normalized.T50: {"value": "value_seconds", "uncertainty": "uncertainty_seconds"},
    normalized.Flux: {"integration_duration": "integration_duration_seconds"},
    normalized.Fluence: {
        "value": "value_erg_per_cm2",
        "uncertainty": "uncertainty_erg_per_cm2",
        "integration_duration": "integration_duration_seconds",
    },
    normalized.SkyPosition: {"ra": "ra_degrees", "dec": "dec_degrees"},
    normalized.Circle: {"radius": "radius_degrees"},
    normalized.RadialSystematic: {"error": "error_degrees"},
    normalized.SystematicMixtureComponent: {"error": "error_degrees", "weight": "weight_percent"},
    normalized.Rectangle: {
        "ra_minus": "ra_minus_degrees",
        "ra_plus": "ra_plus_degrees",
        "dec_minus": "dec_minus_degrees",
        "dec_plus": "dec_plus_degrees",
    },
    normalized.Ellipse: {
        "semi_major": "semi_major_degrees",
        "semi_minor": "semi_minor_degrees",
        "orientation": "orientation_degrees",
    },
    normalized.Annulus: {
        "inner_radius": "inner_radius_degrees",
        "outer_radius": "outer_radius_degrees",
    },
}


def _display_value(value: object, *, exponential: bool = False) -> object:
    """Return a JSON-ready value for terminal display only."""
    if isinstance(value, Decimal):
        return format(value, "E") if exponential else str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, tzinfo):
        return value.tzname(None) or str(value)
    if is_dataclass(value) and not isinstance(value, type):
        field_names = DISPLAY_FIELD_NAMES.get(type(value), {})
        return {
            "type": type(value).__name__,
            **{
                field_names.get(field.name, field.name): _display_value(
                    getattr(value, field.name),
                    exponential=exponential
                    or isinstance(value, (normalized.Flux, normalized.Fluence))
                    and field.name in {"value", "uncertainty"},
                )
                for field in fields(value)
            },
        }
    if isinstance(value, (tuple, list)):
        return [_display_value(item, exponential=exponential) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Cannot display {type(value).__name__}.")


def _format_quantity_reference(
    index: str,
    quantity: reported.Quantity,
    reference_year: int,
) -> str:
    """Return one normalized quantity reference or its unsupported message."""
    prefix = _display.format_quantity_identifier(index, quantity)
    try:
        normalized_quantity = normalized.normalize(quantity, reference_year=reference_year)
    except NotImplementedError as error:
        reason = str(error) or type(error).__name__
        return f"{prefix}: Unsupported normalization: {reason}"
    return f"{prefix}: {json.dumps(_display_value(normalized_quantity), indent=2)}"


def _format_circular(circular: Circular, segments: list[Segment], quantities: list[reported.Quantity]) -> str:
    """Return a quantity-annotated circular with normalized references."""
    indexed_quantities = _display.indexed_quantities(quantities)
    reference_year = circular.date.astimezone(UTC).year
    references = [_format_quantity_reference(index, quantity, reference_year) for index, quantity in indexed_quantities]
    return _display.format_annotated_circular(
        circular,
        segments,
        indexed_quantities,
        "NORMALIZED QUANTITIES:",
        references,
    )


@click.command()
@_configuration.config_option
@click.argument(
    "source",
    metavar="CIRCULAR_ID_OR_STDIN",
)
def main(source: str, config_path: Path) -> None:
    """Print a circular with normalized quantities.

    SOURCE must be its integer GCN ID or - for standard input.
    """
    parser = _configuration.load_parser(config_path, lines=True, quantities=True)
    circular = read_circular_source(source)
    calls: list[tuple[str, llm.Meta]] = []
    try:
        segments, quantities = _pipeline.extract_quantities(
            circular,
            parser=parser,
            on_call=lambda stage, meta: calls.append((stage, meta)),
        )
        click.echo(_format_circular(circular, segments, quantities))
    finally:
        if calls:
            click.echo("\n" + _display.format_call_summary(calls))


if __name__ == "__main__":
    main()
