"""Tests for application logging configuration."""

import pytest

from myassistant.logging.setup import configure_logging


def test_invalid_log_level_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unsupported log level"):
        configure_logging("VERBOSE")
