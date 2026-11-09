"""A script for selecting a small, deduplicaited and diversified benchmark from a set
of GCN circulars."""

import hashlib
import random
import sys
from pathlib import Path
from typing import TextIO

import click

from gcn_circular_parser import Circular

from ._jsonl import read_jsonl

MIN_DIVERSE_DEFAULT = 100
RANDOM_SEED_DEFAULT = 42


def count_diverse(key: str, circulars: list[Circular]) -> int:
    """Return the number of distinct values for KEY in CIRCULARS."""
    return len({getattr(circular, key) for circular in circulars if hasattr(circular, key)})


def remove_duplicate_bodies(circulars: list[Circular]) -> list[Circular]:
    """Return CIRCULARS with only the first circular for each body."""
    unique_circulars = {}
    for circular in circulars:
        body_hash = hashlib.sha256(circular.body.encode("utf-8")).hexdigest()
        unique_circulars.setdefault(body_hash, circular)
    return list(unique_circulars.values())


def select_diverse(circulars: list[Circular], key: str, min_diverse: int) -> list[Circular]:
    """Select up to MIN_DIVERSE circulars with distinct values for KEY."""
    selected = {}
    for circular in circulars:
        if len(selected) >= min_diverse:
            break
        if not hasattr(circular, key):
            continue
        value = getattr(circular, key)
        if value not in selected:
            selected[value] = circular
    return list(selected.values())


def build_benchmark(circulars: list[Circular], min_diverse: int, seed: int) -> list[Circular]:
    """Return a deterministic union of event and submitter-diverse circulars."""
    randomizer = random.Random(seed)
    shuffled_circulars = circulars.copy()
    randomizer.shuffle(shuffled_circulars)

    benchmark = {
        circular.circularId: circular for circular in select_diverse(shuffled_circulars, "eventId", min_diverse)
    }

    randomizer.shuffle(shuffled_circulars)
    for circular in select_diverse(shuffled_circulars, "submitter", min_diverse):
        benchmark[circular.circularId] = circular

    return list(benchmark.values())


def read_circulars(source: TextIO) -> list[Circular]:
    """Read and validate circulars, preserving their input order."""
    path = Path("<stdin>")
    circulars = []
    for record in read_jsonl(path, source):
        try:
            circular = Circular.model_validate(record.content)
        except ValueError as error:
            raise click.ClickException(
                f"Could not read {path}:{record.line_number}: {error}"
            ) from error
        circulars.append(circular)
    if not circulars:
        raise click.ClickException("No circulars found in stdin.")
    return circulars


@click.command()
@click.option(
    "--diverse",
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
def main(diverse: int, seed: int) -> None:
    """Writes a deduplicated, randomized, diversified benchmark JSONL to standard
    out, reading circulars as JSONL from standard input. Circulars are deduplicated
    based on their body field value, keeping the first occurrence.

    To build the benchmark, up to `min_diverse` circulars with different event IDs
    are randomly selected. Then, up to `min_diverse` random circulars from different
    submitters are selected, and the union of the two sets returned.

    The script is deterministic and returns the same benchmark for the same input,
    in same order. Increasing `diverse` without changing other inputs adds new
    records without replacing existing ones.

    Defaults reproduce the paper benchmark when fed the default collect output:
    `collect | filter > benchmark.jsonl`.
    """
    circulars = read_circulars(sys.stdin)
    click.echo(f"Found {len(circulars)} circulars.", err=True)
    click.echo(f"Found {count_diverse('eventId', circulars)} different event IDs.", err=True)
    unique_circulars = remove_duplicate_bodies(circulars)
    click.echo(f"Removed {len(circulars) - len(unique_circulars)} circulars with duplicate body.", err=True)
    benchmark = build_benchmark(unique_circulars, diverse, seed)
    click.echo(f"Benchmark contains {len(benchmark)} circulars.", err=True)
    click.echo(f"There are {count_diverse('eventId', benchmark)} different event IDs in benchmark.", err=True)
    click.echo(f"There are {count_diverse('submitter', benchmark)} different submitters in benchmark.", err=True)

    for circular in benchmark:
        click.echo(circular.to_json())


if __name__ == "__main__":
    main()
