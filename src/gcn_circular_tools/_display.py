"""Shared display helpers for circulars annotated with reported quantities."""

from datetime import UTC

import click

from gcn_circular_parser import reported
from gcn_circular_parser.circulars import CircularQuantity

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
    "flux": "bright_cyan",
    "fluence": "bright_magenta",
}
QUANTITY_PREFIX = {
    "localization": "LOC",
    "magnitude": "MAG",
    "detection_time": "TIM",
    "redshift": "RED",
    "duration": "DUR",
    "flux": "FLX",
    "fluence": "FLU",
}


def indexed_quantities(circular: CircularQuantity) -> list[tuple[str, reported.Quantity]]:
    """Return quantities labeled with a consecutive index for their type."""
    counts: dict[str, int] = {}
    result = []
    for quantity in circular.quantities:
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


def format_annotated_circular(
    circular: CircularQuantity,
    indexed: list[tuple[str, reported.Quantity]],
    section_title: str,
    references: list[str],
) -> str:
    """Return a quantity-annotated circular with a reference section."""
    date = circular.date.astimezone(UTC).strftime("%y/%m/%d %H:%M:%S GMT")
    header = [
        "TITLE:   GCN CIRCULAR",
        f"NUMBER:  {circular.number}",
        f"SUBJECT: {circular.subject}",
        f"DATE:    {date}",
        f"FROM:    {circular.submitter}",
    ]
    body = "\n\n".join(
        f"{click.style(f'[{KIND_PREFIX[segment.kind]}{segment.id:02d}]', fg=KIND_COLOR[segment.kind])} "
        f"{segment.value}{format_quantity_tags(quantities_for_segment(indexed, segment.id))}"
        for segment in circular.body
    )
    if not indexed:
        return "\n".join([*header, "", body])
    return "\n".join([*header, "", body, "", section_title, *references])
