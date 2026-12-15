"""Command-line entry point."""

import asyncio
from collections.abc import Sequence

import typer
import uvicorn

from myassistant import __version__
from myassistant.application.conversations.events import (
    StreamCompleted,
    StreamDelta,
    StreamFailed,
    StreamRetrying,
    StreamStarted,
)
from myassistant.application.conversations.prompt import DEFAULT_SYSTEM_PROMPT
from myassistant.application.conversations.stream_reply import StreamAssistantReply
from myassistant.application.models.list_available_models import ListAvailableModels
from myassistant.application.ports.errors import LLMProviderError
from myassistant.config.settings import Settings, get_settings
from myassistant.domain.conversations.conversation import Conversation
from myassistant.domain.conversations.message import ChatMessage, MessageRole
from myassistant.domain.models.available_model import AvailableModel
from myassistant.infrastructure.llm.ollama.provider import OllamaProvider
from myassistant.logging.setup import configure_logging

app = typer.Typer(
    name="myassistant",
    help="Run and inspect your local Akepson installation.",
    no_args_is_help=True,
)


@app.callback()
def cli() -> None:
    """Manage the local Akepson installation."""


LOCAL_API_HOST = "127.0.0.1"


@app.command()
def serve(
    port: int = typer.Option(8000, "--port", "-p", help="Local API port (default: 8000)."),
    reload: bool = typer.Option(False, "--reload", help="Reload the API when source files change."),
) -> None:
    """Start the local API and browser client on loopback only."""
    if not 1 <= port <= 65_535:
        typer.echo("Port must be between 1 and 65535.", err=True)
        raise typer.Exit(code=2)

    settings = get_settings()
    configure_logging(settings.log_level)
    typer.echo(f"Starting the local API at http://{LOCAL_API_HOST}:{port}")
    uvicorn.run(
        "myassistant.api.app:app",
        host=LOCAL_API_HOST,
        port=port,
        reload=reload,
        log_level=settings.log_level.lower(),
    )


def _model_key(name: str) -> str:
    """Normalize an omitted Ollama tag to its default 'latest' tag."""
    normalized = name.strip()
    return normalized if ":" in normalized else f"{normalized}:latest"


def _model_is_installed(model_name: str, models: Sequence[AvailableModel]) -> bool:
    """Compare model names while respecting Ollama's implicit latest tag."""
    target = _model_key(model_name).casefold()
    return any(_model_key(model.name).casefold() == target for model in models)


def _format_model_size(size_bytes: int | None) -> str:
    """Format a model size without requiring a third-party display library."""
    if size_bytes is None:
        return "size unknown"

    size = float(size_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size_bytes} B"


def _discover_models(settings: Settings) -> tuple[AvailableModel, ...]:
    """Fetch installed model metadata and present provider errors consistently."""
    provider = OllamaProvider(host=settings.ollama_host)
    try:
        return asyncio.run(ListAvailableModels(provider).execute())
    except LLMProviderError as exc:
        typer.echo(f"Ollama is unavailable: {exc.public_message}", err=True)
        raise typer.Exit(code=1) from exc


@app.command()
def status() -> None:
    """Show the active configuration without contacting external services."""
    settings = get_settings()
    configure_logging(settings.log_level)
    typer.echo(f"Akepson {__version__}")
    typer.echo(f"Environment: {settings.environment}")
    typer.echo(f"Persistence: {settings.persistence_mode or 'ephemeral'}")
    typer.echo(f"Default model: {settings.default_model}")
    typer.echo(
        f"Context window: {settings.max_context_messages} messages / "
        f"{settings.max_context_tokens} tokens"
    )
    typer.echo(f"Reserved output: {settings.reserved_output_tokens} tokens")
    typer.echo(f"Transient retries: {settings.max_retries}")
    typer.echo(f"Request timeout: {settings.request_timeout_seconds:g} seconds")
    typer.echo("This foundation does not write conversation content to disk.")


@app.command("models")
def list_models() -> None:
    """List models installed in the configured Ollama instance."""
    settings = get_settings()
    configure_logging(settings.log_level)
    models = _discover_models(settings)

    if not models:
        typer.echo("Ollama is running, but no models are installed.")
        typer.echo(f"Install the default model with: ollama pull {settings.default_model}")
        return

    typer.echo(f"Models installed in Ollama ({len(models)}):")
    for model in models:
        default_marker = (
            " (default)" if _model_is_installed(settings.default_model, [model]) else ""
        )
        typer.echo(f"- {model.name}{default_marker} — {_format_model_size(model.size_bytes)}")
        if model.parameter_size or model.quantization_level:
            details = " / ".join(
                value
                for value in (model.parameter_size, model.quantization_level)
                if value is not None
            )
            typer.echo(f"  {details}")


@app.command()
def doctor() -> None:
    """Check Ollama connectivity and whether the configured default model is installed."""
    settings = get_settings()
    configure_logging(settings.log_level)
    models = _discover_models(settings)

    typer.echo(f"Ollama: available ({settings.ollama_host})")
    typer.echo(f"Installed models: {len(models)}")

    if _model_is_installed(settings.default_model, models):
        typer.echo(f"Default model: {settings.default_model} is installed")
        return

    typer.echo(f"Default model: {settings.default_model} is missing")
    typer.echo(f"Install it with: ollama pull {settings.default_model}")
    raise typer.Exit(code=1)


@app.command()
def chat(
    model: str = typer.Option(
        "",
        "--model",
        "-m",
        help="Installed Ollama model to use. Defaults to the configured model.",
    ),
) -> None:
    """Start an interactive chat session with a local Ollama model."""
    settings = get_settings()
    configure_logging(settings.log_level)
    selected_model = model.strip() or settings.default_model

    models = _discover_models(settings)
    if not _model_is_installed(selected_model, models):
        typer.echo(
            f"Model '{selected_model}' is not installed. "
            f"Install it with: ollama pull {selected_model}",
            err=True,
        )
        raise typer.Exit(code=1)

    typer.echo(f"Akepson is ready ({selected_model}).")
    typer.echo("Your conversation stays in memory for this session only.")
    typer.echo("Type /exit or /quit to leave.\n")

    try:
        asyncio.run(
            _run_chat(
                model=selected_model,
                ollama_host=settings.ollama_host,
                max_context_messages=settings.max_context_messages,
                max_context_tokens=settings.max_context_tokens,
                reserved_output_tokens=settings.reserved_output_tokens,
                request_timeout_seconds=settings.request_timeout_seconds,
                max_retries=settings.max_retries,
                retry_base_delay_seconds=settings.retry_base_delay_seconds,
            )
        )
    except KeyboardInterrupt:
        typer.echo("\nSession ended.")


async def _run_chat(
    *,
    model: str,
    ollama_host: str,
    max_context_messages: int,
    max_context_tokens: int,
    reserved_output_tokens: int,
    request_timeout_seconds: float,
    max_retries: int,
    retry_base_delay_seconds: float,
) -> None:
    """Run one ephemeral terminal conversation using the shared application engine."""
    provider = OllamaProvider(host=ollama_host)
    assistant = StreamAssistantReply(
        provider,
        model_context_provider=provider,
        max_context_messages=max_context_messages,
        max_context_tokens=max_context_tokens,
        reserved_output_tokens=reserved_output_tokens,
        request_timeout_seconds=request_timeout_seconds,
        max_retries=max_retries,
        retry_base_delay_seconds=retry_base_delay_seconds,
    )
    conversation = Conversation(
        system_message=ChatMessage(
            role=MessageRole.SYSTEM,
            content=DEFAULT_SYSTEM_PROMPT,
        )
    )

    while True:
        try:
            user_input = input("You: ").strip()
        except EOFError:
            typer.echo("\nSession ended.")
            return

        if not user_input:
            continue
        if user_input.casefold() in {"/exit", "/quit", "exit", "quit"}:
            typer.echo("Akepson: Talk to you soon.")
            return

        conversation.start_turn(user_input)

        try:
            async for event in assistant.execute(
                model=model,
                messages=conversation.messages_for_active_turn(),
            ):
                if isinstance(event, StreamStarted):
                    print("Akepson: ", end="", flush=True)
                elif isinstance(event, StreamRetrying):
                    typer.echo(
                        f"Temporary provider issue; retrying {event.attempt}/{event.max_attempts}."
                    )
                elif isinstance(event, StreamDelta):
                    print(event.content, end="", flush=True)
                elif isinstance(event, StreamCompleted):
                    print("\n", flush=True)
                    conversation.complete_active_turn(event.content)
                elif isinstance(event, StreamFailed):
                    print(f"\nAkepson: {event.message}\n", flush=True)
                    conversation.fail_active_turn(event.code)
        except asyncio.CancelledError:
            if conversation.active_turn is not None:
                conversation.cancel_active_turn()
            raise
        finally:
            if conversation.active_turn is not None:
                conversation.fail_active_turn("interrupted")


def main() -> None:
    """Run the command-line application."""
    app()
