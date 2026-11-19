"""A script for downloading a contiguous range of NASA GCN circulars."""

from concurrent.futures import as_completed
from concurrent.futures import ThreadPoolExecutor
import sys
from urllib.error import HTTPError
from urllib.error import URLError

import click

from gcn_circular_parser import Circular

START_DEFAULT = 43705
END_DEFAULT = 45434
BATCH_SIZE_DEFAULT = 8


def read_circular_from_web(circular_id: int, *, missing_ok: bool = False) -> Circular | None:
    """Read a web circular, optionally returning None for a missing ID."""
    try:
        return Circular.from_web(circular_id)
    except HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        raise click.ClickException(f"Could not download GCN {circular_id}: HTTP {error.code}") from error
    except URLError as error:
        raise click.ClickException(f"Could not download GCN {circular_id}: {error.reason}") from error
    except OSError as error:
        reason = str(error) or error.__class__.__name__
        raise click.ClickException(f"Could not download GCN {circular_id}: {reason}") from error
    except (OverflowError, TypeError, ValueError, KeyError) as error:
        raise click.ClickException(f"Could not read circular {circular_id}: {error}") from error


def download_circulars(start: int, end: int, batch_size: int = BATCH_SIZE_DEFAULT) -> list[Circular]:
    """Download concurrently and return circulars in ascending ID order."""
    circulars = {}
    failures = 0

    def status(_: object | None) -> str:
        """Return the dynamic progress-bar status."""
        eta = f"ETA {progress.format_eta()}" if progress.eta_known else None
        return " ".join(part for part in [eta, f"downloaded={len(circulars)}", f"failed={failures}"] if part)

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

    with ThreadPoolExecutor(max_workers=batch_size) as executor:
        futures = {
            executor.submit(read_circular_from_web, identifier, missing_ok=True): identifier
            for identifier in range(start, end)
        }
        with progress:
            try:
                for future in as_completed(futures):
                    identifier = futures[future]
                    try:
                        circular = future.result()
                        if circular is None:
                            progress.render_finish()
                            click.echo(f"Skipping {identifier}: circular not found.", err=True)
                            continue
                        if circular.circularId != identifier:
                            raise click.ClickException(
                                f"Could not read circular {identifier}: circularId must match the requested ID"
                            )
                        circulars[identifier] = circular
                    except click.ClickException as error:
                        if isinstance(error.__cause__, OSError):
                            failures += 1
                        raise
                    finally:
                        progress.update(1)
            except BaseException:
                # Cancel queued requests on failure; running requests finish or time out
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
    circulars = download_circulars(start, end, batch_size)
    click.echo(f"Found {len(circulars)} circulars.", err=True)

    for circular in circulars:
        click.echo(circular._to_json())


if __name__ == "__main__":
    main()
