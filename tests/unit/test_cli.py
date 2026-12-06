"""Smoke tests for the command-line interface."""

from typer.testing import CliRunner

from myassistant.cli.main import app


def test_status_command_is_human_readable() -> None:
    result = CliRunner().invoke(app, ["status"])

    assert result.exit_code == 0
    assert "MyAssisstantBot 0.1.0" in result.stdout
    assert "Persistence: ephemeral" in result.stdout
    assert "Context window: 40 messages" in result.stdout
    assert "Request timeout: 180 seconds" in result.stdout
    assert "does not write conversation content to disk" in result.stdout
