# Changelog

## [1.1.0] - 2026-11-28

- Rename `ModMuxAberrationCorrection` → `ModMuxAberrationCorrectionSMF` (power-meter / single-mode fibre).
- Add `ModMuxAberrationCorrectionMMF` (DigHolo SNR) and `backends.pm` / `pmDhSNR`.
- Split optimizers into `optimizer/` package (`smf.py`, `mmf.py`, shared `_common.py`).
- Multi-pass `znk → center` loop with early exit on stop/failure; `OptimizerWidget` passes spinbox.
- MMF Powell tolerances: shared `ftol`, separate `xtol` for Zernike vs center; optimize raw SNR (no power-ratio reference).

## [1.0.0] - 2026-09-28

- Powell search of Zernike aberration groups, with an optional centering step.
- Launch panel for polarization and aberration selection.
- Pin the engines used by the optimizer: slm v0.3.0, zernikes v1.1.0, powermeters v0.2.0, cameras v0.2.1.
