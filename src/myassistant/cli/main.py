"""Command-line entry point."""

import asyncio

import typer

from myassistant import __version__
from myassistant.application.conversations.events import (
    StreamCompleted,
    StreamDelta,
    StreamFailed,
    StreamStarted,
)
from myassistant.application.conversations.stream_reply import StreamAssistantReply
from myassistant.config.settings import get_settings
from myassistant.domain.conversations.conversation import Conversation
from myassistant.domain.conversations.message import ChatMessage, MessageRole
from myassistant.infrastructure.llm.ollama.provider import OllamaProvider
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
    typer.echo(f"Context window: {settings.max_context_messages} messages")
    typer.echo(f"Request timeout: {settings.request_timeout_seconds:g} seconds")
    typer.echo("This foundation does not write conversation content to disk.")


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

    typer.echo(f"MyAssisstantBot is ready ({selected_model}).")
    typer.echo("Your conversation stays in memory for this session only.")
    typer.echo("Type /exit or /quit to leave.\n")

    try:
        asyncio.run(
            _run_chat(
                model=selected_model,
                ollama_host=settings.ollama_host,
                max_context_messages=settings.max_context_messages,
                request_timeout_seconds=settings.request_timeout_seconds,
            )
        )
    except KeyboardInterrupt:
        typer.echo("\nSession ended.")


async def _run_chat(
    *,
    model: str,
    ollama_host: str,
    max_context_messages: int,
    request_timeout_seconds: float,
) -> None:
    """Run one ephemeral terminal conversation using the shared application engine."""
    provider = OllamaProvider(host=ollama_host)
    assistant = StreamAssistantReply(
        provider,
        max_context_messages=max_context_messages,
        request_timeout_seconds=request_timeout_seconds,
    )
    conversation = Conversation(
        system_message=ChatMessage(
            role=MessageRole.SYSTEM,
            content=(
                "You are MyAssisstantBot, a thoughtful personal AI assistant. "
                "Be clear, helpful, and honest. Do not claim to have taken actions "
                "that you have not actually performed."
            ),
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
            typer.echo("MyAssisstantBot: Talk to you soon.")
            return

        conversation.start_turn(user_input)

        try:
            async for event in assistant.execute(
                model=model,
                messages=conversation.messages_for_active_turn(),
            ):
                if isinstance(event, StreamStarted):
                    print("MyAssisstantBot: ", end="", flush=True)
                elif isinstance(event, StreamDelta):
                    print(event.content, end="", flush=True)
                elif isinstance(event, StreamCompleted):
                    print("\n", flush=True)
                    conversation.complete_active_turn(event.content)
                elif isinstance(event, StreamFailed):
                    print(f"\nMyAssisstantBot: {event.message}\n", flush=True)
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
