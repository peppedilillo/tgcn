"""Print a circular with segments annotated by extracted quantities."""

from datetime import UTC

import click

from gcn_circular_parser import reported
from gcn_circular_parser.circulars import CircularQuantity
from scripts._circular import read_circular_source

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


def _indexed_quantities(circular: CircularQuantity) -> list[tuple[str, reported.Quantity]]:
    """Return quantities labeled with a consecutive index for their type."""
    counts: dict[str, int] = {}
    indexed_quantities = []
    for quantity in circular.quantities:
        counts[quantity.type] = counts.get(quantity.type, 0) + 1
        indexed_quantities.append((f"{QUANTITY_PREFIX[quantity.type]}{counts[quantity.type]:02d}", quantity))
    return indexed_quantities


def _quantities_for_segment(
    indexed_quantities: list[tuple[str, reported.Quantity]], segment_id: int
) -> list[tuple[str, reported.Quantity]]:
    """Return indexed quantities whose tokens reference SEGMENT_ID."""
    return [
        (index, quantity)
        for index, quantity in indexed_quantities
        if segment_id in reported.quantity_source_ids(quantity)
    ]


def _format_circular(circular: CircularQuantity) -> str:
    """Return a quantity-annotated circular in GCN's display format."""
    date = circular.date.astimezone(UTC).strftime("%y/%m/%d %H:%M:%S GMT")
    header = [
        "TITLE:   GCN CIRCULAR",
        f"NUMBER:  {circular.number}",
        f"SUBJECT: {circular.subject}",
        f"DATE:    {date}",
        f"FROM:    {circular.submitter}",
    ]
    indexed_quantities = _indexed_quantities(circular)
    body = "\n\n".join(
        f"{click.style(f'[{KIND_PREFIX[segment.kind]}{segment.id:02d}]', fg=KIND_COLOR[segment.kind])} "
        f"{segment.value}{_format_quantity_tags(_quantities_for_segment(indexed_quantities, segment.id))}"
        for segment in circular.body
    )
    if not indexed_quantities:
        return "\n".join([*header, "", body])

    references = "\n".join(_format_quantity_reference(index, quantity) for index, quantity in indexed_quantities)
    return "\n".join([*header, "", body, "", "QUANTITIES:", references])


def _format_quantity_tags(indexed_quantities: list[tuple[str, reported.Quantity]]) -> str:
    """Return colorized quantity tags prefixed by a separating space."""
    if not indexed_quantities:
        return ""
    return " " + " ".join(
        click.style(f"[{index}]", fg=QUANTITY_COLOR[quantity.type]) for index, quantity in indexed_quantities
    )


def _format_quantity_reference(index: str, quantity: reported.Quantity) -> str:
    """Return an indexed quantity reference with a JSON payload."""
    prefix = click.style(f"[{index}]", fg=QUANTITY_COLOR[quantity.type])
    return f"{prefix}: {quantity.model_dump_json(indent=2)}"


@click.command()
@click.argument(
    "source",
    metavar="CIRCULAR_ID_OR_STDIN",
)
def main(source: str) -> None:
    """Print a circular with quantity tags.

    SOURCE must be its integer GCN ID or - for standard input.
    """
    circular = read_circular_source(source)
    click.echo(_format_circular(CircularQuantity.from_circular(circular)))


if __name__ == "__main__":
    main()
