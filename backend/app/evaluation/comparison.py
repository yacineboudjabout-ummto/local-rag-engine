"""What changed between two runs on the same questions."""

from __future__ import annotations

from typing import Any

from app.core.errors import ConflictError
from app.evaluation.statistics import paired_bootstrap
from app.models.retrieval import Strategy
from app.models.runs import MetricChange, QuestionChange, RunComparison, RunDetail

_MISSED = 1000  # sorts a passage that was not found behind every rank


def compare_runs(
    before: RunDetail, after: RunDetail, strategy: Strategy | None = None
) -> RunComparison:
    old, new = _questions(before, strategy), _questions(after, strategy)
    common = [key for key in old if key in new]
    if not common:
        raise ConflictError("These runs have no question in common, so they cannot be compared.")
    names = [
        name
        for name in old[common[0]]["metrics"]
        if all(name in new[key]["metrics"] and name in old[key]["metrics"] for key in common)
    ]
    metrics = {}
    for name in names:
        first = [old[key]["metrics"][name] for key in common]
        second = [new[key]["metrics"][name] for key in common]
        metrics[name] = MetricChange(
            before=sum(first) / len(first),
            after=sum(second) / len(second),
            **paired_bootstrap(second, first),
        )
    changes = [
        QuestionChange(
            id=key[0],
            question=key[1],
            category=new[key]["category"],
            before_rank=_first_right(old[key]),
            after_rank=_first_right(new[key]),
        )
        for key in common
        if _first_right(old[key]) != _first_right(new[key])
    ]
    changes.sort(key=lambda c: -abs(1 / (c.before_rank or _MISSED) - 1 / (c.after_rank or _MISSED)))
    return RunComparison(
        questions=len(common),
        metrics=metrics,
        changes=changes,
        settings_changed=_differences(before.config, after.config),
    )


def _questions(run: RunDetail, strategy: Strategy | None) -> dict[tuple[str, str], dict[str, Any]]:
    """By id and wording: an edited question is a different question."""
    if run.result is None:
        raise ConflictError("Only completed runs can be compared.")
    found = {}
    for question in run.result["questions"]:
        entry = question
        if "strategies" in question:
            chosen = (strategy or Strategy.HYBRID_RERANK).value
            entry = {**question, **question["strategies"][chosen]}
        found[(question["id"], question["question"])] = entry
    return found


def _first_right(question: dict[str, Any]) -> int | None:
    relevant = set(question["relevant_chunks"])
    retrieved = question["retrieved_chunks"]
    return next((rank for rank, chunk in enumerate(retrieved, 1) if chunk in relevant), None)


def _differences(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[Any]]:
    old, new = _flat(before), _flat(after)
    return {
        name: [old.get(name), new.get(name)]
        for name in sorted(old.keys() | new.keys())
        # What is kept about conversations has no influence on a run.
        if old.get(name) != new.get(name) and not name.startswith("privacy.")
    }


def _flat(config: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for name, value in config.items():
        path = f"{prefix}{name}"
        if isinstance(value, dict):
            flat.update(_flat(value, f"{path}."))
        else:
            flat[path.removeprefix("settings.")] = value
    return flat
