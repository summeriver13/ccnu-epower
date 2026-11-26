"""Log file for the band; pythonw has no console to print to."""

from __future__ import annotations

import logging
import os
import sys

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
    """Send the band log to output/band.log and return the band logger."""
    logger = logging.getLogger("ccnu_epower.band")
    if logger.handlers:
        return logger
    os.makedirs(LOG_DIR, exist_ok=True)
    handler = logging.FileHandler(
        os.path.join(LOG_DIR, LOG_FILE), encoding="utf-8", delay=True
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    logger.addHandler(handler)
    logger.setLevel(os.getenv(LOG_LEVEL_ENV, DEFAULT_LEVEL).upper())
    return logger
