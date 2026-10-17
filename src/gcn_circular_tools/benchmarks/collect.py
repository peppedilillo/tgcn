"""Build a deterministic, diverse benchmark corpus from downloaded circulars.

Increasing ``--min-diverse`` keeps every circular selected for lower values,
as long as the downloaded records do not change. This makes it possible to
grow a benchmark corpus in batches.

Use ``--dumb`` to return the full range in ID order, including duplicate bodies.
"""

import hashlib
import json
import random
import sys
from typing import Any

import click

from .._circular import read_circular_from_web

MIN_DIVERSE_DEFAULT = 100
RANDOM_SEED_DEFAULT = 42


Circular = dict[str, Any]


def count_diverse(key: str, circulars: list[Circular]) -> int:
    """Return the number of distinct values for KEY in CIRCULARS."""
    return len({circular[key] for circular in circulars if key in circular})


def download_circulars(start: int, end: int) -> list[Circular]:
    """Download circulars in ascending ID order, skipping missing IDs."""
    circulars = []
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

    with progress:
        for identifier in range(start, end):
            try:
                circular = read_circular_from_web(identifier, missing_ok=True)
                if circular is None:
                    progress.render_finish()
                    click.echo(f"Skipping {identifier}: circular not found.", err=True)
                    continue
                if circular.circularId != identifier:
                    raise click.ClickException(
                        f"Could not read circular {identifier}: circularId must match the requested ID"
                    )
                circulars.append(json.loads(circular.to_json()))
            except click.ClickException as error:
                if isinstance(error.__cause__, OSError):
                    failures += 1
                raise
            finally:
                progress.update(1)
    return circulars


def remove_duplicate_bodies(circulars: list[Circular]) -> list[Circular]:
    """Return CIRCULARS with only the first circular for each body."""
    unique_circulars = {}
    for circular in circulars:
        body_hash = hashlib.sha256(circular["body"].encode("utf-8")).hexdigest()
        unique_circulars.setdefault(body_hash, circular)
    return list(unique_circulars.values())


def select_diverse(circulars: list[Circular], key: str, min_diverse: int) -> list[Circular]:
    """Select up to MIN_DIVERSE circulars with distinct values for KEY."""
    selected = {}
    for circular in circulars:
        if len(selected) >= min_diverse:
            break
        if key not in circular or circular[key] in selected:
            continue
        selected[circular[key]] = circular
    return list(selected.values())


def build_benchmark(circulars: list[Circular], min_diverse: int, seed: int) -> list[Circular]:
    """Return a deterministic union of event and submitter-diverse circulars."""
    randomizer = random.Random(seed)
    shuffled_circulars = circulars.copy()
    randomizer.shuffle(shuffled_circulars)

    benchmark = {
        circular["circularId"]: circular for circular in select_diverse(shuffled_circulars, "eventId", min_diverse)
    }

    randomizer.shuffle(shuffled_circulars)
    for circular in select_diverse(shuffled_circulars, "submitter", min_diverse):
        benchmark[circular["circularId"]] = circular

    return list(benchmark.values())


@click.command()
@click.argument("start", type=click.IntRange(min=0), default=43705)
@click.argument("end", type=click.IntRange(min=0), default=45434)
@click.option(
    "--dumb",
    is_flag=True,
    help="Return every downloaded circular in ID order, including duplicate bodies. Ignores --min-diverse and --seed.",
)
@click.option(
    "--min-diverse",
    type=click.IntRange(min=0),
    default=MIN_DIVERSE_DEFAULT,
    show_default=True,
    help="Target number of distinct event IDs and submitters.",
)
@click.option(
    "--seed",
    type=int,
    default=RANDOM_SEED_DEFAULT,
    show_default=True,
    help="Random seed used to select the benchmark.",
)
def main(start: int, end: int, dumb: bool, min_diverse: int, seed: int) -> None:
    """Write benchmark JSONL from START through END - 1 to standard output.

    Defaults to IDs 43705 through 45433.
    """
    if start >= end:
        raise click.BadParameter("must be greater than start", param_hint="end")
    circulars = download_circulars(start, end)
    click.echo(f"Found {len(circulars)} circulars.", err=True)
    click.echo(f"Found {count_diverse('eventId', circulars)} different event IDs.", err=True)

    if dumb:
        benchmark = circulars
    else:
        unique_circulars = remove_duplicate_bodies(circulars)
        click.echo(f"Removed {len(circulars) - len(unique_circulars)} circulars with duplicate body.", err=True)
        benchmark = build_benchmark(unique_circulars, min_diverse, seed)
    click.echo(f"Benchmark contains {len(benchmark)} circulars.", err=True)
    click.echo(f"There are {count_diverse('eventId', benchmark)} circulars with different event IDs.", err=True)
    click.echo(f"There are {count_diverse('submitter', benchmark)} circulars with different submitters.", err=True)

    for circular in benchmark:
        click.echo(json.dumps(circular, separators=(",", ":")))


if __name__ == "__main__":
    main()
