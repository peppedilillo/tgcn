from contextlib import nullcontext
import sys
from pathlib import Path

import click
from pydantic import ValidationError

from gcn_circular_parser import Parser
from gcn_circular_parser.config import MissingAPIKeyError

from . import DEFAULT_BATCH_SIZE, Output, read_circulars, read_config
from . import read_manifest, run_concurrent, select_circulars, write_output
from . import lines as lines_module
from . import quantities as quantities_module


@click.group()
def main() -> None:
    """Run model calls concurrently on GCN circulars and write JSONL results.

    Processes inputs from multiple circulars source files, an optional manifest,
    a configuration, and/or intermediate results. Each output JSON record contains
    `meta` and `data` fields: `meta` captures call execution times, token usage,
    and error details (see `gcn_circular_parser.llm.Meta`), while `data` holds the
    model output, whose schema depends on the executed subcommand listed below.
    """


@main.command()
@click.option(
    "--config", "config_path", required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="JSON configuration containing API connections and stage attempts.",
)
@click.argument(
    "circulars", nargs=-1, required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--manifest", "manifest_path", required=False, default=None,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="A manifest specifying which circular to process. If not provided, "
         "all circulars in source files will be processed.",
)
@click.option(
    "--output", "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Write JSONL to this file instead of stdout.",
)
@click.option(
    "--batch-size", type=click.IntRange(min=1), default=DEFAULT_BATCH_SIZE, show_default=True,
    help="Maximum number of circulars processed concurrently.",
)
@click.option(
    "--dry",
    is_flag=True,
    help="Write unannotated records without calling a model. Useful for testing "
         "before paying for calls."
)
def lines(
    circulars: tuple[Path, ...],
    manifest_path: Path | None,
    config_path: Path,
    output_path: Path | None,
    batch_size: int,
    dry: bool,
) -> None:
    """ Runs lines annotation calls on a variadic number of circular JSONL sources.
    Output data consist of a circular ID and a list of line annotations. By default,
    outputs to standard out. When a manifest is provided ( see `manifest --help`)
    only circulars in the manifest are processed and output will follow the manifest
    order.

    \b
    Usage examples:
      # annotate all circulars in circulars.jsonl and write to stdout
      brun lines --config config.json circulars.jsonl
      # process only IDs listed in ids.jsonl across multiple source files and output to file
      brun lines --manifest ids.jsonl --config config.json --output out.jsonl src1.jsonl src2.jsonl
      brun lines --manifest ids.jsonl --config config.json src1.jsonl src2.jsonl > out.jsonl
      # dry run with no paid API calls
      brun lines --dry --config config.json circulars.jsonl
    """
    if output_path is not None:
        inputs = (*circulars, config_path) if manifest_path is None else (manifest_path, *circulars, config_path)
        for source in inputs:
            if output_path.resolve() == source.resolve() or (output_path.exists() and output_path.samefile(source)):
                raise click.UsageError("--output must differ from input files.")

    try:
        sources = [circular for path in circulars for circular in read_circulars(path)]
        records = read_manifest(manifest_path) if manifest_path is not None else sources
    except ValidationError as error:
        raise click.ClickException(str(error)) from error

    try:
        selected = select_circulars(records, sources)
    except ValueError as error:
        raise click.ClickException(str(error)) from error

    try:
        config = read_config(config_path)
    except ValidationError as error:
        raise click.ClickException(f"Could not read configuration: {error}") from error
    if not config.lines:
        raise click.ClickException("Line annotation is not configured.")

    if dry:
        callback = lines_module._dry_lines
    else:
        try:
            parser = Parser(config)
        except MissingAPIKeyError as error:
            raise click.ClickException(str(error)) from error
        callback = lambda circular: lines_module._annotate_lines(circular, parser)
    try:
        destination = (
            output_path.open("w", encoding="utf-8")
            if output_path is not None
            else nullcontext(sys.stdout)
        )
        with destination as stream:
            def emit(output: Output) -> None:
                write_output(stream, [output])
                stream.flush()

            failures = run_concurrent(
                selected,
                callback,
                batch_size=batch_size,
                emit=emit,
                show_progress=output_path is not None or not sys.stdout.isatty(),
            )
    except OSError as error:
        destination_name = output_path if output_path is not None else "stdout"
        raise click.ClickException(f"Could not write {destination_name}: {error}") from error
    if failures:
        raise click.exceptions.Exit(1)


@main.command()
@click.option(
    "--config", "config_path", required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="JSON configuration containing API connections and stage attempts.",
)
@click.argument(
    "circulars", nargs=-1, required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--manifest", "manifest_path", required=False, default=None,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="A manifest specifying which circular to process. If not provided, "
         "all circulars in source files will be processed.",
)
@click.option(
    "--lines-cache", "lines_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Reuse line annotation outputs from this JSONL file when available. Failed "
         "lines annotations (e.g. null `data.lines` fields) propagates, resulting in "
         "failed quantity extractions. Works like a cache, meaning that if multiple "
         "lines annotation are provided for the same circular ID, all manifest "
         "circular with that line ID will re-use the last line annotation in this "
         "file.",
)
@click.option(
    "--output", "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Write JSONL to this file instead of stdout.",
)
@click.option(
    "--batch-size", type=click.IntRange(min=1), default=DEFAULT_BATCH_SIZE, show_default=True,
    help="Maximum number of circulars processed concurrently.",
)
@click.option(
    "--dry", is_flag=True,
    help="Write empty records without calling a model. Useful for testing before "
         "paying for calls.",
)
def quantities(
    circulars: tuple[Path, ...],
    manifest_path: Path | None,
    lines_path: Path | None,
    config_path: Path,
    output_path: Path | None,
    batch_size: int,
    dry: bool,
) -> None:
    """Runs quantity extraction calls on a variadic number of circular JSONL sources.
    Output data consist of a circular ID, a list of segments and a list of extracted
    reported quantities. By default, outputs to standard out. When a manifest is
    provided ( see `manifest --help`) only circulars in the manifest are processed
    and output will follow the manifest order. Supports using a precomputed line
    annotations cache (see `brun lines --help`) to avoid unnecessary calls.

    \b
    Usage examples:
      # annotate lines and extract quantities for every circular
      brun quantities --config config.json circulars.jsonl
      # select IDs from a manifest across two source files
      brun quantities --manifest ids.jsonl --config config.json src1.jsonl src2.jsonl
      # reuse available line annotations and annotate any missing circulars
      brun quantities --lines-cache lines.jsonl --config config.json --output out.jsonl circulars.jsonl
      # preview the selected circulars without model calls
      brun quantities --dry --config config.json circulars.jsonl
    """
    if output_path is not None:
        inputs = (config_path, *circulars)
        if manifest_path is not None:
            inputs += (manifest_path,)
        if lines_path is not None:
            inputs += (lines_path,)
        for source in inputs:
            if output_path.resolve() == source.resolve() or (output_path.exists() and output_path.samefile(source)):
                raise click.UsageError("--output must differ from input files.")

    try:
        sources = [circular for path in circulars for circular in read_circulars(path)]
        records = read_manifest(manifest_path) if manifest_path is not None else sources
        line_outputs = lines_module.read_lines(lines_path) if lines_path is not None else []
    except ValidationError as error:
        raise click.ClickException(str(error)) from error

    try:
        selected = select_circulars(records, sources)
    except ValueError as error:
        raise click.ClickException(str(error)) from error
    lines_by_id = {output.data.circularId: output for output in line_outputs}
    missing_line_ids = {circular.circularId for circular in selected} - lines_by_id.keys()

    try:
        config = read_config(config_path)
    except ValidationError as error:
        raise click.ClickException(f"Could not read configuration: {error}") from error
    if not config.quantities:
        raise click.ClickException("Quantity extraction is not configured.")
    if missing_line_ids and not config.lines:
        raise click.ClickException(f"Line annotation is not configured for circulars {sorted(missing_line_ids)}.")

    if dry:
        callback = quantities_module._dry_quantities
    else:
        try:
            parser = Parser(config)
        except MissingAPIKeyError as error:
            raise click.ClickException(str(error)) from error
        callback = lambda circular: quantities_module._extract_quantities(
            circular, parser, line_output=lines_by_id.get(circular.circularId),
        )
    try:
        destination = (
            output_path.open("w", encoding="utf-8")
            if output_path is not None
            else nullcontext(sys.stdout)
        )
        with destination as stream:
            def emit(output: Output) -> None:
                write_output(stream, [output])
                stream.flush()

            failures = run_concurrent(
                selected,
                callback,
                batch_size=batch_size,
                emit=emit,
                show_progress=output_path is not None or not sys.stdout.isatty(),
            )
    except OSError as error:
        destination_name = output_path if output_path is not None else "stdout"
        raise click.ClickException(f"Could not write {destination_name}: {error}") from error
    if failures:
        raise click.exceptions.Exit(1)


if __name__ == '__main__':
    main()
