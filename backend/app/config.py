"""Backend settings. Paths and limits are fixed; three values can be set with environment variables."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

MAX_TEXT_CHARS = 2000
MAX_BATCH = 100


@dataclass(frozen=True)
class Settings:
    model_path: Path = REPO_ROOT / "models" / "baseline_best.joblib"
    model_sha256: str = "10f010c5662c9d46a888ac43112c0164b059516304cd1c8956cdf2f1fcd3d784"
    # Provisional: chosen in Phase 4 on training data (3% error target), not on SMS.
    margin_threshold: float = 0.648
    allowed_origins: tuple[str, ...] = ()
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "[::1]")

    def __post_init__(self) -> None:
        if not math.isfinite(self.margin_threshold) or self.margin_threshold < 0:
            raise ValueError("The margin threshold must be a finite number of 0 or more.")

    @classmethod
    def from_env(cls) -> Settings:
        """Read EMOTIS_MARGIN_THRESHOLD, EMOTIS_ALLOWED_ORIGINS and EMOTIS_ALLOWED_HOSTS (both comma-separated)."""
        def names(variable: str) -> tuple[str, ...]:
            return tuple(v.strip() for v in os.environ.get(variable, "").split(",") if v.strip())

        return cls(
            margin_threshold=float(os.environ.get("EMOTIS_MARGIN_THRESHOLD", cls.margin_threshold)),
            allowed_origins=names("EMOTIS_ALLOWED_ORIGINS"),
            allowed_hosts=tuple(h.lower() for h in names("EMOTIS_ALLOWED_HOSTS")) or cls.allowed_hosts,
        )
