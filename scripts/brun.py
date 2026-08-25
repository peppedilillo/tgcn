"""Run benchmark annotation jobs."""

import asyncio
import json
import os
from pathlib import Path
import time
from typing import Any

import click

from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.circulars import CircularAnnotatedLine
from scripts._manifest import ManifestRecord
from scripts._manifest import read_manifest
from scripts.bsplit import read_jsonl
from scripts.btemplates import circular_id

BATCH_SIZE_DEFAULT = 16


def require_llm_configuration() -> None:
    """Ensure generic LLM connection settings are available."""
    for name in ("LLM_API_KEY", "LLM_BASE_URL"):
        if not os.environ.get(name, "").strip():
            raise click.ClickException(f"{name} is not set.")


def load_circulars(paths: tuple[Path, ...]) -> dict[int, Circular]:
    """Return benchmark circulars indexed by ID from JSONL PATHS."""
    circulars = {}
    for path in paths:
        for record in read_jsonl(path):
            identifier = circular_id(record, path)
            body = record.content.get("body")
            if not isinstance(body, str):
                raise click.ClickException(f"Could not read {path}:{record.line_number}: body must be a string")
            if identifier in circulars:
                raise click.ClickException(
                    f"Could not read {path}:{record.line_number}: duplicate circularId {identifier}"
                )
            try:
                circular = Circular.from_json(json.dumps(record.content).encode("utf-8"))
            except (KeyError, OverflowError, TypeError, ValueError) as error:
                raise click.ClickException(f"Could not read {path}:{record.line_number}: {error}") from error
            circulars[identifier] = circular
    return circulars


def manifest_circulars(
    records: list[ManifestRecord], circulars: dict[int, Circular], split: str
) -> list[tuple[int, Circular]]:
    """Return selected manifest circulars in manifest order."""
    selected = []
    for record in records:
        identifier = record.circular_id
        try:
            circular = circulars[identifier]
        except KeyError as error:
            raise click.ClickException(
                f"Could not read {record.path}:{record.line_number}: circularId {identifier} is not in the circular sources"
            ) from error
        if split == "all" or record.is_devel == (split == "devel"):
            selected.append((identifier, circular))
    return selected


def error_message(error: BaseException) -> str:
    """Return a concise one-line description of ERROR."""
    message = " ".join(str(error).split())
    return message or type(error).__name__


async def annotate_circulars(circulars: list[tuple[int, Circular]], batch_size: int) -> None:
    """Annotate CIRCULARS concurrently and emit ordered benchmark labels."""
    total = len(circulars)
    click.echo(f"Annotating {total} circulars with concurrency {batch_size}...", err=True)
    started_at = time.monotonic()
    successes = 0
    failures = 0
    completed: dict[int, list[dict[str, Any]] | None] = {}
    next_output = 0
    pending = iter(enumerate(circulars))
    in_flight: dict[asyncio.Task[CircularAnnotatedLine], tuple[int, int]] = {}

    def status(_: object | None) -> str:
        """Return the dynamic progress-bar status."""
        eta = f"ETA {progress.format_eta()}" if progress.eta_known else None
        return " ".join(part for part in [eta, f"ok={successes}", f"failed={failures}"] if part)

    progress = click.progressbar(
        length=total,
        label="Annotating",
        file=click.get_text_stream("stderr"),
        fill_char="█",
        empty_char="░",
        show_pos=True,
        show_percent=True,
        show_eta=False,
        item_show_func=status,
    )

    def schedule_next() -> bool:
        """Start the next annotation request, returning whether one existed."""
        try:
            index, (identifier, circular) = next(pending)
        except StopIteration:
            return False
        task = asyncio.create_task(asyncio.to_thread(CircularAnnotatedLine.from_circular, circular))
        in_flight[task] = (index, identifier)
        return True

    for _ in range(min(batch_size, total)):
        schedule_next()

    with progress:
        while in_flight:
            done, _ = await asyncio.wait(in_flight, return_when=asyncio.FIRST_COMPLETED)
            for task in sorted(done, key=lambda completed_task: in_flight[completed_task][0]):
                index, identifier = in_flight.pop(task)
                try:
                    annotated = task.result()
                except Exception as error:
                    failures += 1
                    completed[index] = None
                    schedule_next()
                    progress.update(1)
                    progress.render_finish()
                    click.echo(f"Failed circular {identifier}: {error_message(error)}", err=True)
                else:
                    successes += 1
                    completed[index] = [line.model_dump() for line in annotated.body]
                    schedule_next()
                    progress.update(1)

            while next_output in completed:
                identifier, _ = circulars[next_output]
                lines = completed.pop(next_output)
                click.echo(json.dumps({"circularId": identifier, "lines": lines}, separators=(",", ":")))
                next_output += 1

    elapsed = time.monotonic() - started_at
    click.echo(
        f"Completed {total} circulars in {elapsed:.1f}s: {successes} succeeded, {failures} failed.",
        err=True,
    )


@click.group()
def main() -> None:
    """Run benchmark annotation jobs."""


@main.command()
@click.argument(
    "manifest",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.argument(
    "circulars",
    nargs=-1,
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--batch-size",
    type=click.IntRange(min=1),
    default=BATCH_SIZE_DEFAULT,
    show_default=True,
    help="Maximum number of annotation requests in flight.",
)
@click.option(
    "--split",
    "split_name",
    type=click.Choice(["devel", "valid", "all"]),
    default="all",
    show_default=True,
    help="Manifest split to annotate.",
)
def lines(manifest: Path, circulars: tuple[Path, ...], batch_size: int, split_name: str) -> None:
    """Write annotated lines for every circular in MANIFEST."""
    require_llm_configuration()
    source_circulars = load_circulars(circulars)
    selected = manifest_circulars(read_manifest(manifest), source_circulars, split_name)
    asyncio.run(annotate_circulars(selected, batch_size))


if __name__ == "__main__":
    main()
