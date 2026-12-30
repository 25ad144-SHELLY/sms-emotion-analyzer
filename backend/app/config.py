"""Backend settings. Paths and sizes are fixed; the other values can be set with environment variables."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

MAX_TEXT_CHARS = 2000
MAX_BATCH = 100
MIN_SECRET_CHARS = 32
# The files of each model below models/, with their SHA-256. None: not trained and released yet, so it cannot be chosen.
# "experiments/v3/pipeline.py release" prints the V3 values and its threshold. See experiments/v3/README.md.
MODELS: dict[str, dict[str, str | None]] = {
    "v1": {"baseline_best.joblib": "10f010c5662c9d46a888ac43112c0164b059516304cd1c8956cdf2f1fcd3d784"},
    "v2": {"v2/feature_extractor.joblib": "5274137347fbfd7177a9e5d64c80ab934077a97bcff0b7725bca9009fa26cc06",
           "v2/linear_svm.joblib": "14c750ddd3b924c3d8775db8fc15c50d18842dce78768700eece9dab257ec6e0"},
    "v3": {"v3/feature_extractor.joblib": None, "v3/linear_svm.joblib": None},
}
# Provisional, and not chosen on SMS. For V1 it comes from Phase 4 (3% error target on training data). It also suits V2:
# on V2's validation messages 91.6% are at or above it with 0.9% wrong, against 86.3% and 0.9% for V1.
MARGIN_THRESHOLDS: dict[str, float | None] = {"v1": 0.648, "v2": 0.648, "v3": None}


def is_released(model: str) -> bool:
    return None not in (*MODELS[model].values(), MARGIN_THRESHOLDS[model])


@dataclass(frozen=True)
class Settings:
    model: str = "v2"  # "v1" goes back to the earlier model
    models_dir: Path = REPO_ROOT / "models"
    margin_threshold: float | None = None  # None: the model's own value in MARGIN_THRESHOLDS
    allowed_origins: tuple[str, ...] = ()
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "[::1]")
    # Requests per client and minute; 0 turns a limit off.
    rate_limit: int = 60  # predict and explain together
    batch_rate_limit: int = 10
    # How many proxies in front of the server add to X-Forwarded-For; 0 ignores the header. See ratelimit.client_key.
    trusted_proxies: int = 0
    # Accounts. With accounts_required, the server refuses to start without the two secrets.
    accounts_required: bool = False
    database_url: str = field(default="", repr=False)
    jwt_secret: str = field(default="", repr=False)
    cookie_secure: bool = True  # False only for a website opened over plain HTTP on your own computer
    signup_rate_limit: int = 10  # per client and minute
    login_rate_limit: int = 30  # per client and minute
    login_email_rate_limit: int = 5  # per email and minute, from all clients together

    def __post_init__(self) -> None:
        if self.model not in MODELS:
            raise ValueError(f"EMOTIS_MODEL must be one of: {', '.join(MODELS)}.")
        if not is_released(self.model):
            raise ValueError(f"EMOTIS_MODEL={self.model} is not available: this model has not been trained and released yet.")
        if self.margin_threshold is None:
            object.__setattr__(self, "margin_threshold", MARGIN_THRESHOLDS[self.model])
        if not math.isfinite(self.margin_threshold) or self.margin_threshold < 0:
            raise ValueError("The margin threshold must be a finite number of 0 or more.")
        if self.jwt_secret and len(self.jwt_secret) < MIN_SECRET_CHARS:
            raise ValueError(f"EMOTIS_JWT_SECRET must have at least {MIN_SECRET_CHARS} characters.")
        if min(self.rate_limit, self.batch_rate_limit, self.trusted_proxies, self.signup_rate_limit,
               self.login_rate_limit, self.login_email_rate_limit) < 0:
            raise ValueError("Rate limits and the number of trusted proxies must be 0 or more.")

    @classmethod
    def from_env(cls) -> Settings:
        """Read the EMOTIS_* variables listed in backend/README.md. Origins and hosts are comma-separated."""
        def names(variable: str) -> tuple[str, ...]:
            return tuple(v.strip() for v in os.environ.get(variable, "").split(",") if v.strip())

        secure = os.environ.get("EMOTIS_COOKIE_SECURE", "true").strip().lower()
        if secure not in {"true", "false"}:
            raise ValueError("EMOTIS_COOKIE_SECURE must be true or false.")
        return cls(
            model=os.environ.get("EMOTIS_MODEL", "").strip().lower() or cls.model,
            margin_threshold=float(own) if (own := os.environ.get("EMOTIS_MARGIN_THRESHOLD")) is not None else None,
            allowed_origins=names("EMOTIS_ALLOWED_ORIGINS"),
            allowed_hosts=tuple(h.lower() for h in names("EMOTIS_ALLOWED_HOSTS")) or cls.allowed_hosts,
            rate_limit=int(os.environ.get("EMOTIS_RATE_LIMIT", cls.rate_limit)),
            batch_rate_limit=int(os.environ.get("EMOTIS_BATCH_RATE_LIMIT", cls.batch_rate_limit)),
            trusted_proxies=int(os.environ.get("EMOTIS_TRUSTED_PROXIES", cls.trusted_proxies)),
            accounts_required=True,
            database_url=os.environ.get("DATABASE_URL", "").strip(),
            jwt_secret=os.environ.get("EMOTIS_JWT_SECRET", "").strip(),
            cookie_secure=secure == "true",
            signup_rate_limit=int(os.environ.get("EMOTIS_SIGNUP_RATE_LIMIT", cls.signup_rate_limit)),
            login_rate_limit=int(os.environ.get("EMOTIS_LOGIN_RATE_LIMIT", cls.login_rate_limit)),
            login_email_rate_limit=int(os.environ.get("EMOTIS_LOGIN_EMAIL_RATE_LIMIT", cls.login_email_rate_limit)),
        )
