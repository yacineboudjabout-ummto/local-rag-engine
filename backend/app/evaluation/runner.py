"""Runs one evaluation: retrieval metrics for a strategy, plus answers and faithfulness when an
LLM is available."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from app.core.errors import AppError
from app.core.model_registry import ModelProvider
from app.evaluation.corpus import CorpusBuilder, EvaluationCorpus, LabeledQuestion
from app.evaluation.dataset import LoadedDataset
from app.evaluation.faithfulness import (
    MIN_JUDGE_ACCURACY,
    Control,
    judge_faithfulness,
)
from app.evaluation.metrics import mean
from app.evaluation.scoring import average, average_by_category, ranking_depth, score_ranking
from app.evaluation.statistics import summarize_latency
from app.generation.context import BuiltPrompt
from app.generation.providers.base import LLMProvider
from app.generation.providers.factory import ProviderFactory, options_from
from app.generation.service import generate, prompt_for
from app.ingestion.chunking import split_sentences
from app.models.chat import DoneEvent
from app.models.retrieval import RetrievalParams, SearchResponse, Strategy
from app.models.settings import RuntimeSettings

logger = logging.getLogger(__name__)
Progress = Callable[[float, str], None]


class EvaluationRunner:
    def __init__(
        self, corpora: CorpusBuilder, models: ModelProvider, provider_factory: ProviderFactory
    ) -> None:
        self._corpora = corpora
        self._models = models
        self._provider_factory = provider_factory

    async def run(
        self,
        loaded: LoadedDataset,
        settings: RuntimeSettings,
        strategy: Strategy,
        progress: Progress,
    ) -> dict[str, Any]:
        progress(0.01, "Indexing the dataset")
        corpus = await asyncio.to_thread(self._corpora.build, loaded, settings)
        params = RetrievalParams(**settings.retrieval.model_dump(exclude={"strategy"}))
        k_values = settings.evaluation.k_values
        depth = ranking_depth(k_values, params.final_top_k)
        deep = params.model_copy(
            update={
                "final_top_k": depth,
                "rerank_candidates": max(params.rerank_candidates, depth),
            }
        )

        responses: list[SearchResponse] = []
        rows: list[dict[str, float]] = []
        await asyncio.to_thread(self._search, corpus, corpus.questions[0], strategy, deep, settings)
        for number, labeled in enumerate(corpus.questions, start=1):
            response = await asyncio.to_thread(
                self._search, corpus, labeled, strategy, deep, settings
            )
            ranking = [hit.chunk_id for hit in response.hits]
            responses.append(response)
            rows.append(score_ranking(ranking, labeled, k_values, params.final_top_k))
            progress(0.1 + 0.4 * number / len(corpus.questions), "Measuring retrieval")

        generation, answers = await self._evaluate_answers(
            corpus, responses, params.final_top_k, settings, progress
        )
        stages = sorted({stage for response in responses for stage in response.timings_ms})
        latency: dict[str, Any] = {
            stage: summarize_latency([r.timings_ms.get(stage, 0.0) for r in responses])
            for stage in stages
        }
        latency["retrieval_total"] = summarize_latency([r.total_ms for r in responses])
        for name in ("generation", "response_total"):
            if samples := generation.pop(f"{name}_samples", None):
                latency[name] = summarize_latency(samples)

        return {
            "strategy": strategy.value,
            "metrics": average(rows),
            "by_category": average_by_category(corpus.questions, rows),
            "latency_ms": latency,
            "generation": generation,
            "corpus": {
                "documents": corpus.document_count,
                "chunks": corpus.chunk_count,
                "questions": len(corpus.questions),
            },
            "context_k": params.final_top_k,
            "questions": [
                {
                    "id": labeled.question.id,
                    "question": labeled.question.question,
                    "category": labeled.question.category,
                    "expected_answer": labeled.question.expected_answer,
                    "relevant_chunks": sorted(labeled.relevant),
                    "retrieved_chunks": [hit.chunk_id for hit in response.hits],
                    "metrics": row,
                    "retrieval_ms": response.total_ms,
                    **answers.get(labeled.question.id, {}),
                }
                for labeled, response, row in zip(corpus.questions, responses, rows, strict=True)
            ],
        }

    @staticmethod
    def _search(
        corpus: EvaluationCorpus,
        labeled: LabeledQuestion,
        strategy: Strategy,
        params: RetrievalParams,
        settings: RuntimeSettings,
    ) -> SearchResponse:
        return corpus.engine.search(
            labeled.question.question,
            strategy,
            params,
            reranker_model=settings.reranker.model,
            rerank_batch_size=settings.reranker.batch_size,
            use_cache=False,
        )

    async def _evaluate_answers(
        self,
        corpus: EvaluationCorpus,
        responses: list[SearchResponse],
        context_k: int,
        settings: RuntimeSettings,
        progress: Progress,
    ) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
        def unavailable(reason: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
            return {"status": "unavailable", "reason": reason, "faithfulness": None}, {}

        limit = min(settings.evaluation.max_generated_answers, len(corpus.questions))
        if not settings.evaluation.faithfulness_enabled or limit == 0:
            return unavailable("Answer evaluation is turned off in Settings.")
        try:
            provider = self._provider_factory()
        except AppError:
            return unavailable("No LLM is configured, so no answers were generated or judged.")
        status = await provider.check()
        if not status.reachable:
            return unavailable(status.message or "The LLM server is not reachable.")

        judge = self._provider_factory()
        judge.model = settings.evaluation.judge_model or provider.model
        # Spread the sample over the whole dataset instead of taking its first questions.
        chosen = [round(i * len(corpus.questions) / limit) for i in range(limit)]
        answers: dict[str, dict[str, Any]] = {}
        for number, position in enumerate(chosen, start=1):
            labeled, response = corpus.questions[position], responses[position]
            progress(0.5 + 0.48 * (number - 1) / limit, f"Judging answer {number} of {limit}")
            try:
                answers[labeled.question.id] = await self._answer_one(
                    provider, judge, corpus, position, response, context_k, settings
                )
            except AppError as error:
                logger.warning("Answer for %s failed: %s", labeled.question.id, error.message)
                answers[labeled.question.id] = {"answer_error": error.message}

        completed = [a for a in answers.values() if "answer" in a]
        if not completed:
            first_error = next(iter(answers.values())).get("answer_error")
            return {**unavailable(f"Every answer failed. {first_error}")[0]}, answers
        judged = [a["faithfulness"] for a in completed if a["faithfulness"] is not None]
        controls = sum(a["controls_total"] for a in completed)
        accuracy = sum(a["controls_correct"] for a in completed) / controls if controls else None
        reason = None
        if not judged or accuracy is None:
            reason = "No generated answer could be judged."
        elif accuracy < MIN_JUDGE_ACCURACY:
            reason = (
                f"{judge.model} is not a reliable judge: it got only {accuracy:.0%} of the control "
                "statements right, and guessing gives about 50%. Choose a larger judge model."
            )
            for answer in completed:  # verdicts stay visible, but not as a score
                answer["faithfulness"] = None
        generation: dict[str, Any] = {
            "status": "unavailable" if reason else "measured",
            "reason": reason,
            "faithfulness": None if reason else mean(judged),
            "judge_accuracy": accuracy,
            "control_statements": controls,
            "judged_answers": len(judged),
            "generated_answers": len(completed),
            "failed_answers": len(answers) - len(completed),
            "answers_with_citations": sum(bool(a["cited_sources"]) for a in completed),
            "removed_citations": sum(a["removed_citations"] for a in completed),
            "declined_answers": sum(a["insufficient_context"] for a in completed),
            "model": provider.model,
            "judge_model": judge.model,
            "generation_samples": [a["generation_ms"] for a in completed],
            "response_total_samples": [a["response_ms"] for a in completed],
        }
        return generation, answers

    @staticmethod
    async def _answer_one(
        provider: LLMProvider,
        judge: LLMProvider,
        corpus: EvaluationCorpus,
        position: int,
        response: SearchResponse,
        context_k: int,
        settings: RuntimeSettings,
    ) -> dict[str, Any]:
        labeled = corpus.questions[position]
        prompt = prompt_for(settings.llm, labeled.question.question, response.hits[:context_k])
        done: DoneEvent | None = None
        async for event in generate(provider, settings.llm, prompt):
            if isinstance(event, DoneEvent):
                done = event
        assert done is not None
        result: dict[str, Any] = {
            "answer": done.answer,
            "cited_sources": done.cited_sources,
            "removed_citations": done.removed_citations,
            "insufficient_context": done.insufficient_context,
            "generation_ms": done.generation_ms,
            "response_ms": response.total_ms + done.generation_ms,
            "faithfulness": None,
            "controls_correct": 0,
            "controls_total": 0,
        }
        if done.insufficient_context:
            result["judge_problem"] = "The model declined to answer, so there is nothing to judge."
            return result
        judgement = await judge_faithfulness(
            judge,
            done.answer,
            prompt.context,
            pick_controls(corpus, position, prompt),
            options_from(settings.llm),
        )
        result["controls_correct"] = judgement.controls_correct
        result["controls_total"] = judgement.controls_total
        result["faithfulness"] = judgement.score
        result["statements"] = list(judgement.statements)
        if judgement.problem:
            result["judge_problem"] = judgement.problem
        return result


_MIN_CONTROL_WORDS = 7


def pick_controls(corpus: EvaluationCorpus, position: int, prompt: BuiltPrompt) -> list[Control]:
    """One statement the passages contain and one from a document that is not among them."""

    def usable(text: str) -> bool:
        return len(text.split()) >= _MIN_CONTROL_WORDS and "|" not in text and "\n" not in text

    controls = []
    for source in prompt.sources:
        candidates = split_sentences(source.hit.text)
        sentences = [s for s in candidates if usable(s) and s in prompt.context]
        if sentences:
            controls.append(Control(sentences[-1], supported=True))
            break
    present = {source.hit.filename for source in prompt.sources}
    count = len(corpus.questions)
    for offset in range(1, count):  # deterministic, but different for every question
        for evidence in corpus.questions[(position + offset * 5) % count].question.evidence:
            if evidence.document not in present and usable(evidence.quote):
                controls.append(Control(evidence.quote, supported=False))
                return controls
    return controls
