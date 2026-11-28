"""Abstract measurement backend for aberration optimization.

Concrete backends wrap a sensor (power meter, DigHolo, …) behind
``measure()`` / ``get_metric()`` so the optimizer stays metric-agnostic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class pm(ABC):
    """Minimal power / figure-of-merit interface."""

    @abstractmethod
    def measure(self) -> float:
        """One scalar sample used by the optimizer (higher is better)."""

    @abstractmethod
    def get_metric(self) -> str:
        """Unit / scale of ``measure()``, e.g. ``\"dB\"`` or ``\"linear\"``."""
