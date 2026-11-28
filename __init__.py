"""ModeLab Zernike aberration correction for a ModMux SLM."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("AberrationCorrection")
except PackageNotFoundError:
    __version__ = "1.0.0"

from .optimizer import ModMuxAberrationCorrectionSMF, ModMuxAberrationCorrectionMMF
from .backends import pm, pmDhSNR

__all__ = [
    "ModMuxAberrationCorrectionSMF",
    "ModMuxAberrationCorrectionMMF",
    "pm",
    "pmDhSNR",
    "__version__",
]
