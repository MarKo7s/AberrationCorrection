from pathlib import Path
import logging

import numpy as np

# Log next to the AberrationCorrection package root (same place as before the split).
_LOG_PATH = Path(__file__).resolve().parent.parent / "aberration_optimization.log"


def _build_logger():
    """File logger for one optimization run. Attach the handler only once."""
    logger = logging.getLogger("aberration_optimization")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.FileHandler(_LOG_PATH, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger


_logger = _build_logger()


def _format_log_value(value):
    """Render one stored field as a single readable log line."""
    if isinstance(value, np.ndarray):
        return np.array2string(value, precision=4, suppress_small=True, separator=", ")
    return value


class OptimStop(Exception):
    pass
