from contextlib import nullcontext
from pathlib import Path
import sys

import click
from pydantic import ValidationError

from gcn_circular_parser import Parser
from gcn_circular_parser.config import MissingAPIKeyError

from . import claims as claims_module
from . import DEFAULT_BATCH_SIZE
from . import lines as lines_module
from . import Output
from . import quantities as quantities_module
from . import read_circulars
from . import read_config
from . import read_manifest
from . import run_concurrent
from . import select_circulars
from . import write_output


@click.group()
def main() -> None:
    """Run model calls concurrently on GCN circulars and write JSONL results.

    Read circulars from one or more JSONL files, optionally selecting them
    with a manifest. Each subcommand runs a stage of the extraction pipeline:
    line annotation, quantity extraction, or claim extraction. Later stages
    run the earlier stages as needed and can reuse saved results.

    Each output record contains `meta` and `data`. The `meta` field records
    execution times, token usage, and error details for model calls made
    during this run (see `gcn_circular_parser.llm.Meta`). The `data` field
    contains the circular ID and results specific to the subcommand.

    Results are written to standard output unless --output is provided.
    Output follows source order, or manifest order when a manifest is used.
    """


@main.command()
@click.option(
    "--config",
    "config_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Read parser configuration from a JSON file. Required even for dry " "runs.",
)
@click.argument(
    "circulars",
    nargs=-1,
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--manifest",
    "manifest_path",
    required=False,
    default=None,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Select circulars from a JSONL manifest, preserving order and "
    "repeats. When not provided, process all source circulars.",
)
@click.option(
    "--output",
    "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Write JSONL results to a file instead of standard output. "
    "Overwrites existing contents; must differ from input files.",
)
@click.option(
    "--batch-size",
    type=click.IntRange(min=1),
    default=DEFAULT_BATCH_SIZE,
    show_default=True,
    help="Process up to this many circulars concurrently.",
)
@click.option(
    "--dry",
    is_flag=True,
    help="Write circular IDs with null results, without model calls. " "Configuration is still validated.",
)
def lines(
    circulars: tuple[Path, ...],
    manifest_path: Path | None,
    config_path: Path,
    output_path: Path | None,
    batch_size: int,
    dry: bool,
) -> None:
    """Annotate the lines in the text body of GCN circulars. Output data contains the
    circular ID and a list of line annotations. CIRCULARS is one or more JSONL files
    containing GCN circulars. By default, all circulars are processed in source
    order. With --manifest, only the listed circulars are processed, in manifest
    order, including repeated entries. See `manifest --help` for creating a manifest.
    Results are written as JSONL to standard output. Use --output to write them to a
    file or redirect to standard output.
    
    \b
    Usage examples:
      # annotate every circular and write results to standard output
      brun lines --config config.json circulars.jsonl
    
    \b
      # select circulars from two source files and write results to a file
      brun lines --config config.json --manifest ids.jsonl \\
        --output out.jsonl src1.jsonl src2.jsonl
    
    \b
      # check the setup without paying for model calls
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
        destination = output_path.open("w", encoding="utf-8") if output_path is not None else nullcontext(sys.stdout)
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
    "--config",
    "config_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Read parser configuration from a JSON file. Required even for dry " "runs.",
)
@click.argument(
    "circulars",
    nargs=-1,
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--manifest",
    "manifest_path",
    required=False,
    default=None,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Select circulars from a JSONL manifest, preserving order and "
    "repeats. When not provided, process all source circulars.",
)
@click.option(
    "--lines-cache",
    "lines_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Reuse line annotations from a JSONL file, annotating missing "
    "circulars. For each ID, use the last cached result. Cached "
    "failures skip quantity extraction.",
)
@click.option(
    "--output",
    "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Write JSONL results to a file instead of standard output. "
    "Overwrites existing contents; must differ from input files.",
)
@click.option(
    "--batch-size",
    type=click.IntRange(min=1),
    default=DEFAULT_BATCH_SIZE,
    show_default=True,
    help="Process up to this many circulars concurrently.",
)
@click.option(
    "--dry",
    is_flag=True,
    help="Write circular IDs with null results, without model calls. " "Configuration is still validated.",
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
    """Extract reported quantities from GCN circulars. Output data contains the
    circular ID, source segments, and extracted reported quantities. Tokens within
    quantities refer back to their source segments. CIRCULARS is one or more JSONL
    files containing GCN circulars. By default, all circulars are processed in source
    order. With --manifest, only the listed circulars are processed, in manifest
    order, including repeated entries. See `manifest --help` for creating a manifest.
    Lines are annotated before quantities are extracted. Use --lines-cache to reuse
    saved line annotations from `brun lines`. Results are written as JSONL to
    standard output. Use --output to write them to a file or redirect to standard
    output.
    
    \b
    Usage examples:
      # annotate lines and extract quantities for every circular
      brun quantities --config config.json circulars.jsonl
    
    \b
      # select circulars from two source files
      brun quantities --config config.json --manifest ids.jsonl \\
        src1.jsonl src2.jsonl
    
    \b
      # reuse saved line annotations and annotate any missing circulars
      brun quantities --config config.json --lines-cache lines.jsonl \\
        --output out.jsonl circulars.jsonl
    
    \b
      # check the setup without paying for model calls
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
        callback = lambda circular: quantities_module._dry_quantities(
            circular,
            line_output=lines_by_id.get(circular.circularId),
        )
    else:
        try:
            parser = Parser(config)
        except MissingAPIKeyError as error:
            raise click.ClickException(str(error)) from error
        callback = lambda circular: quantities_module._extract_quantities(
            circular,
            parser,
            line_output=lines_by_id.get(circular.circularId),
        )
    try:
        destination = output_path.open("w", encoding="utf-8") if output_path is not None else nullcontext(sys.stdout)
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
    "--config",
    "config_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Read parser configuration from a JSON file. Required even for dry " "runs.",
)
@click.argument(
    "circulars",
    nargs=-1,
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--manifest",
    "manifest_path",
    required=False,
    default=None,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Select circulars from a JSONL manifest, preserving order and "
    "repeats. When not provided, process all source circulars.",
)
@click.option(
    "--quantities-cache",
    "quantities_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Reuse quantity extractions from a JSONL file, running earlier "
    "stages for missing circulars. For each ID, use the last cached "
    "result. Cached failures skip claim extraction.",
)
@click.option(
    "--output",
    "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Write JSONL results to a file instead of standard output. "
    "Overwrites existing contents; must differ from input files.",
)
@click.option(
    "--batch-size",
    type=click.IntRange(min=1),
    default=DEFAULT_BATCH_SIZE,
    show_default=True,
    help="Process up to this many circulars concurrently.",
)
@click.option(
    "--dry",
    is_flag=True,
    help="Write circular IDs with null results, without model calls. " "Configuration is still validated.",
)
def claims(
    circulars: tuple[Path, ...],
    manifest_path: Path | None,
    quantities_path: Path | None,
    config_path: Path,
    output_path: Path | None,
    batch_size: int,
    dry: bool,
) -> None:
    """Extract claims about astrophysical events and subjects in GCN circulars.
    Output data contains the circular ID, source segments, extracted reported
    quantities, and claims. Tokens within quantities refer back to their source
    segments. Claims refer to quantities by their zero-based index in
    `data.quantities`. CIRCULARS is one or more JSONL files containing GCN circulars.
    By default, all circulars are processed in source order. With --manifest,
    only the listed circulars are processed, in manifest order, including repeated
    entries. See `manifest --help` for creating a manifest. Lines are annotated and
    quantities are extracted before claims are extracted. Use --quantities-cache to
    reuse saved quantity extractions from `brun quantities`. Results are written as
    JSONL to standard output. Use --output to write them to a file or redirect to
    standard output.
    
    \b
    Usage examples:
      # run all extraction stages for every circular
      brun claims --config config.json circulars.jsonl
    
    \b
      # select circulars from two source files
      brun claims --config config.json --manifest ids.jsonl \\
        src1.jsonl src2.jsonl
    
    \b
      # reuse saved quantities and run earlier stages for missing circulars
      brun claims --config config.json --quantities-cache quantities.jsonl \\
        --output out.jsonl circulars.jsonl
    
    \b
      # check the setup without paying for model calls
      brun claims --dry --config config.json circulars.jsonl
    """
    if output_path is not None:
        inputs = (config_path, *circulars)
        if manifest_path is not None:
            inputs += (manifest_path,)
        if quantities_path is not None:
            inputs += (quantities_path,)
        for source in inputs:
            if output_path.resolve() == source.resolve() or (output_path.exists() and output_path.samefile(source)):
                raise click.UsageError("--output must differ from input files.")

    try:
        sources = [circular for path in circulars for circular in read_circulars(path)]
        records = read_manifest(manifest_path) if manifest_path is not None else sources
        quantity_outputs = quantities_module.read_quantities(quantities_path) if quantities_path is not None else []
    except ValidationError as error:
        raise click.ClickException(str(error)) from error

    try:
        selected = select_circulars(records, sources)
    except ValueError as error:
        raise click.ClickException(str(error)) from error
    quantities_by_id = {output.data.circularId: output for output in quantity_outputs}
    missing_quantity_ids = {circular.circularId for circular in selected} - quantities_by_id.keys()

    try:
        config = read_config(config_path)
    except ValidationError as error:
        raise click.ClickException(f"Could not read configuration: {error}") from error
    if not config.claims:
        raise click.ClickException("Claims extraction is not configured.")
    if missing_quantity_ids and not config.quantities:
        raise click.ClickException(
            f"Quantity extraction is not configured for circulars {sorted(missing_quantity_ids)}."
        )
    if missing_quantity_ids and not config.lines:
        raise click.ClickException(f"Line annotation is not configured for circulars {sorted(missing_quantity_ids)}.")

    if dry:
        callback = lambda circular: claims_module._dry_claims(
            circular,
            quantity_output=quantities_by_id.get(circular.circularId),
        )
    else:
        try:
            parser = Parser(config)
        except MissingAPIKeyError as error:
            raise click.ClickException(str(error)) from error
        callback = lambda circular: claims_module._extract_claims(
            circular,
            parser,
            quantity_output=quantities_by_id.get(circular.circularId),
        )
    try:
        destination = output_path.open("w", encoding="utf-8") if output_path is not None else nullcontext(sys.stdout)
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


if __name__ == "__main__":
    main()
