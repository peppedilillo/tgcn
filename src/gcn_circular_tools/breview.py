"""Review and edit benchmark quantities in a local browser."""

from pathlib import Path
import socket
import webbrowser

import click

from ._review.store import ReviewError
from ._review.store import ReviewStore


@click.command()
@click.argument("circular_id", required=False, type=click.IntRange(min=0))
@click.option("--manifest", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--labels", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--predictions", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--port", default=0, show_default=True, type=click.IntRange(0, 65535))
@click.option("--reference-year", default=2026, show_default=True, type=click.IntRange(1, 9999))
def main(circular_id, manifest, labels, predictions, port, reference_year):
    """Open CIRCULAR_ID or the first manifest entry for annotation review."""
    try:
        import uvicorn

        from ._review.api import create_app
    except ModuleNotFoundError as error:
        if error.name not in {"fastapi", "uvicorn", "starlette"}:
            raise
        raise click.ClickException(
            "Reviewer dependencies are missing. Run uv sync --group tools, " "then uv run --group tools breview ..."
        ) from error
    try:
        store = ReviewStore(manifest, labels, predictions, reference_year)
        if circular_id is not None:
            store.check_id(circular_id)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", port))
            origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
            url = origin + "/" + (f"?circular={circular_id}" if circular_id is not None else "")

            def announce():
                click.echo(f"Benchmark reviewer: {url}\nPress Ctrl-C to stop.")
                webbrowser.open(url)

            app = create_app(store, origin, on_start=announce)
            server = uvicorn.Server(uvicorn.Config(app, workers=1, log_level="warning"))
            server.run(sockets=[listener])
    except (ReviewError, OSError) as error:
        raise click.ClickException(str(error)) from error


if __name__ == "__main__":
    main()
