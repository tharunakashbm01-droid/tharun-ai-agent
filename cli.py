"""Terminal runner for the autonomous research agent (same DB and reports as the dashboard)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import knowledge  # noqa: E402
from agent.config import load_config  # noqa: E402
from agent.engine import ResearchEngine  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="THARUN AI — run one autonomous research task.")
    parser.add_argument("objective", nargs="?", help="Research objective")
    args = parser.parse_args()
    objective = args.objective or input("Research objective: ")

    config = load_config()
    knowledge.refresh_if_stale(config)
    engine = ResearchEngine(config)
    status, task_id, msg = engine.start(objective)
    print(f"[{status}] {msg}")
    if status == "error":
        return 2

    result = engine.run_task(task_id)
    if result.get("ok"):
        print(f"\nCompleted: {task_id}")
        print(f"Report: {engine.config.reports_dir / f'report_{task_id}.md'}")
        return 0
    print(f"\nNot completed ({result.get('status', 'failed')}): {result.get('error', '')}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
