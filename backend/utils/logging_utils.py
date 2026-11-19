"""Shared logging utilities for backend modules."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from backend.config import config

LOG_DIRECTORY = config.log_directory.expanduser().resolve()
LOG_FILE = LOG_DIRECTORY / "backend.log"
_LOGGER_NAME = "backend"


def get_logger(name: str) -> logging.Logger:
    """Return a backend logger using the configured file or stderr destination."""
    if name != _LOGGER_NAME and not name.startswith(f"{_LOGGER_NAME}."):
        raise ValueError("Logger name must be within the backend namespace")

    namespace_logger = logging.getLogger(_LOGGER_NAME)
    configured = any(
        type(handler) is logging.StreamHandler if config.log_to_stderr else
        isinstance(handler, RotatingFileHandler) and Path(handler.baseFilename) == LOG_FILE
        for handler in namespace_logger.handlers
    )
    if not configured:
        if config.log_to_stderr:
            handler = logging.StreamHandler()
        else:
            LOG_DIRECTORY.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(
                LOG_FILE,
                maxBytes=10 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s"
        ))
        namespace_logger.addHandler(handler)
    log_level = getattr(logging, config.log_level.upper())
    namespace_logger.setLevel(log_level)
    namespace_logger.propagate = False
    for handler in namespace_logger.handlers:
        handler.setLevel(log_level)
    return logging.getLogger(name)
