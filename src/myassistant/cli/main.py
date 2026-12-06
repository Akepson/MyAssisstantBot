"""Command-line entry point."""

import typer

from myassistant import __version__
from myassistant.config.settings import get_settings
from myassistant.logging.setup import configure_logging

app = typer.Typer(
    name="myassistant",
    help="Run and inspect your local MyAssisstantBot installation.",
    no_args_is_help=True,
)


@app.callback()
def cli() -> None:
    """Manage the local MyAssisstantBot installation."""


@app.command()
def status() -> None:
    """Show the active configuration without contacting external services."""
    settings = get_settings()
    configure_logging(settings.log_level)
    typer.echo(f"MyAssisstantBot {__version__}")
    typer.echo(f"Environment: {settings.environment}")
    typer.echo(f"Persistence: {settings.persistence_mode}")
    typer.echo(f"Default model: {settings.default_model}")
    typer.echo("This foundation does not write conversation content to disk.")


def main() -> None:
    """Run the command-line application."""
    app()
