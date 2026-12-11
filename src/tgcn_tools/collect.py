"""A script for downloading a contiguous range of NASA GCN circulars."""

from collections.abc import Callable
from concurrent.futures import as_completed
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.client import HTTPException
import sys
from urllib.error import HTTPError
from urllib.error import URLError

import click

from tgcn import Circular

START_DEFAULT = 43705
END_DEFAULT = 45434
BATCH_SIZE_DEFAULT = 8


def read_circular_from_web(circular_id: int, *, missing_ok: bool = False) -> Circular | None:
    """Read a web circular, optionally returning None for a missing ID."""
    try:
        circular = Circular.from_web(circular_id)
    except HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        raise
    # much defensive but costs very little so.. why not?
    if circular.circularId != circular_id:
        raise ValueError(f"Expected GCN circular {circular_id}, got {circular.circularId}")
    return circular


def _read_for_cli(circular_id: int) -> Circular | None:
    """Include the requested ID in command-line diagnostics."""
    try:
        return read_circular_from_web(circular_id, missing_ok=True)
    except HTTPError as error:
        raise click.ClickException(f"Could not download GCN {circular_id}: HTTP {error.code}") from error
    except URLError as error:
        raise click.ClickException(f"Could not download GCN {circular_id}: {error.reason}") from error
    except (OSError, HTTPException) as error:
        reason = str(error) or error.__class__.__name__
        raise click.ClickException(f"Could not download GCN {circular_id}: {reason}") from error
    except (OverflowError, TypeError, ValueError, KeyError) as error:
        raise click.ClickException(f"Could not read circular {circular_id}: {error}") from error


def download_circulars(start: int, end: int, batch_size: int = BATCH_SIZE_DEFAULT) -> list[Circular]:
    """Download a range of NASA GCN circulars concurrently.

    Args:
        start: Inclusive lower bound on circular IDs.
        end: Exclusive upper bound on circular IDs.
        batch_size: Maximum number of concurrent downloads.

    Returns:
        Circulars in ascending ID order, with missing IDs skipped.

    Raises:
        ValueError: If batch_size is less than one or a circular is invalid.
        OSError: If a circular cannot be downloaded.
        http.client.HTTPException: If an HTTP response is malformed or
            incomplete.
    """
    return _download_circulars(start, end, batch_size, partial(read_circular_from_web, missing_ok=True))


def _download_circulars(
    start: int,
    end: int,
    batch_size: int,
    read: Callable[[int], Circular | None],
    *,
    on_result: Callable[[int, Circular | None], None] | None = None,
) -> list[Circular]:
    """Collect available circulars and report completed requests to the caller."""
    circulars = {}
    with ThreadPoolExecutor(max_workers=batch_size) as executor:
        futures = {executor.submit(read, identifier): identifier for identifier in range(start, end)}
        try:
            for future in as_completed(futures):
                identifier = futures[future]
                circular = future.result()
                if circular is not None:
                    circulars[identifier] = circular
                if on_result is not None:
                    on_result(identifier, circular)
        except BaseException:
            for future in futures:
                future.cancel()
            raise
    return [circulars[identifier] for identifier in sorted(circulars)]


@click.command()
@click.argument(
    "start",
    type=click.IntRange(min=0),
    default=START_DEFAULT,
)
@click.argument(
    "end",
    type=click.IntRange(min=0),
    default=END_DEFAULT,
    help="GCN Circular ID range end (not included).",
)
@click.option(
    "--batch-size",
    type=click.IntRange(min=1),
    default=BATCH_SIZE_DEFAULT,
    show_default=True,
    help="Maximum number of concurrent downloads.",
)
def main(start: int, end: int, batch_size: int) -> None:
    """Writes NASA GCN circulars as JSONL to standard out. The script downloads
    everything available in the NASA archive between START and END - 1 included.
    Circulars are returned in ascending ID order. Missing circulars are skipped.

    Defaults to IDs 43705 through 45433 (paper benchmark).
    """
    if start >= end:
        raise click.BadParameter("must be greater than start", param_hint="end")
    downloaded = 0

    def status(_: object | None) -> str:
        """Return the dynamic progress-bar status."""
        eta = f"ETA {progress.format_eta()}" if progress.eta_known else None
        return " ".join(part for part in [eta, f"downloaded={downloaded}"] if part)

    progress = click.progressbar(
        length=end - start,
        label="Downloading",
        file=sys.stderr,
        fill_char="█",
        empty_char="░",
        show_pos=True,
        show_percent=True,
        show_eta=False,
        item_show_func=status,
    )

    def report(identifier: int, circular: Circular | None) -> None:
        """Advance the progress bar and announce missing IDs."""
        nonlocal downloaded
        if circular is None:
            progress.render_finish()
            click.echo(f"Skipping {identifier}: circular not found.", err=True)
        else:
            downloaded += 1
        progress.update(1)

    with progress:
        circulars = _download_circulars(start, end, batch_size, _read_for_cli, on_result=report)
    click.echo(f"Found {len(circulars)} circulars.", err=True)

    for circular in circulars:
        click.echo(circular._to_json())


if __name__ == "__main__":
    main()
