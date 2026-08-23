"""Download GCN circulars as local test fixtures."""

from pathlib import Path
from urllib.error import HTTPError
from urllib.error import URLError
from urllib.request import urlopen

import click

BASE_URL = "https://gcn.nasa.gov/circulars"


def circular_path(output: Path, circular_id: int, circular_format: str) -> Path:
    """Return the fixture path for a circular.

    Args:
        output: Directory where fixtures are stored.
        circular_id: NASA GCN circular identifier.
        circular_format: Circular format and file extension.

    Returns:
        The path where the circular should be stored.
    """
    return output / f"{circular_id:06d}_circular.{circular_format}"


@click.command()
@click.argument("start", type=int)
@click.argument("end", type=int)
@click.option(
    "--format",
    "circular_format",
    type=click.Choice(["text", "json"]),
    default="json",
    show_default=True,
    help="Format to download.",
)
@click.option(
    "--output",
    type=click.Path(path_type=Path),
    default=Path("tests/fixtures"),
    show_default=True,
    help="Directory where downloaded circulars are stored.",
)
def main(start: int, end: int, circular_format: str, output: Path) -> None:
    """Download circulars with IDs from START through END - 1."""
    if start < 0:
        raise click.BadParameter("must be non-negative", param_hint="start")
    if start >= end:
        raise click.BadParameter("must be greater than start", param_hint="end")

    output.mkdir(parents=True, exist_ok=True)
    extension = "txt" if circular_format == "text" else "json"

    for circular_id in range(start, end):
        target = circular_path(output, circular_id, extension)
        if target.exists():
            click.echo(f"Skipping {circular_id}: {target} already exists.")
            continue

        url = f"{BASE_URL}/{circular_id}.{extension}"
        try:
            with urlopen(url) as response:
                target.write_bytes(response.read())
        except HTTPError as error:
            if error.code == 404:
                click.echo(f"Skipping {circular_id}: circular not found.", err=True)
                continue
            raise click.ClickException(f"Could not download {url}: HTTP {error.code}") from error
        except URLError as error:
            raise click.ClickException(f"Could not download {url}: {error.reason}") from error

        click.echo(f"Downloaded {circular_id} to {target}.")


if __name__ == "__main__":
    main()
