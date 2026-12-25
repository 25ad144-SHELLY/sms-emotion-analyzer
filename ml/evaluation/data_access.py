"""Test-set protection for EMOTIS.

Two layers:

1. ``load_split`` only knows how to load ``train`` and ``validation``.
2. ``install_test_lock`` adds a process-wide audit hook that raises *before*
   any file containing test messages is opened, whichever library opens it.
   Python audit hooks cannot be removed, so the lock holds until exit.

This guards against accidental access. It is not a security boundary against
someone who deliberately runs other code.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = REPO_ROOT / "ml" / "data" / "processed"

ALLOWED_SPLITS: dict[str, str] = {
    "train": "train_clean.csv",
    "validation": "validation_clean.csv",
}

# The two test files, plus Phase 1 audit exports that quote test rows verbatim.
PROTECTED_FILENAMES: frozenset[str] = frozenset({
    "test.csv",
    "test_clean.csv",
    "conflicting_labels.csv",
    "cross_split_overlap.csv",
    "duplicate_records.csv",
})

_opened_repo_files: set[str] = set()
_lock_installed = False


class TestSetLockedError(RuntimeError):
    """Raised when code tries to reach the locked test set."""

    __test__ = False  # not a pytest test class


def load_split(name: str) -> tuple[list[str], np.ndarray]:
    """Return ``(texts, labels)`` for ``train`` or ``validation`` only."""
    if name not in ALLOWED_SPLITS:
        raise TestSetLockedError(
            f"Split {name!r} is not available. Allowed: {sorted(ALLOWED_SPLITS)}. The test set is locked."
        )
    df = pd.read_csv(PROCESSED_DIR / ALLOWED_SPLITS[name], dtype=str, keep_default_na=False)
    if list(df.columns) != ["text", "label"]:
        raise ValueError(f"Unexpected schema for {name}: {list(df.columns)}")
    return df["text"].tolist(), df["label"].astype(int).to_numpy()


def _audit_hook(event: str, args: tuple) -> None:
    if event != "open" or not args or not isinstance(args[0], (str, bytes, os.PathLike)):
        return
    path = os.fsdecode(args[0])
    if os.path.basename(path).lower() in PROTECTED_FILENAMES:
        raise TestSetLockedError(f"Blocked before opening locked test data: {os.path.basename(path)}")
    full = os.path.abspath(path)
    root = str(REPO_ROOT)
    if full.lower().startswith(root.lower() + os.sep) and f"{os.sep}.venv{os.sep}" not in full:
        _opened_repo_files.add(os.path.relpath(full, root).replace("\\", "/"))


def install_test_lock() -> None:
    """Block test-data access for the rest of this process and log repo files opened."""
    global _lock_installed
    if not _lock_installed:
        sys.addaudithook(_audit_hook)
        _lock_installed = True


def opened_repo_files() -> list[str]:
    """Repository files opened since the lock was installed."""
    return sorted(_opened_repo_files)
