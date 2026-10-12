"""Print a circular's claims with normalized measurements."""

import json
from pathlib import Path

import click

from gcn_circular_parser import llm
from gcn_circular_parser.parser import Parsed
from gcn_circular_parser.circulars import Circular

from .. import _configuration, _display
from .._circular import read_circular_source


def _format_circular(circular: Circular, parsed: Parsed) -> str:
    payload = [
        {
            "subject": claim.subject.model_dump(mode="json"),
            "propositions": [proposition.model_dump(mode="json") for proposition in claim.propositions],
            "quantities": [_display.display_value(quantity) for quantity in claim.quantities],
        }
        for claim in parsed.claims
    ]
    return "\n".join(
        [
            _display.format_circular_header(circular),
            "",
            circular.body,
            "",
            "CLAIMS:",
            json.dumps(payload, indent=2, ensure_ascii=False),
        ]
    )


@click.command()
@_configuration.config_option
@click.argument(
    "source",
    metavar="CIRCULAR_ID_OR_STDIN",
)
def main(source: str, config_path: Path) -> None:
    """Print a circular's claims with normalized measurements.

    SOURCE must be its integer GCN ID or - for standard input.
    """
    parser = _configuration.load_parser(config_path, lines=True, quantities=True, claims=True)
    circular = read_circular_source(source)
    calls: list[tuple[str, llm.Meta]] = []
    try:
        parsed = parser.parse(circular, on_call=lambda meta: calls.append(("parse", meta)))
        click.echo(_format_circular(circular, parsed))
    finally:
        if calls:
            click.echo("\n" + _display.format_call_summary(calls))


if __name__ == "__main__":
    main()
