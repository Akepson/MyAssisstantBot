"""Tests for configuration defaults and validation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from myassistant.config.settings import Settings


def test_privacy_friendly_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.persistence_mode is None
    assert settings.persistence_settings_path == Path.home() / ".myassistant" / "settings.json"
    assert settings.ollama_host == "http://127.0.0.1:11434"
    assert settings.environment == "development"
    assert settings.api_token is None
    assert settings.max_request_body_bytes == 262_144
    assert settings.max_concurrent_generations == 2
    assert settings.max_context_tokens == 8_192
    assert settings.reserved_output_tokens == 1_024


def test_ollama_host_is_normalized() -> None:
    settings = Settings(_env_file=None, ollama_host="http://localhost:11434/")

    assert settings.ollama_host == "http://localhost:11434"


def test_ollama_host_requires_http_scheme() -> None:
    with pytest.raises(ValidationError, match="ollama_host"):
        Settings(_env_file=None, ollama_host="localhost:11434")


def test_local_persistence_requires_an_explicit_mode() -> None:
    settings = Settings(_env_file=None, persistence_mode="local")

    assert settings.persistence_mode == "local"


def test_database_and_preferences_paths_expand_home_directory() -> None:
    settings = Settings(
        _env_file=None,
        database_path="~/.myassistant/test.sqlite3",
        persistence_settings_path="~/.myassistant/custom-settings.json",
    )

    assert settings.database_path == Path.home() / ".myassistant" / "test.sqlite3"
    assert settings.persistence_settings_path == (
        Path.home() / ".myassistant" / "custom-settings.json"
    )


def test_context_window_can_be_configured_with_safe_bounds() -> None:
    settings = Settings(_env_file=None, max_context_messages=24)

    assert settings.max_context_messages == 24


def test_context_window_rejects_unreasonable_values() -> None:
    with pytest.raises(ValidationError, match="max_context_messages"):
        Settings(_env_file=None, max_context_messages=1)


def test_request_timeout_can_be_configured() -> None:
    settings = Settings(_env_file=None, request_timeout_seconds=90)

    assert settings.request_timeout_seconds == 90


def test_request_timeout_must_be_positive() -> None:
    with pytest.raises(ValidationError, match="request_timeout_seconds"):
        Settings(_env_file=None, request_timeout_seconds=0)


def test_request_body_limit_can_be_configured_within_bounds() -> None:
    settings = Settings(_env_file=None, max_request_body_bytes=1_024)

    assert settings.max_request_body_bytes == 1_024


def test_request_body_limit_rejects_unreasonable_values() -> None:
    with pytest.raises(ValidationError, match="max_request_body_bytes"):
        Settings(_env_file=None, max_request_body_bytes=512)


def test_concurrent_generation_limit_can_be_configured() -> None:
    settings = Settings(_env_file=None, max_concurrent_generations=4)

    assert settings.max_concurrent_generations == 4


def test_concurrent_generation_limit_rejects_unreasonable_values() -> None:
    with pytest.raises(ValidationError, match="max_concurrent_generations"):
        Settings(_env_file=None, max_concurrent_generations=0)


def test_api_token_requires_at_least_32_bytes() -> None:
    with pytest.raises(ValidationError, match="api_token"):
        Settings(_env_file=None, api_token="too-short")


def test_api_token_rejects_whitespace() -> None:
    with pytest.raises(ValidationError, match="api_token"):
        Settings(_env_file=None, api_token="a" * 31 + " ")


def test_token_context_budget_can_be_configured() -> None:
    settings = Settings(
        _env_file=None,
        max_context_tokens=16_384,
        reserved_output_tokens=2_048,
    )

    assert settings.max_context_tokens == 16_384
    assert settings.reserved_output_tokens == 2_048


def test_token_context_budget_rejects_unreasonable_values() -> None:
    with pytest.raises(ValidationError, match="max_context_tokens"):
        Settings(_env_file=None, max_context_tokens=128)

    with pytest.raises(ValidationError, match="reserved_output_tokens"):
        Settings(_env_file=None, reserved_output_tokens=32)


def test_retry_configuration_has_safe_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.max_retries == 2
    assert settings.retry_base_delay_seconds == 0.25


def test_retry_configuration_can_be_customized() -> None:
    settings = Settings(
        _env_file=None,
        max_retries=4,
        retry_base_delay_seconds=0.5,
    )

    assert settings.max_retries == 4
    assert settings.retry_base_delay_seconds == 0.5


def test_retry_configuration_rejects_unreasonable_values() -> None:
    with pytest.raises(ValidationError, match="max_retries"):
        Settings(_env_file=None, max_retries=6)
    with pytest.raises(ValidationError, match="retry_base_delay_seconds"):
        Settings(_env_file=None, retry_base_delay_seconds=0)
