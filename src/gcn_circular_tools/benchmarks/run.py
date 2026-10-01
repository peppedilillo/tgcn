"""Run benchmark annotation jobs."""

import asyncio
from dataclasses import asdict
from functools import partial
import json
from pathlib import Path
import sys
import time
from typing import Any

import click
from pydantic import ValidationError

from gcn_circular_parser.circulars import Circular
from gcn_circular_parser import llm, reported
from gcn_circular_parser.segmenter import Segment
from gcn_circular_parser.config import missing_llm_settings
from gcn_circular_parser.segmenter import AnnotatedLine

from .. import _pipeline
from ._results import read_results
from ._manifest import circular_id
from ._manifest import ManifestRecord
from ._manifest import read_jsonl
from ._manifest import read_manifest

BATCH_SIZE_DEFAULT = 16


def require_llm_configuration(*, lines: bool, quantities: bool) -> None:
    """Ensure generic LLM connection settings are available."""
    required = {"LLM_API_KEY", "LLM_BASE_URL"}
    if lines:
        required.add("LINES_LLM_MODEL")
    if quantities:
        required.add("QUANTITIES_LLM_MODEL")
    missing = [name for name in missing_llm_settings() if name in required]
    if missing:
        raise click.ClickException(f"{missing[0]} is not set.")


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


def manifest_circulars(records: list[ManifestRecord], circulars: dict[int, Circular]) -> list[tuple[int, Circular]]:
    """Return every manifest circular in manifest order."""
    selected = []
    for record in records:
        identifier = record.circular_id
        try:
            circular = circulars[identifier]
        except KeyError as error:
            raise click.ClickException(
                f"Could not read {record.path}:{record.line_number}: circularId {identifier} is not in the circular sources"
            ) from error
        selected.append((identifier, circular))
    return selected


def read_run_manifest(manifest: Path, allow_duplicates: bool) -> list[ManifestRecord]:
    """Read MANIFEST from a file or standard input."""
    source = sys.stdin if manifest == Path("-") else None
    return read_manifest(manifest, source, allow_duplicates)


def error_message(error: BaseException) -> str:
    """Return a concise one-line description of ERROR."""
    message = " ".join(str(error).split())
    return message or type(error).__name__


def load_annotated_lines(
    path: Path, records: list[ManifestRecord], circulars: dict[int, Circular]
) -> dict[int, list[AnnotatedLine]]:
    """Read validated annotations for every circular in the manifest.

    Extra records are accepted so a complete annotations file can be used with
    a manifest excerpt. Only manifest records must match a circular source.
    """
    annotations = {}
    locations = {}
    for record in read_results(path):
        identifier = circular_id(record, path)
        if identifier in annotations:
            raise click.ClickException(f"Could not read {path}:{record.line_number}: duplicate circularId {identifier}")

        content = record.content.get("lines")
        if content is None:
            raise click.ClickException(f"Could not read {path}:{record.line_number}: lines must not be null")
        if not isinstance(content, list):
            raise click.ClickException(f"Could not read {path}:{record.line_number}: lines must be a list")
        try:
            lines = [AnnotatedLine.model_validate(line) for line in content]
        except ValidationError as error:
            raise click.ClickException(
                f"Could not read {path}:{record.line_number}: invalid line annotations: {error_message(error)}"
            ) from error
        annotations[identifier] = lines
        locations[identifier] = record.line_number

    for record in records:
        identifier = record.circular_id
        try:
            lines = annotations[identifier]
        except KeyError as error:
            raise click.ClickException(
                f"Could not read {path}: missing lines for manifest circularId {identifier}"
            ) from error

        expected = [(index, value) for index, value in enumerate(circulars[identifier].body.splitlines())]
        actual = [(line.id, line.value) for line in lines]
        if actual != expected:
            raise click.ClickException(
                f"Could not read {path}:{locations[identifier]}: lines must annotate every body line exactly once "
                "with its original ID and value"
            )
    return annotations


def collect_call(calls: list[dict[str, Any]], stage: str, summary: llm.Meta) -> None:
    """Append a complete call summary tagged with its pipeline stage."""
    calls.append({"stage": stage, **asdict(summary)})


async def annotate_circulars(circulars: list[tuple[int, Circular]], batch_size: int) -> None:
    """Annotate CIRCULARS concurrently and emit ordered benchmark labels."""
    total = len(circulars)
    click.echo(f"Annotating {total} circulars with concurrency {batch_size}...", err=True)
    started_at = time.monotonic()
    successes = 0
    failures = 0
    completed: dict[int, list[dict[str, Any]] | None] = {}
    call_summaries: dict[int, list[dict[str, Any]]] = {}
    next_output = 0
    pending = iter(enumerate(circulars))
    in_flight: dict[asyncio.Task[list[AnnotatedLine]], tuple[int, int]] = {}

    def status(_: object | None) -> str:
        """Return the dynamic progress-bar status."""
        eta = f"ETA {progress.format_eta()}" if progress.eta_known else None
        return " ".join(part for part in [eta, f"ok={successes}", f"failed={failures}"] if part)

    progress = click.progressbar(
        length=total,
        label="Annotating",
        file=sys.stderr,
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
        calls = call_summaries[index] = []
        task = asyncio.create_task(
            asyncio.to_thread(
                _pipeline.annotate_lines,
                circular,
                on_call=partial(collect_call, calls),
            )
        )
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
                    completed[index] = [line.model_dump() for line in annotated]
                    schedule_next()
                    progress.update(1)

            while next_output in completed:
                identifier, _ = circulars[next_output]
                lines = completed.pop(next_output)
                click.echo(
                    json.dumps(
                        {"meta": call_summaries.pop(next_output), "data": {"circularId": identifier, "lines": lines}},
                        separators=(",", ":"),
                    )
                )
                next_output += 1

    elapsed = time.monotonic() - started_at
    click.echo(
        f"Completed {total} circulars in {elapsed:.1f}s: {successes} succeeded, {failures} failed.",
        err=True,
    )


async def extract_circular_quantities(
    circulars: list[tuple[int, Circular]], annotations: dict[int, list[AnnotatedLine]] | None, batch_size: int
) -> None:
    """Extract quantities concurrently and emit them in manifest order."""
    total = len(circulars)
    click.echo(f"Extracting quantities from {total} circulars with concurrency {batch_size}...", err=True)
    started_at = time.monotonic()
    successes = 0
    failures = 0
    completed: dict[int, tuple[list[Segment], list[reported.Quantity]] | None] = {}
    call_summaries: dict[int, list[dict[str, Any]]] = {}
    next_output = 0
    pending = iter(enumerate(circulars))
    in_flight: dict[asyncio.Task[tuple[list[Segment], list[reported.Quantity]]], tuple[int, int]] = {}

    def status(_: object | None) -> str:
        """Return the dynamic progress-bar status."""
        eta = f"ETA {progress.format_eta()}" if progress.eta_known else None
        return " ".join(part for part in [eta, f"ok={successes}", f"failed={failures}"] if part)

    progress = click.progressbar(
        length=total,
        label="Extracting quantities",
        file=sys.stderr,
        fill_char="█",
        empty_char="░",
        show_pos=True,
        show_percent=True,
        show_eta=False,
        item_show_func=status,
    )

    def schedule_next() -> bool:
        """Start the next extraction request, returning whether one existed."""
        try:
            index, (identifier, circular) = next(pending)
        except StopIteration:
            return False
        lines = annotations[identifier] if annotations is not None else None
        calls = call_summaries[index] = []
        task = asyncio.create_task(
            asyncio.to_thread(
                _pipeline.extract_quantities,
                circular,
                lines=lines,
                on_call=partial(collect_call, calls),
            )
        )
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
                    completed[index] = task.result()
                except Exception as error:
                    failures += 1
                    completed[index] = None
                    schedule_next()
                    progress.update(1)
                    progress.render_finish()
                    click.echo(f"Failed circular {identifier}: {error_message(error)}", err=True)
                else:
                    successes += 1
                    schedule_next()
                    progress.update(1)

            while next_output in completed:
                identifier, _ = circulars[next_output]
                extraction = completed.pop(next_output)
                segments = (
                    [segment.model_dump(mode="json") for segment in extraction[0]] if extraction is not None else None
                )
                quantities = (
                    [quantity.model_dump(mode="json") for quantity in extraction[1]] if extraction is not None else None
                )
                click.echo(
                    json.dumps(
                        {
                            "meta": call_summaries.pop(next_output),
                            "data": {"circularId": identifier, "segments": segments, "quantities": quantities},
                        },
                        separators=(",", ":"),
                    )
                )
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
    type=click.Path(exists=True, dir_okay=False, readable=True, allow_dash=True, path_type=Path),
)
@click.argument(
    "circulars",
    nargs=-1,
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--allow-duplicate",
    is_flag=True,
    help="Allow repeated circular IDs in the manifest.",
)
@click.option(
    "--batch-size",
    type=click.IntRange(min=1),
    default=BATCH_SIZE_DEFAULT,
    show_default=True,
    help="Maximum number of annotation requests in flight.",
)
def lines(manifest: Path, circulars: tuple[Path, ...], allow_duplicate: bool, batch_size: int) -> None:
    """Write annotated lines for every circular in MANIFEST; use - for standard input."""
    require_llm_configuration(lines=True, quantities=False)
    source_circulars = load_circulars(circulars)
    selected = manifest_circulars(read_run_manifest(manifest, allow_duplicate), source_circulars)
    asyncio.run(annotate_circulars(selected, batch_size))


@main.command()
@click.argument(
    "manifest",
    type=click.Path(exists=True, dir_okay=False, readable=True, allow_dash=True, path_type=Path),
)
@click.argument(
    "circulars",
    nargs=-1,
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--allow-duplicate",
    is_flag=True,
    help="Allow repeated circular IDs in the manifest.",
)
@click.option(
    "--batch-size",
    type=click.IntRange(min=1),
    default=BATCH_SIZE_DEFAULT,
    show_default=True,
    help="Maximum number of quantity requests in flight.",
)
@click.option(
    "--lines",
    "lines_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="JSONL file containing precomputed annotated lines.",
)
def quantities(
    manifest: Path,
    circulars: tuple[Path, ...],
    allow_duplicate: bool,
    batch_size: int,
    lines_path: Path | None,
) -> None:
    """Write extracted quantities for every circular in MANIFEST; use - for standard input."""
    require_llm_configuration(lines=lines_path is None, quantities=True)
    source_circulars = load_circulars(circulars)
    records = read_run_manifest(manifest, allow_duplicate)
    selected = manifest_circulars(records, source_circulars)
    annotations = load_annotated_lines(lines_path, records, source_circulars) if lines_path is not None else None
    asyncio.run(extract_circular_quantities(selected, annotations, batch_size))


if __name__ == "__main__":
    main()
