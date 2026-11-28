"""DigHolo measurement backends.

``pmDhSNR`` reads the latest modal coefficients (H and V) and returns
mode-group SNR in dB — same idea as the DigHolo coeffs viewport.
"""

from __future__ import annotations

import math

import numpy as np

from .pm import pm


class pmDhSNR(pm):
    """Wrap a DigHolo engine as an SNR meter over H+V modal coefficients.

    SNR = 10 log10(P_group / P_rest) using incoherent |c|^2 summed over
    both polarizations for the selected GI mode group (default: whole
    span of that group across H and V).
    """

    def __init__(self, dh, mode_group: int = 8, fibre_type: str = "GI"):
        self._dh = dh
        self._mode_group = int(mode_group)
        self._fibre_type = fibre_type

    def get_metric(self) -> str:
        return "dB"

    # --- optional DigHolo knobs (not part of the abstract pm API) ---

    def set_mode_group(self, mode_group: int) -> None:
        self._mode_group = int(mode_group)

    def get_mode_group(self) -> int:
        return self._mode_group

    def set_fibre_type(self, fibre_type: str) -> None:
        self._fibre_type = fibre_type

    def get_fibre_type(self) -> str:
        return self._fibre_type

    def get_mode_count(self) -> int | None:
        """Modes per polarization from the last ``basisGetCoefs``, if any."""
        try:
            _coefs, _batch, n_modes, _pol = self._dh.basisGetCoefs()
        except Exception:
            return None
        return int(n_modes)

    def measure(self) -> float:
        coefs, _batch, n_modes, pol_count = self._dh.basisGetCoefs()
        if coefs is None or getattr(coefs, "size", 0) == 0:
            return float("nan")

        frame = np.asarray(coefs[-1] if np.asarray(coefs).ndim == 2 else coefs)
        expected = int(n_modes) * int(pol_count)
        if int(frame.size) < expected:
            return float("nan")

        # DigHolo layout: polarization-major (H modes, then V modes, …)
        power = np.abs(frame[:expected].reshape(int(pol_count), int(n_modes))) ** 2
        start, end = self._group_span(int(n_modes))
        p_group = float(power[:, start:end].sum())
        p_total = float(power.sum())
        p_rest = p_total - p_group

        if p_group <= 0.0 and p_rest <= 0.0:
            return float("nan")
        if p_group <= 0.0:
            return float("-inf")
        if p_rest <= 0.0:
            return float("inf")
        return float(10.0 * math.log10(p_group / p_rest))

    def _group_span(self, n_modes: int) -> tuple[int, int]:
        g = self._mode_group
        if self._fibre_type == "GI":
            start = g * (g - 1) // 2
            end = start + g
            if end > n_modes:
                raise ValueError(
                    f"MG {g} needs modes [{start}:{end}), DigHolo has {n_modes}"
                )
            return start, end
        # fallback: use the full basis as one "group"
        return 0, n_modes
