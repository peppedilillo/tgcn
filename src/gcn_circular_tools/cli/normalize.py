"""Print a circular with normalized quantities."""

from datetime import UTC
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
from .._display import display_value as _display_value


def _format_quantity_reference(
    index: str,
    quantity: reported.Quantity,
    reference_year: int,
    segments: list[Segment] | None = None,
) -> str:
    """Return one normalized quantity reference or its unsupported message."""
    prefix = _display.format_quantity_identifier(index, quantity)
    try:
        normalized_quantity = normalized.normalize(quantity, reference_year=reference_year, segments=segments)
    except NotImplementedError as error:
        reason = str(error) or type(error).__name__
        return f"{prefix}: Unsupported normalization: {reason}"
    return f"{prefix}: {json.dumps(_display_value(normalized_quantity), indent=2)}"


def _format_circular(circular: Circular, segments: list[Segment], quantities: list[reported.Quantity]) -> str:
    """Return a quantity-annotated circular with normalized references."""
    indexed_quantities = _display.indexed_quantities(quantities)
    reference_year = circular.date.astimezone(UTC).year
    references = [
        _format_quantity_reference(index, quantity, reference_year, segments) for index, quantity in indexed_quantities
    ]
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
