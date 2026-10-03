"""Shared input handling for circular commands."""

import sys
from typing import BinaryIO
from urllib.error import HTTPError
from urllib.error import URLError

import click

from gcn_circular_parser.circulars import Circular, GCN_CIRCULARS_URL


def circular_url(circular_id: int) -> str:
    """Return the JSON URL for a GCN circular."""
    return f"{GCN_CIRCULARS_URL}/{circular_id}.json"


def parse_circular_source(source: str) -> int | None:
    """Parse a command source into a circular ID or standard input marker."""
    if source == "-":
        return None
    if not source.isascii() or not source.isdecimal():
        raise click.BadParameter("must be a non-negative integer or '-'", param_hint="source")
    return int(source)


def read_circular_from_web(circular_id: int, *, missing_ok: bool = False) -> Circular | None:
    """Read a web circular, optionally returning None for a missing ID."""
    url = circular_url(circular_id)
    try:
        return Circular.from_web(circular_id)
    except HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        raise click.ClickException(f"Could not download {url}: HTTP {error.code}") from error
    except URLError as error:
        raise click.ClickException(f"Could not download {url}: {error.reason}") from error
    except OSError as error:
        reason = str(error) or error.__class__.__name__
        raise click.ClickException(f"Could not download {url}: {reason}") from error
    except (OverflowError, TypeError, ValueError, KeyError) as error:
        raise click.ClickException(f"Could not read circular {circular_id}: {error}") from error


def read_circular(source: BinaryIO) -> Circular:
    """Read one circular from SOURCE."""
    try:
        return Circular.from_json(source.read())
    except (OSError, OverflowError, TypeError, ValueError, KeyError) as error:
        raise click.ClickException(f"Could not read circular: {error}") from error


def read_circular_source(source: str) -> Circular:
    """Read one circular from a circular ID or standard input."""
    circular_id = parse_circular_source(source)
    if circular_id is None:
        return read_circular(sys.stdin.buffer)
    return read_circular_from_web(circular_id)
