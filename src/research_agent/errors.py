"""Errors that end a run, each with its CLI exit code (design 5.1)."""

from __future__ import annotations


class ResearchAgentError(Exception):
    exit_code = 1


class UnknownTickerError(ResearchAgentError):
    exit_code = 2


class OutOfScopeCryptoError(ResearchAgentError):
    exit_code = 3


class ConfigError(ResearchAgentError):
    """Key missing, rejected or out of credit; OpenRouter unreachable."""

    exit_code = 4


class ProviderAuthError(ConfigError):
    """The model provider rejected a request mid-run (401/402)."""


class AllSpecialistsFailed(ResearchAgentError):
    exit_code = 5


class DataUnavailable(Exception):
    """A data source failed after retries. Becomes a tool error, never ends the run."""

    def __init__(self, source: str, reason: str) -> None:
        super().__init__(f"{source}: {reason}")
        self.source = source
        self.reason = reason
