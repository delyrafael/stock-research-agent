"""Entry point for both ``research-agent`` and ``python -m research_agent``."""

from __future__ import annotations

import sys


def main() -> None:
    from research_agent.cli import run

    sys.exit(run(sys.argv[1:]))


if __name__ == "__main__":
    main()
