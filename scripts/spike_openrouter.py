"""Thin wrapper for the T0 spike (plan T0). Run from the repo root:

    uv run python scripts/spike_openrouter.py --check 0

Only the prerequisite checks 0.1-0.4 are implemented so far. The live checks S1..S7 need a
real OPENROUTER_API_KEY and are added once the key is available; this script refuses to
report them as passed until they have actually run. It never prints the key.
"""

from __future__ import annotations

import argparse
import importlib
import os
import shutil
import sys
from pathlib import Path

import httpx
from dotenv import dotenv_values

from research_agent.agents.spike import Verdict, classify_preflight

KEY_URL = "https://openrouter.ai/api/v1/key"


def load_key() -> str | None:
    """Env first, then an explicit ``Path.cwd() / '.env'`` (never ``load_dotenv()``)."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        key = dotenv_values(Path.cwd() / ".env").get("OPENROUTER_API_KEY")
    return key or None


def check_0() -> int:
    rows: list[tuple[str, str, str]] = []

    def done(step: str, status: str, detail: str = "") -> int:
        rows.append((step, status, detail))
        for r in rows:
            print(f"{r[0]:<6}{r[1]:<22}{r[2]}")
        return 0 if status == "PASS" else 1

    ok_py = sys.version_info >= (3, 11)
    # `uv run` exports UV (path of the running uv); otherwise fall back to PATH.
    uv_ok = bool(os.environ.get("UV")) or shutil.which("uv") is not None
    if not (ok_py and uv_ok):
        return done("0.1", Verdict.BLOCKED_ENV.value, "python >= 3.11 dan uv wajib ada")
    rows.append(("0.1", "PASS", f"python {sys.version.split()[0]}, uv ada"))

    key = load_key()
    if key is None:
        return done("0.2", Verdict.BLOCKED_KEY.value, "OPENROUTER_API_KEY tidak ada")
    rows.append(("0.2", "PASS", "key terbaca (nilai tidak dicetak)"))

    try:
        resp = httpx.get(KEY_URL, headers={"Authorization": f"Bearer {key}"}, timeout=10)
        pre = classify_preflight(resp.status_code, resp.json() if resp.content else {})
    except (httpx.HTTPError, ValueError):
        pre = classify_preflight(None, None, network_error=True)
    if pre.verdict is not Verdict.PASS:
        return done("0.3", pre.verdict.value, pre.detail)
    rows.append(("0.3", "PASS", f"baseline usage={pre.usage_baseline}; {pre.detail}".strip("; ")))

    try:
        importlib.import_module("claude_agent_sdk")
    except ImportError as exc:
        return done("0.4", Verdict.BLOCKED_ENV.value, f"import SDK gagal: {exc}")
    return done("0.4", "PASS", "SDK terimpor (binary diuji saat S1(a))")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", default="0", help="0 (prerequisites); S1..S7 not yet implemented"
    )
    args = parser.parse_args()
    if args.check != "0":
        print(
            f"check {args.check}: belum diimplementasikan (butuh key asli), tidak dilaporkan lulus"
        )
        return 2
    return check_0()


if __name__ == "__main__":
    sys.exit(main())
