"""Smoke tests for the command-line interface and model management."""

from collections.abc import Sequence

from pytest import MonkeyPatch
from typer.main import get_command
from typer.testing import CliRunner

import myassistant.cli.main as cli_module
from myassistant.application.ports.errors import LLMProviderError
from myassistant.config.settings import Settings
from myassistant.domain.models.available_model import AvailableModel

runner = CliRunner()


class FakeModelProvider:
    """Return a controlled local model catalog without starting Ollama."""

    def __init__(
        self,
        host: str,
        models: Sequence[AvailableModel] = (),
        error: Exception | None = None,
    ) -> None:
        self.host = host
        self.models = tuple(models)
        self.error = error

    async def list_models(self) -> tuple[AvailableModel, ...]:
        if self.error is not None:
            raise self.error
        return self.models


def configure_cli(
    monkeypatch: MonkeyPatch,
    models: Sequence[AvailableModel] = (),
    error: Exception | None = None,
    default_model: str = "llama3.2",
) -> None:
    """Replace local settings and the provider adapter for one CLI test."""
    monkeypatch.setattr(
        cli_module,
        "get_settings",
        lambda: Settings(_env_file=None, default_model=default_model),
    )
    monkeypatch.setattr(
        cli_module,
        "OllamaProvider",
        lambda host: FakeModelProvider(host, models=models, error=error),
    )


def test_status_command_is_human_readable(monkeypatch: MonkeyPatch) -> None:
    configure_cli(monkeypatch)
    result = runner.invoke(cli_module.app, ["status"])

    assert result.exit_code == 0
    assert "Akepson 0.1.0" in result.stdout
    assert "Persistence: ephemeral" in result.stdout
    assert "Context window: 40 messages / 8192 tokens" in result.stdout
    assert "Reserved output: 1024 tokens" in result.stdout
    assert "Transient retries: 2" in result.stdout
    assert "Request timeout: 180 seconds" in result.stdout
    assert "does not write conversation content to disk" in result.stdout


def test_serve_command_binds_to_loopback(monkeypatch: MonkeyPatch) -> None:
    configure_cli(monkeypatch)
    calls: list[tuple[str, dict[str, object]]] = []

    def fake_run(target: str, **kwargs: object) -> None:
        calls.append((target, kwargs))

    monkeypatch.setattr(cli_module.uvicorn, "run", fake_run)

    result = runner.invoke(cli_module.app, ["serve", "--port", "8765", "--reload"])

    assert result.exit_code == 0
    assert "http://127.0.0.1:8765" in result.stdout
    assert calls == [
        (
            "myassistant.api.app:app",
            {
                "host": "127.0.0.1",
                "port": 8765,
                "reload": True,
                "log_level": "info",
            },
        )
    ]


def test_serve_command_does_not_expose_a_host_override() -> None:
    command = get_command(cli_module.app).commands["serve"]

    assert {parameter.name for parameter in command.params} == {"port", "reload"}


def test_serve_rejects_invalid_ports() -> None:
    result = runner.invoke(cli_module.app, ["serve", "--port", "0"])

    assert result.exit_code == 2
    assert "Port must be between 1 and 65535" in result.output


def test_models_command_lists_installed_models_and_marks_default(
    monkeypatch: MonkeyPatch,
) -> None:
    configure_cli(
        monkeypatch,
        models=(
            AvailableModel(
                name="llama3.2:latest",
                size_bytes=2 * 1024**3,
                parameter_size="3B",
                quantization_level="Q4_K_M",
            ),
            AvailableModel(name="qwen2.5:latest", size_bytes=1024**3),
        ),
    )

    result = runner.invoke(cli_module.app, ["models"])

    assert result.exit_code == 0
    assert "Models installed in Ollama (2)" in result.stdout
    assert "llama3.2:latest (default)" in result.stdout
    assert "qwen2.5:latest" in result.stdout
    assert "3B / Q4_K_M" in result.stdout
    assert "2.0 GiB" in result.stdout


def test_models_command_explains_when_no_models_are_installed(
    monkeypatch: MonkeyPatch,
) -> None:
    configure_cli(monkeypatch)

    result = runner.invoke(cli_module.app, ["models"])

    assert result.exit_code == 0
    assert "no models are installed" in result.stdout
    assert "ollama pull llama3.2" in result.stdout


def test_doctor_confirms_ollama_and_default_model(monkeypatch: MonkeyPatch) -> None:
    configure_cli(
        monkeypatch,
        models=(AvailableModel(name="llama3.2:latest"),),
    )

    result = runner.invoke(cli_module.app, ["doctor"])

    assert result.exit_code == 0
    assert "Ollama: available" in result.stdout
    assert "Installed models: 1" in result.stdout
    assert "Default model: llama3.2 is installed" in result.stdout


def test_doctor_returns_failure_when_default_model_is_missing(
    monkeypatch: MonkeyPatch,
) -> None:
    configure_cli(monkeypatch, models=(AvailableModel(name="qwen2.5:latest"),))

    result = runner.invoke(cli_module.app, ["doctor"])

    assert result.exit_code == 1
    assert "Default model: llama3.2 is missing" in result.stdout
    assert "ollama pull llama3.2" in result.stdout


def test_models_command_reports_ollama_unavailable(monkeypatch: MonkeyPatch) -> None:
    configure_cli(
        monkeypatch,
        error=LLMProviderError(
            code="provider_unavailable",
            public_message="Make sure Ollama is running.",
        ),
    )

    result = runner.invoke(cli_module.app, ["models"])

    assert result.exit_code == 1
    assert "Ollama is unavailable" in result.output
    assert "Make sure Ollama is running" in result.output


def test_chat_rejects_a_model_that_is_not_installed(monkeypatch: MonkeyPatch) -> None:
    configure_cli(monkeypatch, models=(AvailableModel(name="qwen2.5:latest"),))

    result = runner.invoke(cli_module.app, ["chat", "--model", "missing-model"])

    assert result.exit_code == 1
    assert "Model 'missing-model' is not installed" in result.output
    assert "ollama pull missing-model" in result.output


def test_model_name_matching_handles_ollama_implicit_latest_tag() -> None:
    models = (AvailableModel(name="llama3.2:latest"),)

    assert cli_module._model_is_installed("llama3.2", models)
    assert cli_module._model_is_installed("llama3.2:latest", models)
    assert not cli_module._model_is_installed("llama3.2:3b", models)
