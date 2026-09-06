"""Shared input handling for circular commands."""

from io import BytesIO
import sys
from typing import BinaryIO
from urllib.error import HTTPError
from urllib.error import URLError
from urllib.request import urlopen

import click

from gcn_circular_parser.circulars import Circular

BASE_URL = "https://gcn.nasa.gov/circulars"


def circular_url(circular_id: int) -> str:
    """Return the JSON URL for a GCN circular.

    Args:
        circular_id: NASA GCN circular identifier.

    Returns:
        The circular JSON URL.
    """
    return f"{BASE_URL}/{circular_id}.json"


def parse_circular_source(source: str) -> int | None:
    """Parse a command source into a circular ID or standard input marker.

    Args:
        source: A decimal circular ID or ``-`` for standard input.

    Returns:
        The circular ID, or ``None`` when SOURCE denotes standard input.

    Raises:
        click.BadParameter: SOURCE is neither a non-negative integer nor ``-``.
    """
    if source == "-":
        return None
    if not source.isascii() or not source.isdecimal():
        raise click.BadParameter("must be a non-negative integer or '-'", param_hint="source")
    return int(source)


def download_circular(circular_id: int) -> bytes:
    """Download the JSON payload for one circular.

    Args:
        circular_id: NASA GCN circular identifier.

    Returns:
        The downloaded JSON payload.

    Raises:
        click.ClickException: The circular cannot be downloaded.
    """
    url = circular_url(circular_id)
    try:
        with urlopen(url) as response:
            return response.read()
    except HTTPError as error:
        raise click.ClickException(f"Could not download {url}: HTTP {error.code}") from error
    except URLError as error:
        raise click.ClickException(f"Could not download {url}: {error.reason}") from error
    except OSError as error:
        reason = str(error) or error.__class__.__name__
        raise click.ClickException(f"Could not download {url}: {reason}") from error


def read_circular(source: BinaryIO) -> Circular:
    """Read one circular from SOURCE.

    Args:
        source: Binary stream containing one circular JSON object.

    Returns:
        The parsed circular.

    Raises:
        click.ClickException: The stream cannot be read or does not contain a
            valid circular.
    """
    try:
        return Circular.from_json(source.read())
    except (OSError, OverflowError, TypeError, ValueError, KeyError) as error:
        raise click.ClickException(f"Could not read circular: {error}") from error


def read_circular_source(source: str) -> Circular:
    """Read one circular from a circular ID or standard input.

    Args:
        source: A decimal circular ID or ``-`` for standard input.

    Returns:
        The parsed circular.

    Raises:
        click.ClickException: The source cannot be downloaded or parsed.
        click.BadParameter: SOURCE is not a valid circular source.
    """
    circular_id = parse_circular_source(source)
    if circular_id is None:
        return read_circular(sys.stdin.buffer)
    return read_circular(BytesIO(download_circular(circular_id)))
