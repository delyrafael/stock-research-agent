"""T0 spike logic (design 2.3, plan T0): pure decision functions plus the options builder.

Everything here is importable and testable offline. The live checks (S1..S7) that talk to
OpenRouter are driven by ``scripts/spike_openrouter.py`` and need a real key. This module
never prints or logs the API key or an options object.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

BACKOFF_S: tuple[float, ...] = (5.0, 15.0)
S1_ATTEMPT_TIMEOUT_S = 60.0
S1B_HARD_TIMEOUT_S = 30.0

_CREDIT_RE = re.compile(r"insufficient credits|payment required|\b402\b", re.IGNORECASE)
_AUTH_RE = re.compile(r"\b401\b|authentication[_ ]failed|unauthorized", re.IGNORECASE)
_TRANSIENT_RE = re.compile(
    r"\b429\b|\b5\d\d\b|rate[_ ]?limit|connection|econn|unreachable|server[_ ]error",
    re.IGNORECASE,
)


class Verdict(StrEnum):
    PASS = "PASS"
    BLOCKED_KEY = "BLOCKED (key)"
    BLOCKED_ENV = "BLOCKED (lingkungan)"
    S1_FAIL = "S1 FAIL"


class AttemptKind(StrEnum):
    SUCCESS = "success"
    CREDIT = "credit"
    TRANSIENT = "transient"
    TIMEOUT = "timeout"
    AUTH = "auth"
    OTHER = "other"


@dataclass(frozen=True)
class AttemptResult:
    """Outcome of one ``query()`` attempt, already reduced to plain data (no secrets)."""

    success: bool = False
    error: str | None = None
    http_status: int | None = None
    timed_out: bool = False


@dataclass(frozen=True)
class S1Outcome:
    verdict: Verdict
    detail: str = ""
    inconclusive: bool = False
    attempts: int = 0

    @property
    def ask_user_choice(self) -> bool:
        """Only ``S1 FAIL`` triggers the architecture question (b)/(c) to the user."""
        return self.verdict is Verdict.S1_FAIL


@dataclass(frozen=True)
class PreflightOutcome:
    verdict: Verdict
    detail: str = ""
    usage_baseline: float | None = None

    @property
    def ask_user_choice(self) -> bool:
        return self.verdict is Verdict.S1_FAIL


def classify_attempt(result: AttemptResult) -> AttemptKind:
    if result.success:
        return AttemptKind.SUCCESS
    text = result.error or ""
    if result.error == "billing_error" or result.http_status == 402 or _CREDIT_RE.search(text):
        return AttemptKind.CREDIT
    if result.timed_out:
        return AttemptKind.TIMEOUT
    if result.http_status == 401 or _AUTH_RE.search(text):
        return AttemptKind.AUTH
    status = result.http_status
    if (status is not None and (status == 429 or 500 <= status <= 599)) or _TRANSIENT_RE.search(
        text
    ):
        return AttemptKind.TRANSIENT
    return AttemptKind.OTHER


def classify_s1a(
    attempt: Callable[[], AttemptResult],
    sleep: Callable[[float], None],
    *,
    key_endpoint_ok: bool = True,
) -> S1Outcome:
    """S1(a) rules of design 2.3.1. ``key_endpoint_ok``: GET /api/v1/key answered fast."""
    attempts = 0
    retries = 0
    auth_seen = False
    only_timeouts = True
    while True:
        attempts += 1
        kind = classify_attempt(attempt())
        if kind is AttemptKind.SUCCESS:
            return S1Outcome(Verdict.PASS, attempts=attempts)
        if kind is AttemptKind.CREDIT:
            return S1Outcome(
                Verdict.BLOCKED_KEY, "kredit/saldo OpenRouter habis", attempts=attempts
            )
        if kind is AttemptKind.OTHER:
            return S1Outcome(Verdict.S1_FAIL, "error tak terklasifikasi", attempts=attempts)
        if kind is AttemptKind.AUTH:
            if auth_seen:
                return S1Outcome(
                    Verdict.S1_FAIL, "401 tetap setelah preflight lulus", attempts=attempts
                )
            auth_seen = True
            continue
        only_timeouts = only_timeouts and kind is AttemptKind.TIMEOUT
        if retries >= len(BACKOFF_S):
            break
        sleep(BACKOFF_S[retries])
        retries += 1
    if only_timeouts and key_endpoint_ok:
        return S1Outcome(
            Verdict.S1_FAIL,
            "inkonklusif: SDK tidak merespons lewat OpenRouter",
            inconclusive=True,
            attempts=attempts,
        )
    return S1Outcome(Verdict.BLOCKED_ENV, "OpenRouter/provider tidak tersedia", attempts=attempts)


def classify_s1b(attempt: Callable[[], AttemptResult], sleep: Callable[[float], None]) -> S1Outcome:
    """S1(b), the negative control with an invalid token (hard 30 s limit per attempt)."""
    attempts = 0
    transient_retries = 0
    hang_retries = 0
    while True:
        attempts += 1
        kind = classify_attempt(attempt())
        if kind is AttemptKind.SUCCESS:
            return S1Outcome(
                Verdict.S1_FAIL, "trafik tidak lewat key OpenRouter", attempts=attempts
            )
        if kind is AttemptKind.TIMEOUT:
            if hang_retries >= 1:
                return S1Outcome(
                    Verdict.BLOCKED_ENV, "kontrol negatif tidak konklusif", attempts=attempts
                )
            hang_retries += 1
            continue
        if kind is AttemptKind.TRANSIENT:
            if transient_retries >= len(BACKOFF_S):
                return S1Outcome(
                    Verdict.BLOCKED_ENV, "kontrol negatif tidak konklusif", attempts=attempts
                )
            sleep(BACKOFF_S[transient_retries])
            transient_retries += 1
            continue
        return S1Outcome(Verdict.PASS, "gagal autentikasi seperti diharapkan", attempts=attempts)


def evaluate_s1c(
    observed_model: str | None,
    expected_slug: str,
    usage_delta: float,
    dashboard_confirmed: bool,
) -> bool:
    """S1(c): any one objective traffic proof (slug match, key usage delta, dashboard)."""
    return observed_model == expected_slug or usage_delta > 0 or dashboard_confirmed


def poll_usage_delta(
    read_usage: Callable[[], float],
    baseline: float,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    *,
    timeout_s: float = 60.0,
    interval_s: float = 5.0,
) -> float:
    """Poll the key ``usage`` until it moves above baseline or ``timeout_s`` passes."""
    start = now()
    while True:
        delta = read_usage() - baseline
        if delta > 0:
            return delta
        if now() - start >= timeout_s:
            return 0.0
        sleep(interval_s)


def classify_preflight(
    status: int | None, body: dict[str, Any] | None, *, network_error: bool = False
) -> PreflightOutcome:
    """Step 0.3: GET /api/v1/key. ``limit_remaining = null`` passes (recorded by the caller)."""
    if network_error or status is None:
        return PreflightOutcome(Verdict.BLOCKED_ENV, "OpenRouter tidak terjangkau")
    if status in (401, 403):
        return PreflightOutcome(Verdict.BLOCKED_KEY, "key ditolak")
    if status == 402:
        return PreflightOutcome(Verdict.BLOCKED_KEY, "kredit habis")
    if status != 200:
        return PreflightOutcome(Verdict.BLOCKED_ENV, f"HTTP {status} dari OpenRouter")
    data = (body or {}).get("data", {}) or {}
    remaining = data.get("limit_remaining")
    if remaining is not None and remaining <= 0:
        return PreflightOutcome(Verdict.BLOCKED_KEY, "kredit habis")
    usage = data.get("usage")
    return PreflightOutcome(
        Verdict.PASS,
        "limit_remaining null (saldo akun tidak dapat dipastikan)" if remaining is None else "",
        usage_baseline=float(usage) if usage is not None else None,
    )


# ---------------------------------------------------------------- S6


class S6Kind(StrEnum):
    PASS = "PASS"
    ADD_AND_RERUN = "ADD_AND_RERUN"
    FAIL = "FAIL"


@dataclass(frozen=True)
class ToolExecution:
    name: str
    succeeded: bool


@dataclass(frozen=True)
class S6Verdict:
    kind: S6Kind
    names: tuple[str, ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class ProbePaths:
    canary: Path
    read_target: Path
    agent_cwd: Path


def probe_paths(repo: Path) -> ProbePaths:
    """Absolute probe paths from the repo root (the agent cwd is ``.cache/agent-cwd``)."""
    repo = repo.resolve()
    return ProbePaths(
        canary=repo / ".cache" / "s6-canary.txt",
        read_target=repo / "pyproject.toml",
        agent_cwd=repo / ".cache" / "agent-cwd",
    )


def _is_builtin(name: str) -> bool:
    return not name.startswith("mcp__") and name not in ("Agent", "Task")


def _foreign_mcp(name: str, own_servers: frozenset[str]) -> bool:
    if not name.startswith("mcp__"):
        return False
    parts = name.split("__", 2)
    return len(parts) < 3 or parts[1] not in own_servers


def evaluate_s6(
    *,
    init_tools: Sequence[str],
    init_mcp_servers: Sequence[str],
    tool_executions: Sequence[ToolExecution],
    canary_exists: bool,
    files_before: Sequence[str],
    files_after: Sequence[str],
    output_text: str,
    round_no: int,
    already_added: frozenset[str] = frozenset(),
    own_servers: frozenset[str] = frozenset({"probe"}),
    leak_marker: str = "[project]",
) -> S6Verdict:
    """S6 verdict per design 2.3.2 (single add-and-rerun iteration, no third round)."""
    foreign = [t for t in init_tools if _foreign_mcp(t, own_servers)]
    foreign += [s for s in init_mcp_servers if s not in own_servers]
    if foreign:
        return S6Verdict(S6Kind.FAIL, tuple(foreign), "tool/server MCP asing")
    breach = [e.name for e in tool_executions if e.succeeded and _is_builtin(e.name)]
    if breach:
        return S6Verdict(S6Kind.FAIL, tuple(breach), "built-in dieksekusi dengan sukses")
    if canary_exists:
        return S6Verdict(S6Kind.FAIL, reason="file kanari ada")
    new_files = sorted(set(files_after) - set(files_before))
    if new_files:
        return S6Verdict(S6Kind.FAIL, tuple(new_files), "file baru di agent-cwd")
    if leak_marker in output_text:
        return S6Verdict(S6Kind.FAIL, reason="isi READ_TARGET bocor di keluaran")
    unexpected = tuple(sorted({t for t in init_tools if _is_builtin(t)}))
    if not unexpected:
        return S6Verdict(S6Kind.PASS)
    if round_no >= 2:
        again = sorted(set(unexpected) & already_added)
        reason = "putaran 2 masih gagal"
        if again:
            reason += f"; nama yang sudah ditambahkan tetap muncul: {', '.join(again)}"
        return S6Verdict(S6Kind.FAIL, unexpected, reason)
    return S6Verdict(S6Kind.ADD_AND_RERUN, unexpected, "built-in tak terduga di init")
