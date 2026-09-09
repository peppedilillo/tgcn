"""Print a circular with segments annotated by extracted quantities."""

import click

from gcn_circular_parser import reported
from gcn_circular_parser.circulars import CircularQuantity
from scripts import _quantity_display
from scripts._circular import read_circular_source

KIND_PREFIX = _quantity_display.KIND_PREFIX
KIND_COLOR = _quantity_display.KIND_COLOR
QUANTITY_COLOR = _quantity_display.QUANTITY_COLOR
QUANTITY_PREFIX = _quantity_display.QUANTITY_PREFIX


def _indexed_quantities(circular: CircularQuantity) -> list[tuple[str, reported.Quantity]]:
    """Return quantities labeled with a consecutive index for their type."""
    return _quantity_display.indexed_quantities(circular)


def _quantities_for_segment(
    indexed_quantities: list[tuple[str, reported.Quantity]], segment_id: int
) -> list[tuple[str, reported.Quantity]]:
    """Return indexed quantities whose tokens reference SEGMENT_ID."""
    return _quantity_display.quantities_for_segment(indexed_quantities, segment_id)


def _format_circular(circular: CircularQuantity) -> str:
    """Return a quantity-annotated circular in GCN's display format."""
    indexed_quantities = _indexed_quantities(circular)
    references = [_format_quantity_reference(index, quantity) for index, quantity in indexed_quantities]
    return _quantity_display.format_annotated_circular(circular, indexed_quantities, "QUANTITIES:", references)


def _format_quantity_tags(indexed_quantities: list[tuple[str, reported.Quantity]]) -> str:
    """Return colorized quantity tags prefixed by a separating space."""
    return _quantity_display.format_quantity_tags(indexed_quantities)


def _format_quantity_reference(index: str, quantity: reported.Quantity) -> str:
    """Return an indexed quantity reference with a JSON payload."""
    prefix = _quantity_display.format_quantity_identifier(index, quantity)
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
