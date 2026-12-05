"""Log file for the band; pythonw has no console to print to."""

from __future__ import annotations

import logging
import os
import sys

from .config import data_dir, log_level

LOG_DIR = "output"
LOG_FILE = "band.log"
LOG_LEVEL_ENV = "CCNU_LOG_LEVEL"
DEFAULT_LEVEL = "WARNING"


def silence_streams() -> None:
    """Fill the missing streams that pythonw leaves as None."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def setup() -> logging.Logger:
    """Send the band log to the writable output dir and return the band logger.

    pythonw has no console, so an unusable log directory must not raise.
    """
    logger = logging.getLogger("ccnu_epower.band")
    if logger.handlers:
        return logger
    level = os.getenv(LOG_LEVEL_ENV, DEFAULT_LEVEL).strip().upper()
    logger.setLevel(log_level(level))
    try:
        directory = data_dir(LOG_DIR)
        handler = logging.FileHandler(
            os.path.join(directory, LOG_FILE), encoding="utf-8", delay=True
        )
    except OSError:
        return logger
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    logger.addHandler(handler)
    return logger
