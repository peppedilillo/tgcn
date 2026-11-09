"""Run benchmark pipeline jobs."""

import asyncio
from collections.abc import Callable
from copy import deepcopy
from functools import partial
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
from threading import Event
import time
from typing import Any, NamedTuple, TextIO

import click
from pydantic import StrictInt
from pydantic import TypeAdapter
from pydantic import ValidationError

from gcn_circular_parser import circulars as circular_module
from gcn_circular_parser import claims
from gcn_circular_parser import llm
from gcn_circular_parser import normalized
from gcn_circular_parser import reported
from gcn_circular_parser import segmenter
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.config import Configuration
from gcn_circular_parser.config import get_api_key
from gcn_circular_parser.parser import Parsed
from gcn_circular_parser.parser import Parser
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_parser.segmenter import Segment

from ._jsonl import circular_id
from ._jsonl import JsonlRecord
from ._jsonl import read_jsonl
from ._progress import configure_logging
from ._progress import Progress

BATCH_SIZE_DEFAULT = 16
CHECKPOINT_INTERVAL_SECONDS = 30.0
logger = logging.getLogger(__name__)

type Worker = Callable[[Circular, dict[str, Any], OnCall], None]
type OnCall = Callable[[str, llm.Meta], None]


def load_parser(
    path: Path,
    *,
    lines: bool = False,
    quantities: bool = False,
    claims: bool = False,
) -> Parser:
    """Load configuration and check required stages before command work.

    Args:
        path: JSON configuration file.
        lines: Whether the command needs line annotation.
        quantities: Whether the command needs quantity extraction.
        claims: Whether the command needs claims extraction.

    Returns:
        A parser with validated configuration and explicit credentials.

    Raises:
        click.ClickException: Configuration or credentials are unavailable.
    """
    try:
        configuration = Configuration.load(path)
        if lines and configuration.lines is None:
            raise ValueError("Line annotation is not configured.")
        if quantities and configuration.quantities is None:
            raise ValueError("Quantity extraction is not configured.")
        if claims and configuration.claims is None:
            raise ValueError("Claims extraction is not configured.")
        return Parser(configuration=configuration, api_key=get_api_key())
    except (OSError, ValueError) as error:
        raise click.ClickException(f"Could not load parser configuration from {path}: {error}") from error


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


class ManifestRecord(NamedTuple):
    """One circular ID and its source location."""

    circular_id: int
    path: Path
    line_number: int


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
    records = []
    identifiers = set()
    for record in read_jsonl(manifest, source):
        identifier = circular_id(record, manifest)
        if identifier in identifiers and not allow_duplicates:
            raise click.ClickException(
                f"Could not read {manifest}:{record.line_number}: duplicate circularId {identifier}"
            )
        identifiers.add(identifier)
        records.append(ManifestRecord(circular_id=identifier, path=manifest, line_number=record.line_number))
    return records


def error_message(error: BaseException) -> str:
    """Return a concise one-line description of ERROR."""
    message = " ".join(str(error).split())
    cause = error
    seen = set()
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        if isinstance(cause, ValidationError):
            detail = cause.errors(include_input=False, include_url=False)[0]
            location = ".".join(map(str, detail["loc"])) or "output"
            return f"validation error at {location}: {detail['msg']}"
        cause = cause.__cause__
    return message or type(error).__name__


class StageError(Exception):
    """A pipeline failure with the stage that was executing."""

    def __init__(self, stage: str, error: Exception):
        self.stage = stage
        super().__init__(error_message(error))


def validate_lines(content: Any, circular: Circular) -> list[AnnotatedLine]:
    """Read annotations and require the original body lines in order."""
    if not isinstance(content, list):
        raise ValueError("lines must be a list")
    lines = [AnnotatedLine.model_validate(value) for value in content]
    expected = list(enumerate(circular.body.splitlines()))
    if [(line.id, line.value) for line in lines] != expected:
        raise ValueError("lines must annotate every body line exactly once with its original ID and value")
    return lines


def validate_segments(content: Any, circular: Circular) -> list[Segment]:
    """Read ordered, distinct segments backed by the original body."""
    if not isinstance(content, list):
        raise ValueError("segments must be a list")
    segments = [Segment.model_validate(value) for value in content]
    source_ids = set()
    previous_end = 0
    for segment in segments:
        start, end = segment.reference
        if segment.id in source_ids:
            raise ValueError(f"duplicate segment ID {segment.id}")
        if not previous_end <= start <= end <= len(circular.body) or circular.body[start:end] != segment.value:
            raise ValueError("segment spans must be ordered, non-overlapping, and match the original body")
        source_ids.add(segment.id)
        previous_end = end
    return segments


def validate_quantities(content: Any, segments: list[Segment]) -> list[reported.Quantity]:
    """Read reported quantities and check their source segment IDs."""
    if not isinstance(content, list):
        raise ValueError("quantities must be a list")
    quantities = TypeAdapter(list[reported.Quantity]).validate_python(content)
    source_ids = {segment.id for segment in segments}
    for quantity in quantities:
        missing = reported.quantity_source_ids(quantity) - source_ids
        if missing:
            raise ValueError(f"quantity references unknown segment IDs: {sorted(missing)}")
    return quantities


def restore_claims(content: Any, quantities: list[reported.Quantity]) -> list[claims.Claim[reported.Quantity]]:
    """Restore indexed claims without accepting coercible or negative indices."""
    if not isinstance(content, list):
        raise ValueError("claims must be a list")
    indexed = TypeAdapter(list[claims.Claim[StrictInt]]).validate_python(content)
    restored = []
    for claim in indexed:
        if any(index < 0 or index >= len(quantities) for index in claim.quantities):
            raise ValueError(f"claim {claim.subject.id!r} has an out-of-range quantity index")
        restored.append(
            claims.Claim[reported.Quantity](
                subject=claim.subject,
                propositions=claim.propositions,
                quantities=[quantities[index] for index in claim.quantities],
            )
        )
    return restored


def indexed_claims(
    extracted: list[claims.Claim[reported.Quantity]], quantities: list[reported.Quantity]
) -> list[claims.Claim[int]]:
    """Replace claim quantities with their first equal index in QUANTITIES.

    Raises:
        ValueError: A claim quantity is absent from the extraction.
    """
    return [
        claims.Claim[int](
            subject=claim.subject,
            propositions=claim.propositions,
            quantities=[quantities.index(quantity) for quantity in claim.quantities],
        )
        for claim in extracted
    ]


def collect_call(calls: list[dict[str, Any]], stage: str, summary: llm.Meta) -> None:
    """Append a complete call summary tagged with its pipeline stage."""
    calls.append({"stage": stage, **summary.model_dump(mode="json")})


def validate_stage_data(data: dict[str, Any], circular: Circular) -> None:
    """Validate every saved stage, allowing null or absent unfinished stages."""
    if data.get("lines") is not None:
        validate_lines(data["lines"], circular)
    segments = None
    quantities = None
    if data.get("segments") is not None:
        segments = validate_segments(data["segments"], circular)
    if data.get("quantities") is not None:
        if segments is None:
            raise ValueError("saved quantities require segments")
        quantities = validate_quantities(data["quantities"], segments)
    if data.get("claims") is not None:
        if quantities is None:
            raise ValueError("saved indexed claims require quantities")
        restore_claims(data["claims"], quantities)
    if data.get("parsed") is not None:
        parsed = Parsed.from_json(json.dumps(data["parsed"]))
        for claim in parsed.claims:
            for quantity in claim.quantities:
                if any(not 0 <= start <= end <= len(circular.body) for start, end in quantity.reference):
                    raise ValueError("parsed quantity references a span outside the original body")


def read_checkpoint(path: Path, circulars: list[tuple[int, Circular]]) -> dict[int, dict[str, Any]]:
    """Load result snapshots without dropping historical call metadata."""
    if not path.exists():
        return {}
    sources = dict(circulars)
    saved = {}
    for record in read_jsonl(path):
        content = record.content
        if "meta" in content or "data" in content:
            data = content.get("data")
            meta = content.get("meta", [])
            envelope = {**content, "meta": meta}
        else:
            data = content
            meta = []
            envelope = {"meta": meta, "data": data}
        try:
            if not isinstance(data, dict):
                raise ValueError("data must be a JSON object")
            if not isinstance(meta, list) or any(not isinstance(call, dict) for call in meta):
                raise ValueError("meta must be a list of JSON objects")
            identifier = circular_id(JsonlRecord(data, record.line_number), path)
            if identifier in saved:
                raise ValueError(f"duplicate circularId {identifier}")
            if identifier not in sources:
                raise ValueError(f"circularId {identifier} is outside the current manifest")
            validate_stage_data(data, sources[identifier])
        except ValueError as error:
            raise click.ClickException(f"Could not read {path}:{record.line_number}: {error_message(error)}") from error
        saved[identifier] = envelope
    return saved


def write_checkpoint(path: Path, order: list[int], saved: dict[int, dict[str, Any]]) -> None:
    """Atomically replace JSONL with completed snapshots in manifest order."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            for identifier in order:
                if identifier in saved:
                    handle.write(
                        json.dumps(saved[identifier], ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
                    )
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except (OSError, ValueError) as error:
        raise click.ClickException(f"Could not write checkpoint {path}: {error_message(error)}") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def stage_complete(data: dict[str, Any], fields: tuple[str, ...]) -> bool:
    """Check presence after the stage values have been validated."""
    return all(data.get(field) is not None for field in fields)


def read_results(path: Path, source: TextIO | None = None) -> list[JsonlRecord]:
    """Read result data, preserving source line numbers for validation errors."""
    results = []
    for record in read_jsonl(path, source):
        content = record.content
        if "meta" in content or "data" in content:
            content = content.get("data")
            if not isinstance(content, dict):
                raise click.ClickException(f"Could not read {path}:{record.line_number}: data must be a JSON object")
        results.append(JsonlRecord(content, record.line_number))
    return results


def supplement_stages(
    saved: dict[int, dict[str, Any]],
    selected: list[tuple[int, Circular]],
    required: tuple[str, ...],
    *,
    lines_path: Path | None,
    quantities_path: Path | None,
) -> None:
    """Fill missing stages from optional caches, keeping checkpoint values."""
    path = lines_path if lines_path is not None else quantities_path
    if path is None:
        return
    needed = {}
    for identifier, circular in selected:
        data = saved.get(identifier, {}).get("data", {})
        if stage_complete(data, required):
            continue
        if lines_path is not None:
            missing = data.get("segments") is None and data.get("lines") is None
        else:
            missing = data.get("quantities") is None
        if missing:
            needed[identifier] = circular
    if not needed:
        return
    seen = set()
    for record in read_results(path):
        identifier = circular_id(record, path)
        if identifier in seen:
            raise click.ClickException(f"Could not read {path}:{record.line_number}: duplicate circularId {identifier}")
        seen.add(identifier)
        if identifier not in needed:
            continue
        data = deepcopy(saved.get(identifier, {"meta": [], "data": {"circularId": identifier}})["data"])
        try:
            if lines_path is not None:
                if record.content.get("lines") is None:
                    continue
                lines = validate_lines(record.content["lines"], needed[identifier])
                segments = segmenter.segment_lines(needed[identifier].body, lines)
                data["segments"] = [segment.model_dump(mode="json") for segment in segments]
            else:
                source = {key: record.content.get(key) for key in ("segments", "quantities")}
                validate_stage_data(source, needed[identifier])
                if source["quantities"] is not None and data.get("segments") is not None:
                    if validate_segments(data["segments"], needed[identifier]) != validate_segments(
                        source["segments"], needed[identifier]
                    ):
                        raise ValueError("saved quantities conflict with checkpoint segments")
                for field in ("segments", "quantities"):
                    if data.get(field) is None and source[field] is not None:
                        data[field] = source[field]
            validate_stage_data(data, needed[identifier])
        except ValueError as error:
            raise click.ClickException(f"Could not read {path}:{record.line_number}: {error_message(error)}") from error
        if any(data.get(field) is not None for field in ("segments", "quantities")):
            saved.setdefault(identifier, {"meta": [], "data": {}})["data"] = data


def check_running(stop: Event | None) -> None:
    """Stop active workers at stage and retry boundaries after a fatal error."""
    if stop is not None and stop.is_set():
        raise RuntimeError("Checkpoint run stopped after a fatal error")


async def run_jobs(
    circulars: list[tuple[int, Circular]],
    batch_size: int,
    *,
    worker: Worker,
    fields: tuple[str, ...],
    label: str,
    action: str,
    output_path: Path | None = None,
    checkpoint: dict[int, dict[str, Any]] | None = None,
    required: tuple[str, ...] | None = None,
    stop: Event | None = None,
) -> int:
    """Run bounded circular jobs and emit results in manifest order.

    Each worker updates its own data after successful stages. Failed jobs keep
    those completed stages and all call metadata, then yield to later jobs.
    File output saves finished jobs, successful or failed, every 30 seconds
    and on exit. Recovery excludes new stages and call metadata from active
    jobs, even on Ctrl+C. A hard interruption also loses finished jobs since
    the last save.

    Returns:
        Number of failed jobs, after processing the full selection.
    """
    order = [identifier for identifier, _ in circulars]
    saved = checkpoint if checkpoint is not None else {}
    skipped = 0
    if output_path is not None:
        required = required if required is not None else fields
        pending_circulars = [
            (identifier, circular)
            for identifier, circular in circulars
            if not stage_complete(saved.get(identifier, {}).get("data", {}), required)
        ]
        skipped = len(circulars) - len(pending_circulars)
        write_checkpoint(output_path, order, saved)
        circulars = pending_circulars
    total = len(circulars)
    logger.info("%s %s circulars with concurrency %s...", action, total, batch_size)
    started_at = time.monotonic()
    last_checkpoint = started_at
    dirty = False
    saved_count = skipped if output_path is not None else None

    def flush_checkpoint(*, force: bool = False) -> None:
        """Persist buffered completions when due, or before leaving the run."""
        nonlocal dirty, last_checkpoint, saved_count
        if not dirty or (not force and time.monotonic() - last_checkpoint < CHECKPOINT_INTERVAL_SECONDS):
            return
        # A failed write is fatal; do not retry it during cleanup.
        dirty = False
        write_checkpoint(output_path, order, saved)
        last_checkpoint = time.monotonic()
        saved_count = skipped + successes + failures

    successes = 0
    failures = 0
    completed: dict[int, dict[str, Any]] = {}
    next_output = 0
    pending = iter(enumerate(circulars))
    in_flight: dict[asyncio.Task[None], tuple[int, dict[str, Any]]] = {}

    progress = Progress(len(order), label=label, skipped=skipped)

    def schedule_next() -> bool:
        """Start the next circular job, returning whether one existed."""
        if stop is not None and stop.is_set():
            return False
        try:
            index, (identifier, circular) = next(pending)
        except StopIteration:
            return False
        record = deepcopy(saved.get(identifier, {"meta": [], "data": {"circularId": identifier}}))
        data = record["data"]
        for field in fields:
            data.setdefault(field, None)
        calls = record["meta"]

        def on_call(stage: str, summary: llm.Meta) -> None:
            collect_call(calls, stage, summary)
            check_running(stop)

        task = asyncio.create_task(asyncio.to_thread(worker, circular, data=data, on_call=on_call))
        in_flight[task] = (index, record)
        return True

    for _ in range(min(batch_size, total)):
        schedule_next()

    try:
        progress.update(successes=successes, failures=failures, active=len(in_flight), saved=saved_count, force=True)
        while in_flight:
            timeout = progress.timeout
            if dirty:
                timeout = min(timeout, max(0, CHECKPOINT_INTERVAL_SECONDS - (time.monotonic() - last_checkpoint)))
            done, _ = await asyncio.wait(in_flight, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            flush_checkpoint()
            for task in sorted(done, key=lambda completed_task: in_flight[completed_task][0]):
                index, record = in_flight.pop(task)
                try:
                    task.result()
                except Exception as error:
                    failures += 1
                    identifier = record["data"]["circularId"]
                    stage = f" [{error.stage}]" if isinstance(error, StageError) else ""
                    logger.error("Failed circular %s%s: %s", identifier, stage, error_message(error))
                    logger.debug("Circular %s traceback", identifier, exc_info=True)
                else:
                    successes += 1
                if output_path is not None:
                    saved[record["data"]["circularId"]] = record
                    dirty = True
                    flush_checkpoint()
                else:
                    completed[index] = record
                schedule_next()

            while next_output in completed:
                click.echo(json.dumps(completed.pop(next_output), ensure_ascii=False, separators=(",", ":")))
                next_output += 1
            progress.update(successes=successes, failures=failures, active=len(in_flight), saved=saved_count)
    except asyncio.CancelledError:
        logger.warning("Run interrupted; saving finished jobs. Active jobs' new progress will be lost.")
        raise
    finally:
        if in_flight:
            if stop is not None:
                stop.set()
            for task in in_flight:
                task.cancel()
        try:
            flush_checkpoint(force=True)
        finally:
            try:
                if in_flight:
                    await asyncio.gather(*in_flight, return_exceptions=True)
            finally:
                progress.update(successes=successes, failures=failures, active=0, saved=saved_count, force=True)
                progress.close()

    elapsed = time.monotonic() - started_at
    if output_path is not None:
        logger.info(
            "Completed: %s skipped, %s succeeded, %s failed. Elapsed %.1fs. Checkpoint: %s",
            skipped,
            successes,
            failures,
            elapsed,
            output_path,
        )
    else:
        logger.info("Completed %s circulars in %.1fs: %s succeeded, %s failed.", total, elapsed, successes, failures)
    return failures


def has_quantity_input(segments: list[Segment]) -> bool:
    """Whether any segment is eligible for quantity extraction."""
    return any(
        segment.kind != "table" or len(segment.value.splitlines()) <= circular_module.MAX_QUANTITY_TABLE_LINES
        for segment in segments
    )


def run_pipeline(
    command: str,
    manifest: Path,
    circular_paths: tuple[Path, ...],
    *,
    output_path: Path | None,
    allow_duplicate: bool,
    batch_size: int,
    config_path: Path,
    lines_path: Path | None = None,
    quantities_path: Path | None = None,
) -> None:
    """Prepare saved stages, validate configuration, then execute missing work."""
    if output_path is not None and allow_duplicate:
        raise click.UsageError("--allow-duplicate cannot be used with --output.")
    if output_path is not None:
        for source in (manifest, *circular_paths, config_path, lines_path, quantities_path):
            if source is None or source == Path("-"):
                continue
            if output_path.resolve() == source.resolve() or (
                output_path.exists() and source.exists() and output_path.samefile(source)
            ):
                raise click.UsageError(f"--output must differ from input file {source}.")
    sources = load_circulars(circular_paths)
    selected = manifest_circulars(read_run_manifest(manifest, allow_duplicate), sources)
    fields = {
        "lines": ("lines",),
        "quantities": ("segments", "quantities"),
        "parse": ("segments", "quantities", "claims", "parsed"),
    }[command]
    required = ("parsed",) if command == "parse" else fields
    saved = read_checkpoint(output_path, selected) if output_path is not None else {}
    if output_path is not None:
        complete = sum(stage_complete(record["data"], required) for record in saved.values())
        logger.info(
            f"Selected {len(selected)}: {complete} complete, {len(saved) - complete} partial, "
            f"{len(selected) - len(saved)} missing.",
        )
    supplement_stages(saved, selected, required, lines_path=lines_path, quantities_path=quantities_path)
    needed = set()
    for identifier, circular in selected:
        data = saved.get(identifier, {}).get("data", {})
        if stage_complete(data, required):
            continue
        if command == "lines":
            if circular.body.splitlines():
                needed.add("lines")
            continue
        segments = data.get("segments")
        if segments is None and data.get("lines") is not None:
            segments = segmenter.segment_lines(circular.body, validate_lines(data["lines"], circular))
        elif segments is not None:
            segments = validate_segments(segments, circular)
        elif not circular.body.splitlines():
            segments = []
        # Until annotation has run, assume its downstream stages are needed.
        if segments is None:
            needed.add("lines")
        if data.get("quantities") is None:
            if segments is None or has_quantity_input(segments):
                needed.add("quantities")
        if command == "parse" and data.get("claims") is None and (segments is None or segments):
            needed.add("claims")
    parser = load_parser(config_path, **{stage: True for stage in needed}) if needed else None
    stop = Event()

    def get_parser() -> Parser:
        check_running(stop)
        assert parser is not None
        return parser

    def worker(circular: Circular, data: dict[str, Any], on_call: OnCall) -> None:
        stage = "lines"
        try:
            check_running(stop)
            if stage_complete(data, required):
                return
            if command == "lines" or data.get("segments") is None:
                if data.get("lines") is not None:
                    lines = validate_lines(data["lines"], circular)
                elif not circular.body.splitlines():
                    lines = []
                else:
                    lines = get_parser().annotate_lines(circular, on_call=partial(on_call, "lines"))
                if command == "lines":
                    data["lines"] = [line.model_dump(mode="json") for line in lines]
                    return
                segments = segmenter.segment_lines(circular.body, lines)
                data["segments"] = [segment.model_dump(mode="json") for segment in segments]
            else:
                segments = validate_segments(data["segments"], circular)

            stage = "quantities"
            if data.get("quantities") is None:
                quantities = (
                    get_parser().extract_quantities(circular, segments=segments, on_call=partial(on_call, "quantities"))
                    if has_quantity_input(segments)
                    else []
                )
                data["quantities"] = [quantity.model_dump(mode="json") for quantity in quantities]
            else:
                quantities = validate_quantities(data["quantities"], segments)
            if command == "quantities":
                return

            stage = "claims"
            if data.get("claims") is None:
                extracted = (
                    get_parser().extract_claims(
                        circular, segments=segments, quantities=quantities, on_call=partial(on_call, "claims")
                    )
                    if segments
                    else []
                )
                data["claims"] = [claim.model_dump(mode="json") for claim in indexed_claims(extracted, quantities)]
            else:
                extracted = restore_claims(data["claims"], quantities)
            check_running(stop)
            stage = "normalization"
            parsed = Parsed(
                normalized.normalize_claims(extracted, reference_year=circular.date.year, segments=segments)
            )
            data["parsed"] = json.loads(parsed.to_json())
        except Exception as error:
            raise StageError(stage, error) from error

    failures = asyncio.run(
        run_jobs(
            selected,
            batch_size,
            worker=worker,
            fields=fields,
            label="Running",
            action="Running",
            output_path=output_path,
            checkpoint=saved,
            required=required,
            stop=stop,
        )
    )
    if failures:
        raise click.exceptions.Exit(1)


@click.group()
@click.option("--verbose", is_flag=True, help="Include debug messages and failure tracebacks.")
@click.pass_context
def main(ctx: click.Context, verbose: bool) -> None:
    """Run benchmark pipeline jobs; exit nonzero if any jobs fail.

    Show a live bar on terminal stderr, or timestamped progress every 30
    seconds when redirected. Standard output contains only JSONL results.
    """
    ctx.with_resource(configure_logging(verbose=verbose))


config_option = click.option(
    "--config",
    "config_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="JSON configuration containing API connections and stage attempts.",
)

output_option = click.option(
    "--output",
    "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    help=(
        "Save JSONL checkpoints every 30 seconds and on exit; resume from this file. "
        "Recovery covers only finished jobs, whether successful or failed. "
        "Active jobs lose their new stages and call metadata, even on Ctrl+C. "
        "A crash or forced stop can also lose finished jobs since the last save. "
        "Use a new output file if inputs change to avoid reusing old results."
    ),
)


@main.command()
@config_option
@output_option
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
def lines(
    manifest: Path,
    circulars: tuple[Path, ...],
    allow_duplicate: bool,
    batch_size: int,
    config_path: Path,
    output_path: Path | None,
) -> None:
    """Write annotated lines for every circular in MANIFEST; use - for standard input."""
    run_pipeline(
        "lines",
        manifest,
        circulars,
        output_path=output_path,
        allow_duplicate=allow_duplicate,
        batch_size=batch_size,
        config_path=config_path,
    )


@main.command()
@config_option
@output_option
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
    help="Reuse available annotations from JSONL; compute missing entries.",
)
def quantities(
    manifest: Path,
    circulars: tuple[Path, ...],
    allow_duplicate: bool,
    batch_size: int,
    lines_path: Path | None,
    config_path: Path,
    output_path: Path | None,
) -> None:
    """Write extracted quantities for every circular in MANIFEST; use - for standard input."""
    run_pipeline(
        "quantities",
        manifest,
        circulars,
        output_path=output_path,
        allow_duplicate=allow_duplicate,
        batch_size=batch_size,
        config_path=config_path,
        lines_path=lines_path,
    )


@main.command()
@config_option
@output_option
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
@click.option("--allow-duplicate", is_flag=True, help="Allow repeated circular IDs in the manifest.")
@click.option(
    "--batch-size",
    type=click.IntRange(min=1),
    default=BATCH_SIZE_DEFAULT,
    show_default=True,
    help="Maximum number of circulars being parsed concurrently.",
)
@click.option(
    "--lines",
    "lines_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Reuse available annotations from JSONL; compute missing entries.",
)
@click.option(
    "--quantities",
    "quantities_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Reuse available segments and quantities from JSONL; compute missing stages.",
)
def parse(
    manifest: Path,
    circulars: tuple[Path, ...],
    allow_duplicate: bool,
    batch_size: int,
    lines_path: Path | None,
    quantities_path: Path | None,
    config_path: Path,
    output_path: Path | None,
) -> None:
    """Write full parsed results for MANIFEST; use - for standard input."""
    if lines_path is not None and quantities_path is not None:
        raise click.UsageError("--lines and --quantities are mutually exclusive.")
    run_pipeline(
        "parse",
        manifest,
        circulars,
        output_path=output_path,
        allow_duplicate=allow_duplicate,
        batch_size=batch_size,
        config_path=config_path,
        lines_path=lines_path,
        quantities_path=quantities_path,
    )


if __name__ == "__main__":
    main()
