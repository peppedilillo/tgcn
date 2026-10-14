"""Shared display helpers for circulars, claims, quantities, and model calls."""

from dataclasses import fields, is_dataclass
from datetime import UTC, tzinfo
from decimal import Decimal
from enum import Enum

import click

from gcn_circular_parser import llm, normalized, reported
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.segmenter import Segment

KIND_PREFIX = {
    "authors": "A",
    "table": "T",
    "other": "S",
}
KIND_COLOR = {
    "authors": "yellow",
    "table": "red",
    "other": "white",
}
QUANTITY_COLOR = {
    "localization": "green",
    "magnitude": "blue",
    "detection_time": "cyan",
    "redshift": "yellow",
    "duration": "red",
    "he_flux": "bright_cyan",
    "radio_flux": "bright_blue",
    "he_fluence": "bright_magenta",
}
QUANTITY_PREFIX = {
    "localization": "LOC",
    "magnitude": "MAG",
    "detection_time": "TIM",
    "redshift": "RED",
    "duration": "DUR",
    "he_flux": "FLX",
    "radio_flux": "RFL",
    "he_fluence": "FLU",
}


DISPLAY_FIELD_NAMES: dict[type[object], dict[str, str]] = {
    normalized.EnergyBand: {"start": "start_keV", "end": "end_keV"},
    normalized.RelativeTime: {"offset": "offset_seconds"},
    normalized.T90: {"value": "value_seconds", "uncertainty": "uncertainty_seconds"},
    normalized.T50: {"value": "value_seconds", "uncertainty": "uncertainty_seconds"},
    normalized.RadioFlux: {"frequency": "frequency_ghz"},
    normalized.FrequencyRange: {"start": "start_ghz", "end": "end_ghz"},
    normalized.HEFlux: {"integration_duration": "integration_duration_seconds"},
    normalized.HEFluence: {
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


def display_value(value: object, *, exponential: bool = False) -> object:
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
                field_names.get(field.name, field.name): display_value(
                    getattr(value, field.name),
                    exponential=exponential
                    or isinstance(value, (normalized.HEFlux, normalized.HEFluence))
                    and field.name in {"value", "uncertainty"},
                )
                for field in fields(value)
            },
        }
    if isinstance(value, (tuple, list)):
        return [display_value(item, exponential=exponential) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Cannot display {type(value).__name__}.")


def format_call_summary(calls: list[tuple[str, llm.Meta]]) -> str:
    """Format model calls as a compact table, or return empty text.

    Args:
        calls: Stage names and metadata in invocation order.

    Returns:
        A styled table with unknown token counts shown as an em dash.
    """
    if not calls:
        return ""

    headers = ["Stage", "Model", "Status", "Time", "Input", "Output", "Cached", "Reasoning"]
    rows = []
    for stage, meta in calls:
        usage = meta.usage
        counts = [usage.input, usage.output, usage.cached_input, usage.reasoning] if usage is not None else [None] * 4
        rows.append(
            [
                stage,
                meta.settings["model"],
                "OK" if meta.success else "FAILED",
                f"{meta.elapsed_seconds:.1f}s",
                *(f"{count:,}" if count is not None else "—" for count in counts),
            ]
        )

    widths = [max(len(row[index]) for row in [headers, *rows]) for index in range(len(headers))]

    def format_row(row: list[str], *, styled: bool = False) -> str:
        cells = [
            value.ljust(width) if index < 3 else value.rjust(width)
            for index, (value, width) in enumerate(zip(row, widths))
        ]
        # Pad before styling so escape sequences do not affect alignment.
        if styled:
            cells[2] = click.style(cells[2], fg="green" if row[2] == "OK" else "red")
        return "  ".join(cells).rstrip()

    return "\n".join(
        [
            click.style("LLM CALLS:", bold=True),
            format_row(headers),
            *(format_row(row, styled=True) for row in rows),
        ]
    )


def indexed_quantities(quantities: list[reported.Quantity]) -> list[tuple[str, reported.Quantity]]:
    """Return quantities labeled with a consecutive index for their type."""
    counts: dict[str, int] = {}
    result = []
    for quantity in quantities:
        counts[quantity.type] = counts.get(quantity.type, 0) + 1
        result.append((f"{QUANTITY_PREFIX[quantity.type]}{counts[quantity.type]:02d}", quantity))
    return result


def quantities_for_segment(
    indexed: list[tuple[str, reported.Quantity]], segment_id: int
) -> list[tuple[str, reported.Quantity]]:
    """Return indexed quantities whose tokens reference SEGMENT_ID."""
    return [(index, quantity) for index, quantity in indexed if segment_id in reported.quantity_source_ids(quantity)]


def format_quantity_identifier(index: str, quantity: reported.Quantity) -> str:
    """Return a colorized quantity identifier."""
    return click.style(f"[{index}]", fg=QUANTITY_COLOR[quantity.type])


def format_quantity_tags(indexed: list[tuple[str, reported.Quantity]]) -> str:
    """Return colorized quantity tags prefixed by a separating space."""
    if not indexed:
        return ""
    return " " + " ".join(format_quantity_identifier(index, quantity) for index, quantity in indexed)


def format_circular_header(circular: Circular) -> str:
    date = circular.date.astimezone(UTC).strftime("%y/%m/%d %H:%M:%S GMT")
    return "\n".join(
        [
            "TITLE:   GCN CIRCULAR",
            f"NUMBER:  {circular.circularId}",
            f"SUBJECT: {circular.subject}",
            f"DATE:    {date}",
            f"FROM:    {circular.submitter}",
        ]
    )


def format_annotated_circular(
    circular: Circular,
    segments: list[Segment],
    indexed: list[tuple[str, reported.Quantity]],
    section_title: str,
    references: list[str],
) -> str:
    """Return a quantity-annotated circular with a reference section."""
    header = format_circular_header(circular)
    body = "\n\n".join(
        f"{click.style(f'[{KIND_PREFIX[segment.kind]}{segment.id:02d}]', fg=KIND_COLOR[segment.kind])} "
        f"{segment.value}{format_quantity_tags(quantities_for_segment(indexed, segment.id))}"
        for segment in segments
    )
    if not indexed:
        return "\n".join([header, "", body])
    return "\n".join([header, "", body, "", section_title, *references])
