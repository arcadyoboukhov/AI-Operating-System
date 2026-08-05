from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class AiOsConfig:
    workspace: Path = Path(".aios_workspace")
    python_timeout_seconds: int = 5
    browser_timeout_seconds: int = 10
    max_read_bytes: int = 50_000
    max_web_bytes: int = 500_000

    @classmethod
    def from_env(cls) -> "AiOsConfig":
        return cls(
            workspace=Path(os.environ.get("AI_OS_WORKSPACE", ".aios_workspace")),
            python_timeout_seconds=_int_env("AI_OS_PYTHON_TIMEOUT_SECONDS", 5),
            browser_timeout_seconds=_int_env("AI_OS_BROWSER_TIMEOUT_SECONDS", 10),
            max_read_bytes=_int_env("AI_OS_MAX_READ_BYTES", 50_000),
            max_web_bytes=_int_env("AI_OS_MAX_WEB_BYTES", 500_000),
        )


def _int_env(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError:
        return default
    return parsed if parsed > 0 else default

