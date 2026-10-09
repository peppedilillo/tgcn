"""Print a circular's claims with normalized measurements."""

import json
from pathlib import Path

import click

from gcn_circular_parser import claims, llm, normalized
from gcn_circular_parser.circulars import Circular

from .. import _configuration, _display
from .._circular import read_circular_source


def _format_circular(circular: Circular, parsed: list[claims.Claim[normalized.Quantity]]) -> str:
    payload = [
        {
            "subject": claim.subject,
            "aliases": claim.aliases,
            "citations": claim.citations,
            "assertions": [assertion.model_dump(mode="json") for assertion in claim.assertions],
            "measures": [_display.display_value(quantity) for quantity in claim.measures],
        }
        for claim in parsed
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
