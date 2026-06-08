"""
config.py
Load API keys and sender config from .env (or real environment variables).

Required keys — the pipeline exits early with a clear message if any are missing.
"""

import os
from pathlib import Path

REQUIRED_KEYS = [
    "OCEAN_API_KEY",
    "PROSPEO_API_KEY",
    "BREVO_API_KEY",
    "SENDER_EMAIL",
    "SENDER_NAME",
]


def load_config() -> dict[str, str]:
    """Parse .env then overlay real env vars. Raise on missing keys."""
    env_path = Path(".env")
    if env_path.exists():
        _parse_dotenv(env_path)

    cfg: dict[str, str] = {}
    missing: list[str]  = []

    for key in REQUIRED_KEYS:
        val = os.environ.get(key, "").strip()
        if not val:
            missing.append(key)
        cfg[key] = val

    if missing:
        lines = "\n  ".join(missing)
        raise EnvironmentError(
            f"\nMissing required keys in .env:\n  {lines}\n\n"
            "Copy .env.example → .env and fill in every value before running.\n"
        )

    return cfg


def _parse_dotenv(path: Path) -> None:
    """Minimal .env reader. KEY=VALUE, strips quotes, ignores # comments."""
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key   = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
