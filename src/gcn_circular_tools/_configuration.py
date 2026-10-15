"""Configuration setup shared by model-calling commands."""

from pathlib import Path

import click

from gcn_circular_parser.config import Configuration, get_api_key
from gcn_circular_parser.parser import Parser

config_option = click.option(
    "--config",
    "config_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="JSON configuration containing API connections and stage attempts.",
)


def load_parser(path: Path, *, lines: bool = False, quantities: bool = False, claims: bool = False) -> Parser:
    """Load configuration and check required stages before command work.

    Args:
        path: JSON configuration file.
        lines: Whether the command needs line annotation.
        quantities: Whether the command needs quantity extraction.
        claims: Whether the command needs claims extraction.

    Returns:
        A parser with validated configuration and explicit credentials.

    Raises:
        click.ClickException: Configuration or credentials are unavailable.
    """
    try:
        configuration = Configuration.load(path)
        if lines and configuration.lines is None:
            raise ValueError("Line annotation is not configured.")
        if quantities and configuration.quantities is None:
            raise ValueError("Quantity extraction is not configured.")
        if claims and configuration.claims is None:
            raise ValueError("Claims extraction is not configured.")
        return Parser(configuration=configuration, api_key=get_api_key())
    except (OSError, ValueError) as error:
        raise click.ClickException(f"Could not load parser configuration from {path}: {error}") from error
