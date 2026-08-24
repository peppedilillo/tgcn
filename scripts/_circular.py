"""Shared input handling for circular commands."""

from typing import BinaryIO

import click

from gcn_circular_parser.circulars import Circular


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
