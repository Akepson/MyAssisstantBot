"""Tests for configuration defaults and validation."""

import pytest
from pydantic import ValidationError

from myassistant.config.settings import Settings


def test_privacy_friendly_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.persistence_mode == "ephemeral"
    assert settings.ollama_host == "http://127.0.0.1:11434"
    assert settings.environment == "development"


def test_ollama_host_is_normalized() -> None:
    settings = Settings(_env_file=None, ollama_host="http://localhost:11434/")

    assert settings.ollama_host == "http://localhost:11434"


def test_ollama_host_requires_http_scheme() -> None:
    with pytest.raises(ValidationError, match="ollama_host"):
        Settings(_env_file=None, ollama_host="localhost:11434")


def test_local_persistence_is_not_enabled_by_accident() -> None:
    with pytest.raises(ValidationError, match="persistence_mode"):
        Settings(_env_file=None, persistence_mode="local")



def test_context_window_can_be_configured_with_safe_bounds() -> None:
    settings = Settings(_env_file=None, max_context_messages=24)

    assert settings.max_context_messages == 24


def test_context_window_rejects_unreasonable_values() -> None:
    with pytest.raises(ValidationError, match="max_context_messages"):
        Settings(_env_file=None, max_context_messages=1)
