"""Evaluate one strategy, with answers and faithfulness if an LLM is configured."""

from __future__ import annotations

import argparse
import asyncio

from _run import execute
from app.models.retrieval import Strategy
from app.models.runs import DEFAULT_DATASET


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default=DEFAULT_DATASET)
    parser.add_argument("--strategy", type=Strategy, choices=list(Strategy))
    options = parser.parse_args()

    run = asyncio.run(
        execute("evaluation", lambda c: c.runs.start_evaluation(options.dataset, options.strategy))
    )
    assert run.result is not None
    print(f"Strategy: {run.result['strategy']}")
    for name, value in run.result["metrics"].items():
        print(f"  {name:<20}{value:.3f}")
    print("Latency (ms, mean / p95)")
    for name, values in run.result["latency_ms"].items():
        print(f"  {name:<20}{values['mean']:.1f} / {values['p95']:.1f}")
    generation = run.result["generation"]
    if generation["faithfulness"] is None:
        print(f"Faithfulness: unavailable. {generation['reason']}")
    else:
        print(
            f"Faithfulness: {generation['faithfulness']:.3f} "
            f"({generation['judged_answers']} answers, judged by {generation['judge_model']})"
        )


if __name__ == "__main__":
    main()
