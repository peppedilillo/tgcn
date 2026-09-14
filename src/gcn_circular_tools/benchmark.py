"""Build a deterministic, diverse benchmark corpus from circular fixtures.

Increasing ``--min-diverse`` keeps every circular selected for lower values,
as long as the fixture directory does not change. This makes it possible to
grow a benchmark corpus in batches.
"""

import hashlib
import json
from pathlib import Path
import random
from typing import Any, NamedTuple

import click

MIN_DIVERSE_DEFAULT = 100
RANDOM_SEED_DEFAULT = 42


class Circular(NamedTuple):
    """A circular fixture and its decoded JSON content."""

    path: Path
    content: dict[str, Any]


def count_diverse(key: str, circulars: list[Circular]) -> int:
    """Return the number of distinct values for KEY in CIRCULARS."""
    return len({circular.content[key] for circular in circulars if key in circular.content})


def read_circulars(fixture_path: Path) -> list[Circular]:
    """Read JSON circular fixtures from FIXTURE_PATH."""
    circulars = []
    for path in sorted(fixture_path.glob("*.json")):
        try:
            content = json.loads(path.read_text())
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise click.ClickException(f"Could not read circular {path}: {error}") from error
        if not isinstance(content, dict):
            raise click.ClickException(f"Could not read circular {path}: expected a JSON object")
        if not isinstance(content.get("body"), str):
            raise click.ClickException(f"Could not read circular {path}: missing string body")
        circulars.append(Circular(path, content))
    return circulars


def remove_duplicate_bodies(circulars: list[Circular]) -> list[Circular]:
    """Return CIRCULARS with only the first fixture for each body."""
    unique_circulars = {}
    for circular in circulars:
        body_hash = hashlib.sha256(circular.content["body"].encode("utf-8")).hexdigest()
        unique_circulars.setdefault(body_hash, circular)
    return list(unique_circulars.values())


def select_diverse(circulars: list[Circular], key: str, min_diverse: int) -> list[Circular]:
    """Select up to MIN_DIVERSE circulars with distinct values for KEY."""
    selected = {}
    for circular in circulars:
        if len(selected) >= min_diverse:
            break
        if key not in circular.content or circular.content[key] in selected:
            continue
        selected[circular.content[key]] = circular
    return list(selected.values())


def build_benchmark(circulars: list[Circular], min_diverse: int, seed: int) -> list[Circular]:
    """Return a deterministic union of event and submitter-diverse circulars."""
    randomizer = random.Random(seed)
    shuffled_circulars = circulars.copy()
    randomizer.shuffle(shuffled_circulars)

    benchmark = {circular.path: circular for circular in select_diverse(shuffled_circulars, "eventId", min_diverse)}

    randomizer.shuffle(shuffled_circulars)
    for circular in select_diverse(shuffled_circulars, "submitter", min_diverse):
        benchmark[circular.path] = circular

    return list(benchmark.values())


@click.command()
@click.argument(
    "fixture_path",
    type=click.Path(exists=True, file_okay=False, readable=True, path_type=Path),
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
def main(fixture_path: Path, min_diverse: int, seed: int) -> None:
    """Write a benchmark JSONL corpus from FIXTURE_PATH to standard output."""
    circulars = read_circulars(fixture_path)
    click.echo(f"Found {len(circulars)} circular fixtures.", err=True)
    click.echo(f"Found {count_diverse('eventId', circulars)} different IDs.", err=True)

    unique_circulars = remove_duplicate_bodies(circulars)
    click.echo(f"Removed {len(circulars) - len(unique_circulars)} circulars with duplicate body.", err=True)

    benchmark = build_benchmark(unique_circulars, min_diverse, seed)
    click.echo(f"Benchmark contains {len(benchmark)} circulars.", err=True)
    click.echo(f"There are {count_diverse('eventId', benchmark)} circulars with different event IDs.", err=True)
    click.echo(f"There are {count_diverse('submitter', benchmark)} circulars with different submitters.", err=True)

    for circular in benchmark:
        click.echo(json.dumps(circular.content, separators=(",", ":")))


if __name__ == "__main__":
    main()
