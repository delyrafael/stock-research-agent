"""Settings from the process environment, then an explicit ``.env`` path.

Never ``load_dotenv()`` without a path and never mutate ``os.environ``: the key must only
reach the SDK through ``ClaudeAgentOptions.env``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values
from pydantic import SecretStr

DEFAULT_SONNET = "anthropic/claude-sonnet-5.5"
DEFAULT_HAIKU = "anthropic/claude-haiku-5.5"

# USD per million tokens (input, output), used only when OpenRouter usage is unavailable.
DEFAULT_PRICES: dict[str, tuple[float, float]] = {
    DEFAULT_SONNET: (3.0, 15.0),
    DEFAULT_HAIKU: (1.0, 5.0),
}


@dataclass
class Settings:
    openrouter_api_key: SecretStr | None
    openrouter_base_url: str = "https://openrouter.ai/api"
    supervisor_model: str = DEFAULT_SONNET
    specialist_model: str = DEFAULT_HAIKU
    coingecko_demo_api_key: str | None = None
    reports_dir: Path = Path("reports")
    cache_dir: Path = Path(".cache")
    run_timeout_s: float = 240.0
    max_output_tokens: int = 4096
    prices: dict[str, tuple[float, float]] = field(default_factory=lambda: dict(DEFAULT_PRICES))

    def __repr__(self) -> str:  # never show the key, even by accident
        return f"Settings(supervisor_model={self.supervisor_model!r}, key=***)"

    @classmethod
    def load(
        cls, env_file: Path | None = None, environ: Mapping[str, str] | None = None
    ) -> Settings:
        """Process env wins over ``.env``. ``env_file=None`` reads ``./.env`` if present."""
        file_values: dict[str, str | None] = {}
        path = env_file if env_file is not None else Path.cwd() / ".env"
        if path.is_file():
            file_values = dict(dotenv_values(path))
        env = dict(os.environ if environ is None else environ)

        def get(name: str) -> str | None:
            value = env.get(name) or file_values.get(name)
            return value.strip() if value else None

        key = get("OPENROUTER_API_KEY")
        settings = cls(openrouter_api_key=SecretStr(key) if key else None)
        if v := get("OPENROUTER_BASE_URL"):
            settings.openrouter_base_url = v.rstrip("/")
        if v := get("SUPERVISOR_MODEL"):
            settings.supervisor_model = v
        if v := get("SPECIALIST_MODEL"):
            settings.specialist_model = v
        settings.coingecko_demo_api_key = get("COINGECKO_DEMO_API_KEY")
        if v := get("REPORTS_DIR"):
            settings.reports_dir = Path(v)
        if v := get("RUN_TIMEOUT_S"):
            settings.run_timeout_s = float(v)
        return settings

    def key(self) -> str:
        from research_agent.errors import ConfigError

        if self.openrouter_api_key is None:
            raise ConfigError("OPENROUTER_API_KEY tidak ditemukan di environment atau .env")
        return self.openrouter_api_key.get_secret_value()
