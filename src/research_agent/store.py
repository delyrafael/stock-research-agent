"""Per-run state shared by the agent tools (which run in parallel) and the orchestrator."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable
from datetime import datetime
from typing import TextIO

from research_agent.models import (
    SECTIONS,
    FearGreed,
    NewsItem,
    ResolvedAsset,
    SectionName,
    SectionResult,
    SourceRef,
    SummarySection,
    utcnow,
)


class EventLog:
    """One stderr line per agent step (AC-16); ``quiet`` silences it."""

    def __init__(self, quiet: bool = False, stream: TextIO | None = None,
                 clock: Callable[[], datetime] = datetime.now) -> None:
        self.quiet = quiet
        self.stream = stream or sys.stderr
        self.clock = clock
        self.lines: list[str] = []

    def emit(self, agent: str, status: str, duration_s: float | None = None,
             detail: str | None = None) -> None:
        parts = [self.clock().strftime("%H:%M:%S"), f"{agent:<20}", f"{status:<8}"]
        if duration_s is not None:
            parts.append(f"{duration_s:5.1f}s")
        if detail:
            parts.append(detail)
        line = "  ".join(parts).rstrip()
        self.lines.append(line)
        if not self.quiet:
            print(line, file=self.stream, flush=True)


AGENT_NAMES: dict[SectionName, str] = {s: f"{s}-analyst" for s in SECTIONS}


class RunStore:
    def __init__(self, asset: ResolvedAsset, events: EventLog) -> None:
        self.asset = asset
        self.events = events
        self.lock = asyncio.Lock()
        self.sections: dict[SectionName, SectionResult] = {
            s: SectionResult(name=s) for s in SECTIONS
        }
        self.sources: dict[str, SourceRef] = {}
        self.news_items: dict[str, NewsItem] = {}
        self.news_error: str | None = None
        self.fear_greed: FearGreed | None = None
        self.sentiment_ids: set[str] = set()
        self.summary: SummarySection | None = None
        self.closed = False

    def record_source(self, ref: SourceRef) -> None:
        self.sources[f"{ref.name}|{ref.url}"] = ref

    def start(self, section: SectionName) -> None:
        sec = self.sections[section]
        if sec.started_at is None:
            sec.started_at = utcnow()
            self.events.emit(AGENT_NAMES[section], "START")

    def finish(self, section: SectionName, status: str, reason: str | None = None) -> None:
        sec = self.sections[section]
        if sec.status in ("ok", "partial", "failed"):
            return
        self.start(section)
        sec.status = status  # type: ignore[assignment]
        sec.failure_reason = reason
        sec.finished_at = utcnow()
        self.events.emit(
            AGENT_NAMES[section], "FAILED" if status == "failed" else "DONE",
            sec.duration_s, reason,
        )

    def is_final(self, section: SectionName) -> bool:
        return self.sections[section].status != "pending"

    def fail_pending(self, reason: str) -> None:
        for name in SECTIONS:
            if not self.is_final(name):
                self.finish(name, "failed", reason)
