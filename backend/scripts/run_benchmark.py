"""Compare all retrieval strategies: ``python scripts/run_benchmark.py --help``."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from _run import execute
from app.benchmarking.export import STRATEGY_LABELS, write_exports
from app.core.config import AppConfig
from app.models.runs import DEFAULT_DATASET, RunDetail

ROWS = {
    "Recall@1": "recall@1",
    "Recall@3": "recall@3",
    "Recall@5": "recall@5",
    "Recall@10": "recall@10",
    "MRR@10": "mrr",
    "NDCG@10": "ndcg@10",
}


def table(run: RunDetail) -> str:
    assert run.result is not None
    strategies = run.result["strategies"]
    lines = [
        "| Metric | " + " | ".join(STRATEGY_LABELS[name] for name in strategies) + " |",
        "|---" * (len(strategies) + 1) + "|",
    ]
    for label, metric in ROWS.items():
        values = [data["metrics"][metric] for data in strategies.values()]
        best = max(values)
        cells = [f"**{v:.3f}**" if v == best else f"{v:.3f}" for v in values]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    for label, scope in (("retrieval", "retrieval"), ("total", "total")):
        cells = [f"{data['latency_ms'][scope]['mean']:.1f} ms" for data in strategies.values()]
        lines.append(f"| Average {label} latency | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default=DEFAULT_DATASET)
    parser.add_argument("--repeats", type=int, help="passes over all questions (default: settings)")
    parser.add_argument("--output", type=Path, help="also write the exports to this directory")
    options = parser.parse_args()
    if options.repeats is not None and not 1 <= options.repeats <= 50:
        parser.error("--repeats must be between 1 and 50")

    run = asyncio.run(
        execute("benchmark", lambda c: c.runs.start_benchmark(options.dataset, options.repeats))
    )
    print(table(run))
    print(f"\nExports: {AppConfig().benchmarks_dir / run.id}")
    if options.output:
        write_exports(options.output, run.model_dump(mode="json"))
        print(f"Copied to {options.output}")


if __name__ == "__main__":
    main()
