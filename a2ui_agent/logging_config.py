"""Application logging configuration shared by CLI entry points."""

import logging


def get_logger(name: str) -> logging.Logger:
    """Return a module logger governed by the process logging configuration."""

    return logging.getLogger(name)


def configure_logging(level: str = "INFO") -> None:
    """Configure structured, timestamped process logging once."""

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
