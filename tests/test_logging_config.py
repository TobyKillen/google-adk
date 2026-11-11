"""Tests for shared application logging configuration."""

import logging

from a2ui_agent.logging_config import configure_logging, get_logger


def test_get_logger_returns_named_standard_logger() -> None:
    """Every module receives a standard logger with its requested name."""

    logger = get_logger("a2ui_agent.test")

    assert isinstance(logger, logging.Logger)
    assert logger.name == "a2ui_agent.test"


def test_configure_logging_accepts_known_level() -> None:
    """Shared logging configuration accepts environment-style level names."""

    configure_logging("WARNING")

    assert logging.getLevelName("WARNING") == logging.WARNING
