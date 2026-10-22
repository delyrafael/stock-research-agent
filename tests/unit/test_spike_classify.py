"""Offline tests for the pure S1 / preflight decision functions (plan T0, design 2.3.1)."""

from __future__ import annotations

import pytest

from research_agent.agents.spike import (
    AttemptKind,
    AttemptResult,
    Verdict,
    classify_attempt,
    classify_preflight,
    classify_s1a,
    classify_s1b,
    evaluate_s1c,
    poll_usage_delta,
)

OK = AttemptResult(success=True)
TIMEOUT = AttemptResult(timed_out=True)
RATE = AttemptResult(error="rate_limit", http_status=429)
E503 = AttemptResult(error="API Error 503 upstream", http_status=503)
CONN = AttemptResult(error="connection refused")
A401 = AttemptResult(error="authentication_failed", http_status=401)
BILLING = AttemptResult(error="billing_error")
WEIRD = AttemptResult(error="model returned gibberish")


class Seq:
    """Scripted attempt function plus a recording fake sleep."""

    def __init__(self, *results: AttemptResult) -> None:
        self._results = list(results)
        self.calls = 0
        self.sleeps: list[float] = []

    def __call__(self) -> AttemptResult:
        self.calls += 1
        return self._results.pop(0)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


def _nosleep(_: float) -> None:
    return None


def test_classify_attempt_kinds() -> None:
    assert classify_attempt(OK) is AttemptKind.SUCCESS
    assert classify_attempt(BILLING) is AttemptKind.CREDIT
    assert classify_attempt(AttemptResult(error="Insufficient Credits")) is AttemptKind.CREDIT
    assert classify_attempt(AttemptResult(error="Payment Required")) is AttemptKind.CREDIT
    assert classify_attempt(AttemptResult(error="HTTP 402")) is AttemptKind.CREDIT
    assert classify_attempt(AttemptResult(http_status=402)) is AttemptKind.CREDIT
    assert classify_attempt(RATE) is AttemptKind.TRANSIENT
    assert classify_attempt(E503) is AttemptKind.TRANSIENT
    assert classify_attempt(CONN) is AttemptKind.TRANSIENT
    assert classify_attempt(TIMEOUT) is AttemptKind.TIMEOUT
    assert classify_attempt(A401) is AttemptKind.AUTH
    assert classify_attempt(WEIRD) is AttemptKind.OTHER


@pytest.mark.parametrize(
    "result",
    [
        BILLING,
        AttemptResult(error="insufficient credits"),
        AttemptResult(error="Payment Required"),
        AttemptResult(error="402"),
    ],
)
def test_s1a_credit_is_blocked_key_without_retry(result: AttemptResult) -> None:
    seq = Seq(result)
    out = classify_s1a(seq, seq.sleep)
    assert out.verdict is Verdict.BLOCKED_KEY
    assert out.ask_user_choice is False
    assert seq.calls == 1
    assert seq.sleeps == []


@pytest.mark.parametrize("transient", [RATE, E503, CONN])
def test_s1a_transient_all_fail_is_blocked_env(transient: AttemptResult) -> None:
    seq = Seq(transient, transient, transient)
    out = classify_s1a(seq, seq.sleep)
    assert out.verdict is Verdict.BLOCKED_ENV
    assert out.ask_user_choice is False
    assert seq.calls == 3
    assert seq.sleeps == [5, 15]


def test_s1a_transient_then_success_continues() -> None:
    seq = Seq(RATE, OK)
    out = classify_s1a(seq, seq.sleep)
    assert out.verdict is Verdict.PASS
    assert out.ask_user_choice is False
    assert seq.sleeps == [5]


def test_s1a_third_attempt_success_continues() -> None:
    seq = Seq(E503, CONN, OK)
    assert classify_s1a(seq, seq.sleep).verdict is Verdict.PASS
    assert seq.sleeps == [5, 15]


def test_s1a_three_timeouts_after_passing_preflight_is_inconclusive_s1_fail() -> None:
    # plan-qc-3 F-04: SDK silent through OpenRouter is NOT "environment"; escalate.
    seq = Seq(TIMEOUT, TIMEOUT, TIMEOUT)
    out = classify_s1a(seq, seq.sleep)
    assert out.verdict is Verdict.S1_FAIL
    assert out.inconclusive is True
    assert out.ask_user_choice is True
    assert seq.sleeps == [5, 15]


def test_s1a_timeouts_with_key_endpoint_down_is_blocked_env() -> None:
    seq = Seq(TIMEOUT, TIMEOUT, TIMEOUT)
    out = classify_s1a(seq, seq.sleep, key_endpoint_ok=False)
    assert out.verdict is Verdict.BLOCKED_ENV
    assert out.ask_user_choice is False


def test_s1a_mixed_timeout_and_http_error_is_blocked_env() -> None:
    seq = Seq(TIMEOUT, E503, TIMEOUT)
    out = classify_s1a(seq, seq.sleep)
    assert out.verdict is Verdict.BLOCKED_ENV
    assert out.ask_user_choice is False


def test_s1a_401_twice_is_s1_fail() -> None:
    seq = Seq(A401, A401)
    out = classify_s1a(seq, seq.sleep)
    assert out.verdict is Verdict.S1_FAIL
    assert out.inconclusive is False
    assert out.ask_user_choice is True
    assert seq.calls == 2


def test_s1a_401_then_success_continues() -> None:
    seq = Seq(A401, OK)
    out = classify_s1a(seq, seq.sleep)
    assert out.verdict is Verdict.PASS
    assert out.ask_user_choice is False


def test_s1a_other_error_is_s1_fail() -> None:
    seq = Seq(WEIRD)
    out = classify_s1a(seq, seq.sleep)
    assert out.verdict is Verdict.S1_FAIL
    assert out.ask_user_choice is True
    assert seq.calls == 1


def test_s1b_auth_failure_passes() -> None:
    seq = Seq(A401)
    out = classify_s1b(seq, seq.sleep)
    assert out.verdict is Verdict.PASS
    assert out.ask_user_choice is False


def test_s1b_other_non_success_error_passes() -> None:
    assert classify_s1b(Seq(WEIRD), _nosleep).verdict is Verdict.PASS


def test_s1b_success_is_s1_fail() -> None:
    out = classify_s1b(Seq(OK), _nosleep)
    assert out.verdict is Verdict.S1_FAIL
    assert out.ask_user_choice is True


def test_s1b_hang_then_auth_error_passes() -> None:
    seq = Seq(TIMEOUT, A401)
    assert classify_s1b(seq, seq.sleep).verdict is Verdict.PASS
    assert seq.calls == 2


def test_s1b_hang_twice_is_blocked_env() -> None:
    seq = Seq(TIMEOUT, TIMEOUT)
    out = classify_s1b(seq, seq.sleep)
    assert out.verdict is Verdict.BLOCKED_ENV
    assert out.ask_user_choice is False
    assert seq.calls == 2


def test_s1b_5xx_uses_same_retry_rule() -> None:
    seq = Seq(E503, RATE, E503)
    out = classify_s1b(seq, seq.sleep)
    assert out.verdict is Verdict.BLOCKED_ENV
    assert out.ask_user_choice is False
    assert seq.sleeps == [5, 15]


def test_only_s1_fail_asks_the_user() -> None:
    no_ask = [
        classify_s1a(Seq(BILLING), _nosleep),
        classify_s1a(Seq(RATE, RATE, RATE), _nosleep),
        classify_s1a(Seq(OK), _nosleep),
        classify_s1b(Seq(TIMEOUT, TIMEOUT), _nosleep),
        classify_s1b(Seq(A401), _nosleep),
    ]
    assert all(c.ask_user_choice is False for c in no_ask)
    asks = [classify_s1a(Seq(WEIRD), _nosleep), classify_s1b(Seq(OK), _nosleep)]
    assert all(c.ask_user_choice is True for c in asks)


EXPECTED = "anthropic/claude-sonnet-5.5"


def test_s1c_model_slug_match_passes() -> None:
    assert evaluate_s1c(EXPECTED, EXPECTED, 0.0, False) is True


def test_s1c_usage_delta_passes() -> None:
    assert evaluate_s1c("claude-sonnet-5-5", EXPECTED, 0.0001, False) is True


def test_s1c_dashboard_confirmation_passes() -> None:
    assert evaluate_s1c("claude-sonnet-5-5", EXPECTED, 0.0, True) is True


def test_s1c_no_evidence_fails() -> None:
    assert evaluate_s1c("claude-sonnet-5-5", EXPECTED, 0.0, False) is False


def test_poll_usage_delta_stops_early_when_usage_moves() -> None:
    readings = iter([1.0, 1.0, 1.5])
    clock = {"t": 0.0}
    sleeps: list[float] = []

    def sleep(s: float) -> None:
        sleeps.append(s)
        clock["t"] += s

    delta = poll_usage_delta(
        lambda: next(readings), 1.0, sleep, lambda: clock["t"], timeout_s=60, interval_s=5
    )
    assert delta == pytest.approx(0.5)
    assert sleeps == [5, 5]


def test_poll_usage_delta_gives_up_after_timeout() -> None:
    clock = {"t": 0.0}

    def sleep(s: float) -> None:
        clock["t"] += s

    delta = poll_usage_delta(
        lambda: 2.0, 2.0, sleep, lambda: clock["t"], timeout_s=60, interval_s=5
    )
    assert delta == 0.0
    assert 60 <= clock["t"] <= 65


@pytest.mark.parametrize(
    ("status", "body", "network_error", "verdict"),
    [
        (200, {"data": {"usage": 1.25, "limit_remaining": 5.0}}, False, Verdict.PASS),
        (200, {"data": {"usage": 1.25, "limit_remaining": None}}, False, Verdict.PASS),
        (200, {"data": {"usage": 1.25, "limit_remaining": 0}}, False, Verdict.BLOCKED_KEY),
        (200, {"data": {"usage": 1.25, "limit_remaining": -1}}, False, Verdict.BLOCKED_KEY),
        (401, {}, False, Verdict.BLOCKED_KEY),
        (403, {}, False, Verdict.BLOCKED_KEY),
        (402, {}, False, Verdict.BLOCKED_KEY),
        (503, {}, False, Verdict.BLOCKED_ENV),
        (None, None, True, Verdict.BLOCKED_ENV),
    ],
)
def test_classify_preflight(
    status: int | None, body: dict | None, network_error: bool, verdict: Verdict
) -> None:
    out = classify_preflight(status, body, network_error=network_error)
    assert out.verdict is verdict
    assert out.ask_user_choice is False
    if verdict is Verdict.PASS:
        assert out.usage_baseline == 1.25
