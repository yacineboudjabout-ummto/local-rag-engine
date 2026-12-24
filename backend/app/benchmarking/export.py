"""Writes benchmark results as JSON, CSV and charts."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

STRATEGY_LABELS = {
    "dense": "Dense",
    "bm25": "BM25",
    "hybrid": "Hybrid",
    "hybrid_rerank": "Hybrid + reranking",
}
_COLORS = {"dense": "#257de0", "bm25": "#f47230", "hybrid": "#00b894", "hybrid_rerank": "#f2a600"}
_QUALITY = ("recall@1", "recall@3", "recall@5", "recall@10", "mrr", "ndcg@10")


def summary_csv(result: dict[str, Any]) -> str:
    """One row per metric, one column per strategy."""
    strategies = result["strategies"]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["metric", *strategies])
    first = next(iter(strategies.values()))
    for metric in first["metrics"]:
        writer.writerow([metric, *(f"{s['metrics'][metric]:.6f}" for s in strategies.values())])
    for scope in ("retrieval", "total"):
        for statistic in ("mean", "p50", "p95"):
            writer.writerow(
                [
                    f"{scope}_latency_{statistic}_ms",
                    *(f"{s['latency_ms'][scope][statistic]:.4f}" for s in strategies.values()),
                ]
            )
    return buffer.getvalue()


def questions_csv(result: dict[str, Any]) -> str:
    """One row per question and strategy, for error analysis."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    names = list(result["questions"][0]["strategies"]["dense"]["metrics"])
    writer.writerow(["question_id", "category", "question", "strategy", *names])
    for question in result["questions"]:
        for strategy, outcome in question["strategies"].items():
            writer.writerow(
                [
                    question["id"],
                    question["category"],
                    question["question"],
                    strategy,
                    *(f"{outcome['metrics'][name]:.6f}" for name in names),
                ]
            )
    return buffer.getvalue()


def write_exports(directory: Path, payload: dict[str, Any]) -> list[Path]:
    """``payload`` is the complete run, including its id and dates."""
    directory.mkdir(parents=True, exist_ok=True)
    result = payload["result"]
    files = {
        "results.json": json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        "summary.csv": summary_csv(result),
        "questions.csv": questions_csv(result),
    }
    for name, content in files.items():
        (directory / name).write_text(content, encoding="utf-8")
    return [directory / name for name in files] + write_charts(directory, result)


def write_charts(directory: Path, result: dict[str, Any]) -> list[Path]:
    """Static charts for reports. Returns nothing when matplotlib is not installed."""
    try:
        import matplotlib
    except ImportError:
        return []
    matplotlib.use("Agg")
    from matplotlib.figure import Figure

    strategies = result["strategies"]
    ink, muted, grid = "#191919", "#666666", "#e7e7e7"

    quality = Figure(figsize=(9.5, 4.4), layout="constrained")
    axes = quality.subplots()
    width = 0.19
    for offset, name in enumerate(strategies):
        values = [strategies[name]["metrics"][metric] for metric in _QUALITY]
        positions = [i + (offset - 1.5) * (width + 0.015) for i in range(len(_QUALITY))]
        bars = axes.bar(positions, values, width, color=_COLORS[name], label=STRATEGY_LABELS[name])
        axes.bar_label(bars, [f"{v:.2f}" for v in values], fontsize=6.5, color=muted, padding=2)
    axes.set_xticks(
        range(len(_QUALITY)),
        ["Recall@1", "Recall@3", "Recall@5", "Recall@10", "MRR@10", "NDCG@10"],
    )
    axes.set_ylim(0, 1.05)
    axes.set_title("Ranking quality by strategy", loc="left", color=ink, fontsize=12)
    axes.legend(frameon=False, ncols=4, loc="upper center", bbox_to_anchor=(0.5, -0.08), fontsize=9)

    latency = Figure(figsize=(9.5, 2.8), layout="constrained")
    bars_axes = latency.subplots()
    names = list(strategies)[::-1]
    values = [strategies[name]["latency_ms"]["total"]["mean"] for name in names]
    bars = bars_axes.barh(
        [STRATEGY_LABELS[n] for n in names], values, 0.5, color=[_COLORS[n] for n in names]
    )
    bars_axes.bar_label(bars, [f"{v:.1f} ms" for v in values], color=muted, padding=4, fontsize=9)
    bars_axes.set_title("Mean total latency per query", loc="left", color=ink, fontsize=12)
    bars_axes.margins(x=0.12)

    paths = []
    figures: tuple[tuple[Any, Any, Any, str], ...] = (
        (quality, axes, "y", "quality.png"),
        (latency, bars_axes, "x", "latency.png"),
    )
    for figure, axis, orientation, name in figures:
        axis.spines[["top", "right"]].set_visible(False)
        axis.spines[["left", "bottom"]].set_color("#c2c2c2")
        axis.grid(axis=orientation, color=grid, linewidth=0.8)
        axis.set_axisbelow(True)
        axis.tick_params(colors=muted, length=0)
        figure.savefig(directory / name, dpi=160, facecolor="white")
        paths.append(directory / name)
    return paths
