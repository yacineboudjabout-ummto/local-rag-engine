"""Prompt building, citation checking, faithfulness parsing and LLM providers."""

import json

import httpx
import pytest

from app.core.errors import LLMError
from app.evaluation.faithfulness import (
    Control,
    judge_faithfulness,
    parse_verdicts,
    split_statements,
)
from app.generation.citations import CitationFilter
from app.generation.context import (
    INSUFFICIENT_ANSWER,
    Source,
    build_prompt,
    estimate_tokens,
    is_answerable,
    is_refusal,
)
from app.generation.providers.base import GenerationOptions
from app.generation.providers.ollama import OllamaProvider
from app.generation.providers.openai_compatible import OpenAICompatibleProvider
from app.models.chat import ChatTurn
from app.models.retrieval import HitScores, SearchHit
from tests.conftest import FakeLLM


def hit(rank: int, text: str = "Some passage.", page: int | None = None) -> SearchHit:
    return SearchHit(
        rank=rank,
        score=1.0,
        chunk_id=f"c{rank}",
        document_id="d",
        filename="file.pdf",
        page_number=page,
        section=None,
        chunk_index=rank,
        text=text,
        scores=HitScores(),
    )


SOURCES = [Source(1, hit(1, page=4)), Source(2, hit(2)), Source(3, hit(3, page=12))]


def run_filter(text: str, size: int) -> tuple[str, CitationFilter]:
    citations = CitationFilter(SOURCES)
    output = "".join(citations.feed(text[i : i + size]) for i in range(0, len(text), size))
    return output + citations.finish(), citations


# --------------------------------------------------------------- citations


@pytest.mark.parametrize("size", [1, 2, 5, 1000])
@pytest.mark.parametrize(
    ("text", "expected", "cited", "removed"),
    [
        ("Yes [Source 1, Page 4].", "Yes [Source 1, Page 4].", [1], 0),
        ("Wrong page [Source 1, Page 99].", "Wrong page [Source 1, Page 4].", [1], 0),
        ("Invented page [Source 2, Page 7].", "Invented page [Source 2].", [2], 0),
        ("Invented source [Source 9, Page 1].", "Invented source.", [], 1),
        ("Many [Sources 1, 3].", "Many [Source 1, Page 4][Source 3, Page 12].", [1, 3], 0),
        ("Half [Source 1; Source 8].", "Half [Source 1, Page 4].", [1], 1),
        ("Short [2].", "Short [Source 2].", [2], 0),
        ("Code values[2] and [x] stay.", "Code values[2] and [x] stay.", [], 0),
        ("Cut off [Source 1, Pa", "Cut off", [], 1),
        ("An open [ bracket\nstays.", "An open [ bracket\nstays.", [], 0),
        ("Twice [Source 2] and [Source 2].", "Twice [Source 2] and [Source 2].", [2], 0),
    ],
)
def test_citations(size: int, text: str, expected: str, cited: list[int], removed: int) -> None:
    output, citations = run_filter(text, size)
    assert output == expected
    assert citations.cited == cited
    assert citations.removed == removed


def test_text_is_not_held_back_longer_than_needed() -> None:
    citations = CitationFilter(SOURCES)
    assert citations.feed("Hello") == "Hello"
    assert citations.feed(" [Sour") == ""
    assert citations.feed("ce 1]") == " [Source 1, Page 4]"


# ------------------------------------------------------------------ prompt


def test_prompt_numbers_sources_and_keeps_metadata() -> None:
    prompt = build_prompt("Why?", [hit(1, page=4), hit(2)], context_window=4096, max_tokens=512)
    assert [s.label for s in prompt.sources] == ["[Source 1, Page 4]", "[Source 2]"]
    user = prompt.messages[-1]["content"]
    assert '<source number="1" file="file.pdf" page="4">' in user
    assert "Question: Why?" in user
    # A header that looks like a citation gets copied by small models instead of an answer.
    assert "[Source" not in prompt.context


def test_source_headers_cannot_be_broken_by_metadata() -> None:
    odd = hit(1).model_copy(update={"filename": 'a"><b.md', "section": "A > B"})
    prompt = build_prompt("Why?", [odd], context_window=4096, max_tokens=512)
    assert prompt.context.startswith('<source number="1" file="a\'/(b.md" section="A / B">\n')


@pytest.mark.parametrize(
    ("scores", "limit", "expected"),
    [
        ([-11.0, -12.0], -10.5, False),
        ([-11.0, 2.0], -10.5, True),
        ([None, None], -10.5, True),  # strategies without reranking never decline
        ([-11.0], None, True),
        ([], -10.5, False),
    ],
)
def test_relevance_limit(scores: list[float | None], limit: float | None, expected: bool) -> None:
    hits = [
        hit(n).model_copy(update={"scores": HitScores(rerank_score=score)})
        for n, score in enumerate(scores, start=1)
    ]
    assert is_answerable(hits, limit) is expected


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (INSUFFICIENT_ANSWER, True),
        (f"[Source 1][Source 2, Page 3] {INSUFFICIENT_ANSWER}", True),
        (f"I don't have enough information. {INSUFFICIENT_ANSWER}", True),
        (f"{'The limit is twenty requests. ' * 5}{INSUFFICIENT_ANSWER}", False),
        ("The limit is 20 [Source 1].", False),
    ],
)
def test_refusals_are_recognised(answer: str, expected: bool) -> None:
    assert is_refusal(answer) is expected


def test_prompt_fits_the_context_window() -> None:
    hits = [hit(n, "word " * 400) for n in range(1, 20)]
    prompt = build_prompt("Why?", hits, context_window=2048, max_tokens=512)
    used = sum(estimate_tokens(m["content"]) for m in prompt.messages)
    assert 0 < len(prompt.sources) < 19
    assert used + 512 <= 2048


def test_one_long_passage_is_shortened_instead_of_dropped() -> None:
    prompt = build_prompt("Why?", [hit(1, "word " * 5000)], context_window=1500, max_tokens=256)
    assert len(prompt.sources) == 1
    assert sum(estimate_tokens(m["content"]) for m in prompt.messages) + 256 <= 1500


def test_history_is_limited_and_starts_with_a_question() -> None:
    history = [
        ChatTurn(role="user", content="x" * 9000),
        ChatTurn(role="assistant", content="old answer"),
        ChatTurn(role="user", content="recent question"),
        ChatTurn(role="assistant", content="recent answer"),
    ]
    prompt = build_prompt("Next?", [hit(1)], context_window=2048, max_tokens=256, history=history)
    assert [m["content"] for m in prompt.messages[1:-1]] == ["recent question", "recent answer"]


def test_declined_questions_are_left_out_of_the_history() -> None:
    history = [
        ChatTurn(role="user", content="answered"),
        ChatTurn(role="assistant", content="It is 20 [Source 1]."),
        ChatTurn(role="user", content="off topic"),
        ChatTurn(role="assistant", content=INSUFFICIENT_ANSWER),
    ]
    prompt = build_prompt("Next?", [hit(1)], context_window=4096, max_tokens=256, history=history)
    past = [m["content"] for m in prompt.messages[1:-1]]
    assert past == ["answered", "It is 20 [Source 1]."]


# ------------------------------------------------------------ faithfulness


def test_statements_come_from_the_answer() -> None:
    answer = (
        "According to [Source 1], the limit is 20 requests [Source 1, Page 2]. It resets hourly, "
        "as stated in [Source 2].\n\n- Bursts are allowed [Source 2]\n- Yes.\n\n"
        + INSUFFICIENT_ANSWER
    )
    assert split_statements(answer) == [
        "the limit is 20 requests.",
        "It resets hourly.",
        "Bursts are allowed",
    ]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ('{"1": true, "2": false}', [True, False]),
        ('Sure:\n```json\n{"1": true, "2": true}\n```', [True, True]),
        ('<think>{"1": false}</think>{"1": true, "2": false}', [True, False]),
        ('{"1": true}', None),
        ('{"1": true, "2": "maybe"}', None),
        ("{broken", None),
        ("Looks fine.", None),
    ],
)
def test_verdicts_are_complete_or_rejected(reply: str, expected: list[bool] | None) -> None:
    assert parse_verdicts(reply, 2) == expected


async def test_judge_scores_the_answer_and_is_itself_checked(llm: FakeLLM) -> None:
    def judge(messages: list[dict[str, str]]) -> str:
        lines = messages[1]["content"].split("Statements:\n")[1].splitlines()
        return json.dumps({line.split(".")[0]: "limit" in line for line in lines})

    llm.reply = judge
    controls = [Control("The limit is known.", True), Control("The limit is on Mars.", False)]
    answer = "The limit is 20 [Source 1]. Cats can fly [Source 1]."
    result = await judge_faithfulness(providers(llm)[0], answer, "context", controls, OPTIONS)
    assert result.score == 0.5
    assert [s["supported"] for s in result.statements] == [True, False]
    assert (result.controls_correct, result.controls_total) == (1, 2)
    schema = json.loads(llm.requests[-1].content)["format"]
    assert schema["required"] == ["1", "2", "3", "4"]


# --------------------------------------------------------------- providers

OPTIONS = GenerationOptions(temperature=0.2, max_tokens=64, context_window=2048)


def providers(llm: FakeLLM) -> list[OllamaProvider | OpenAICompatibleProvider]:
    client = httpx.AsyncClient(transport=httpx.MockTransport(llm))
    return [
        OllamaProvider(client, "http://llm.test", "test-model"),
        OpenAICompatibleProvider(client, "http://llm.test/v1", "test-model", "sk-secret-key"),
    ]


async def test_providers_stream_and_complete(llm: FakeLLM) -> None:
    llm.reply = lambda messages: f"echo: {messages[-1]['content']}"
    for provider in providers(llm):
        messages = [{"role": "user", "content": "héllo"}]
        pieces = [piece async for piece in provider.stream(messages, OPTIONS)]
        assert len(pieces) > 1
        assert "".join(pieces) == "echo: héllo" == await provider.complete(messages, OPTIONS)


async def test_ollama_receives_the_options(llm: FakeLLM) -> None:
    await providers(llm)[0].complete([{"role": "user", "content": "x"}], OPTIONS)
    options = json.loads(llm.requests[-1].content)["options"]
    assert options == {"temperature": 0.2, "num_predict": 64, "num_ctx": 2048}


async def test_provider_check(llm: FakeLLM) -> None:
    ollama, openai = providers(llm)
    assert (await ollama.check()).model_available
    status = await openai.check()
    assert status.reachable and status.model_available is False
    llm.models = []
    assert "ollama pull test-model" in ((await ollama.check()).message or "")


async def test_provider_failures_are_readable_and_leak_nothing(llm: FakeLLM) -> None:
    messages = [{"role": "user", "content": "x"}]
    for provider in providers(llm):
        for status, failure in ((500, None), (401, None), (200, httpx.ConnectError("refused"))):
            llm.status, llm.failure = status, failure
            with pytest.raises(LLMError) as caught:
                await provider.complete(messages, OPTIONS)
            with pytest.raises(LLMError):
                _ = [piece async for piece in provider.stream(messages, OPTIONS)]
            assert "sk-" not in caught.value.message + str(caught.value.details)
            assert not (await provider.check()).reachable


async def test_openai_switches_to_the_newer_limit_field() -> None:
    bodies: list[dict[str, object]] = []

    def server(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        if "max_tokens" in bodies[-1]:
            return httpx.Response(400, json={"error": "use max_completion_tokens"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "fine"}}]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(server))
    provider = OpenAICompatibleProvider(client, "http://llm.test/v1", "m", None)
    assert await provider.complete([{"role": "user", "content": "x"}], OPTIONS) == "fine"
    assert [("max_tokens" in b, "max_completion_tokens" in b) for b in bodies] == [
        (True, False),
        (False, True),
    ]
