"""Print a circular with segments annotated by extracted quantities."""

from pathlib import Path

import click

from gcn_circular_parser import reported
from gcn_circular_parser import llm
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.segmenter import Segment

from .. import _configuration, _display, _pipeline
from .._circular import read_circular_source

KIND_PREFIX = _display.KIND_PREFIX
KIND_COLOR = _display.KIND_COLOR
QUANTITY_COLOR = _display.QUANTITY_COLOR
QUANTITY_PREFIX = _display.QUANTITY_PREFIX


def _indexed_quantities(quantities: list[reported.Quantity]) -> list[tuple[str, reported.Quantity]]:
    """Return quantities labeled with a consecutive index for their type."""
    return _display.indexed_quantities(quantities)


def _quantities_for_segment(
    indexed_quantities: list[tuple[str, reported.Quantity]], segment_id: int
) -> list[tuple[str, reported.Quantity]]:
    """Return indexed quantities whose tokens reference SEGMENT_ID."""
    return _display.quantities_for_segment(indexed_quantities, segment_id)


def _format_circular(circular: Circular, segments: list[Segment], quantities: list[reported.Quantity]) -> str:
    """Return a quantity-annotated circular in GCN's display format."""
    indexed_quantities = _indexed_quantities(quantities)
    references = [_format_quantity_reference(index, quantity) for index, quantity in indexed_quantities]
    return _display.format_annotated_circular(circular, segments, indexed_quantities, "QUANTITIES:", references)


def _format_quantity_tags(indexed_quantities: list[tuple[str, reported.Quantity]]) -> str:
    """Return colorized quantity tags prefixed by a separating space."""
    return _display.format_quantity_tags(indexed_quantities)


def _format_quantity_reference(index: str, quantity: reported.Quantity) -> str:
    """Return an indexed quantity reference with a JSON payload."""
    prefix = _display.format_quantity_identifier(index, quantity)
    return f"{prefix}: {quantity.model_dump_json(indent=2)}"


@click.command()
@_configuration.config_option
@click.argument(
    "source",
    metavar="CIRCULAR_ID_OR_STDIN",
)
def main(source: str, config_path: Path) -> None:
    """Print a circular with quantity tags.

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
