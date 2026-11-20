"""Archive prompts, response schemas, and a worked Decisions request."""

from dataclasses import dataclass
import json
from pathlib import Path

import click
from openai.lib._pydantic import to_strict_json_schema

from gcn_circular_parser import __version__
from gcn_circular_parser import __version_parser__
from gcn_circular_parser.llm import _Claims
from gcn_circular_parser.llm import _LineAnnotations
from gcn_circular_parser.llm import _line_decision_request
from gcn_circular_parser.llm import _Quantities
from gcn_circular_parser.prompts import ANNOTATE_LINES_PROMPT
from gcn_circular_parser.prompts import CLAIMS_PROMPT
from gcn_circular_parser.prompts import QUANTITIES_PROMPT
from gcn_circular_parser.segmenter import Line


@dataclass
class ResponsesReference:
    """Prompt and strict output schema for a Responses request."""

    prompt: str
    schema: dict


@dataclass
class DecisionsReference:
    """Complete state and questions for a Decisions request."""

    state: dict
    questions: dict


@dataclass
class LinesReference:
    """References for the two line annotation APIs."""

    decisions: DecisionsReference
    responses: ResponsesReference


@dataclass
class StageReference:
    """Reference for an extraction stage using Responses."""

    responses: ResponsesReference


@dataclass
class Reference:
    """Parser reference organized by stage, API, and file content.

    Attributes:
        lines: Line annotation requests for Decisions and Responses.
        quantities: Quantity extraction request.
        claims: Claim extraction request.
    """

    lines: LinesReference
    quantities: StageReference
    claims: StageReference


def parser_reference() -> Reference:
    """Return a reference for the installed parser."""
    decisions = _line_decision_request(
        [
            Line(id=0, value="Observer reports:"),
            Line(id=1, value=""),
            Line(id=2, value="We detected a source."),
        ]
    )
    return Reference(
        lines=LinesReference(
            decisions=DecisionsReference(**decisions),
            responses=ResponsesReference(
                ANNOTATE_LINES_PROMPT,
                to_strict_json_schema(_LineAnnotations),
            ),
        ),
        quantities=StageReference(
            responses=ResponsesReference(
                QUANTITIES_PROMPT,
                to_strict_json_schema(_Quantities),
            ),
        ),
        claims=StageReference(
            responses=ResponsesReference(
                CLAIMS_PROMPT,
                to_strict_json_schema(_Claims),
            ),
        ),
    )


def write_reference(outdir: Path, r: Reference) -> None:
    """Write prompts and JSON reference files beneath the exact destination.

    Args:
        outdir: Destination directory, created as needed.
        r: Reference to write. Prompts are preserved verbatim; JSON uses
            two-space indentation and a final newline.
    """
    def write_text(name: str, content: str) -> None:
        path = outdir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")

    def write_json(name: str, content: dict) -> None:
        write_text(name, json.dumps(content, ensure_ascii=False, indent=2) + "\n")

    write_json("lines/decisions/state.json", r.lines.decisions.state)
    write_json("lines/decisions/questions.json", r.lines.decisions.questions)
    write_text("lines/responses/prompt.txt", r.lines.responses.prompt)
    write_json("lines/responses/schema.json", r.lines.responses.schema)
    write_text("quantities/responses/prompt.txt", r.quantities.responses.prompt)
    write_json("quantities/responses/schema.json", r.quantities.responses.schema)
    write_text("claims/responses/prompt.txt", r.claims.responses.prompt)
    write_json("claims/responses/schema.json", r.claims.responses.schema)


@click.command()
@click.argument(
    "archive_root",
    type=click.Path(file_okay=False, writable=True, path_type=Path),
    help="Directory containing versioned parser references.",
)
def main(archive_root: Path) -> None:
    """Archive the installed parser reference under ARCHIVE_ROOT.

    Each directory is named with the package version and parser revision. The directory
    need not to exist already.

    \b
    Usage examples:
      reference tests/parser_reference
    """
    destination = archive_root / f"{__version__}-{__version_parser__}"
    r = parser_reference()
    try:
        write_reference(destination, r)
    except OSError as error:
        raise click.ClickException(f"Could not write {destination}: {error}") from error
    click.echo(destination)


if __name__ == "__main__":
    main()
