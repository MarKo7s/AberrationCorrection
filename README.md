# AberrationCorrection

ModeLab search of Zernike coefficients, and an optional centering step, for a ModMux SLM. The SLM, Zernike engine, and power meter are passed in. This package does not open hardware.

## Package layout

```
AberrationCorrection/
├── optimizer.py         ModMuxAberrationCorrection
├── ui/                  PySide6 launch panel
├── scripts/release.py   git-tag release automation
├── pyproject.toml       package metadata + version
└── CHANGELOG.md
```

## Canonical imports

```python
from AberrationCorrection import ModMuxAberrationCorrection
from AberrationCorrection.ui import OptimizerWidget  # requires the gui extra
```

## Quick start

```python
from zernikes.zernike_catalog import ABERRATION_GROUPS

optimizer = ModMuxAberrationCorrection(
    slmEgine=slm,
    zernikeEngine=zernike,
    powermeterEngine=powermeter,
    slmWidget=slm_gui,
    zernikeWidget=zernike_gui,
    powermeterWidget=powermeter_gui,
)
keys = [key for key, _label in ABERRATION_GROUPS]
gui = OptimizerWidget(optimizer, keys)
gui.show()
```

`optimize("HV", ["defocus", "coma", "center"])` runs centering, then the selected Zernike groups, then centering again, on H and then V. The panel disables the instrument widgets for the run and restores them when the thread ends.

## GUI

<!-- gui-screenshot -->
![AberrationCorrection GUI](docs/images/gui.png)
<!-- /gui-screenshot -->

## Installation

### From GitHub (tagged release)

```bash
pip install "AberrationCorrection[gui] @ git+https://github.com/MarKo7s/AberrationCorrection.git@v1.0.0"
```

That install also pulls the pinned engines: `slm` v0.3.0, `zernikes` v1.1.0, `powermeters` v0.2.0, and `cameras` v0.2.1.

### Local development (editable install)

```bash
pip install -e ".[gui,notebooks]"
```

### Conda environment

Conda provides **Python + pip only**. Install numpy, scipy, and PySide6 with **pip** so conda Qt DLLs do not conflict with PySide6 on Windows.

```bash
conda create -n aberrationcorrection python=3.11 pip -y
conda activate aberrationcorrection
pip install -e ".[gui,notebooks]"
```

## Developer notes

### Versioning

The package version is defined in **one place only**: `pyproject.toml` → `[project].version`.

Do **not** edit `__init__.py` on each release. `AberrationCorrection.__version__` is read from pip metadata after install.

Use [semantic versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.

### Releasing a new version

1. Add `## [X.Y.Z]` at the top of `CHANGELOG.md`.
2. Set `version = "X.Y.Z"` in `pyproject.toml`.
3. Commit.
4. `python scripts/release.py --from-changelog`
