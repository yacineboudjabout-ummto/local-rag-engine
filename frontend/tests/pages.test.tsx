import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Chat } from "@/components/chat/chat";
import { Documents } from "@/components/documents/documents";
import { Overview } from "@/components/overview";
import { Playground } from "@/components/playground/playground";
import { Benchmarks } from "@/components/runs/benchmarks";
import { Evaluation } from "@/components/runs/evaluation";
import { changedSections, Settings } from "@/components/settings/settings";
import { STRATEGIES } from "@/lib/strategies";
import { errorResponse, makeDocument, makeHit, makeResponse, SETTINGS, sse, streamOf, stubApi } from "./helpers";

const WITH_LLM = { ...SETTINGS, llm: { ...SETTINGS.llm, provider: "ollama" as const, model: "test" } };
const STATS = {
  documents: 2,
  documents_by_status: { ready: 2 },
  chunks: 40,
  queries: { total: 5, searches: 4, chats: 1, last_24h: 5 },
  embedding_model: "BAAI/bge-small-en-v1.5",
  index_stale: false,
  reranker_model: "x/reranker",
  default_strategy: "hybrid_rerank",
  llm: { provider: "none", model: null },
  latest_evaluation: null,
  latest_benchmark: null,
};

describe("chat", () => {
  const events = [
    {
      type: "sources",
      strategy: "hybrid_rerank",
      sources: [1, 2].map((n) => ({ number: n, label: `[Source ${n}, Page ${n}]`, hit: makeHit(n) })),
      timings_ms: {},
      retrieval_ms: 12,
    },
    { type: "token", text: "It takes **30 seconds** " },
    { type: "token", text: "[Source 2, Page 2]." },
    {
      type: "done",
      answer: "It takes **30 seconds** [Source 2, Page 2].",
      cited_sources: [2],
      removed_citations: 1,
      insufficient_context: false,
      model: "test",
      first_token_ms: 5,
      generation_ms: 40,
      total_ms: 52,
    },
  ];

  it("streams an answer whose citation opens the passage", async () => {
    const calls = stubApi({
      "GET /api/settings": () => WITH_LLM,
      "GET /api/stats": () => STATS,
      "POST /api/chat": () => new Response(streamOf(sse(events)), { headers: { "Content-Type": "text/event-stream" } }),
    });
    render(<Chat />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Question"), "How long?{Enter}");

    const citation = await screen.findByRole("button", { name: "Source 2: manual.pdf, page 2" });
    expect(screen.getByText("30 seconds").tagName).toBe("STRONG");
    expect(await screen.findByText(/1 citation pointed to a source that does not exist/)).toBeInTheDocument();
    expect(screen.queryByText("Text of passage 2")).not.toBeInTheDocument();
    await user.click(citation);
    expect(screen.getByText("Text of passage 2")).toBeInTheDocument();
    expect(calls.find((call) => call.key === "POST /api/chat")?.body).toMatchObject({
      question: "How long?",
      stream: true,
      history: [],
    });

    await user.click(screen.getByRole("button", { name: "Clear conversation" }));
    expect(screen.queryByText("How long?")).not.toBeInTheDocument();
  });

  it("shows errors with a way forward", async () => {
    stubApi({
      "GET /api/settings": () => SETTINGS,
      "GET /api/stats": () => STATS,
      "POST /api/chat": () => errorResponse(409, "llm_not_configured", "No LLM is configured."),
    });
    render(<Chat />);
    expect(await screen.findByRole("link", { name: "Choose a model" })).toHaveAttribute("href", "/settings");
    await userEvent.type(screen.getByLabelText("Question"), "Hi{Enter}");
    expect(await screen.findByText("No LLM is configured.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open settings" })).toBeInTheDocument();
  });
});

describe("playground", () => {
  it("searches with the chosen strategy and parameters", async () => {
    const calls = stubApi({
      "GET /api/settings": () => SETTINGS,
      "POST /api/retrieval/search": () => makeResponse("bm25", [makeHit(1), makeHit(2)]),
    });
    render(<Playground />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Query"), "GW-504");
    await user.click(screen.getByRole("radio", { name: "BM25" }));
    await user.click(screen.getByText("Retrieval parameters"));
    expect(screen.queryByLabelText("Dense weight")).not.toBeInTheDocument(); // not used by BM25
    fireEvent.change(screen.getByLabelText("Results"), { target: { value: "2" } });
    await user.click(screen.getByRole("button", { name: "Search" }));

    expect(await screen.findByText("Text of passage 1")).toBeInTheDocument();
    expect(calls.at(-1)?.body).toMatchObject({ query: "GW-504", strategy: "bm25", params: { final_top_k: 2 } });
  });

  it("draws the rank flow for hybrid results", async () => {
    stubApi({
      "GET /api/settings": () => SETTINGS,
      "POST /api/retrieval/search": () => makeResponse("hybrid_rerank", [makeHit(1), makeHit(2)]),
    });
    render(<Playground />);
    await userEvent.type(await screen.findByLabelText("Query"), "x{Enter}");
    expect(await screen.findByRole("img", { name: /How each result moved/ })).toBeInTheDocument();
  });

  it("compares all strategies", async () => {
    const results = Object.fromEntries(STRATEGIES.map((s) => [s, makeResponse(s, s === "bm25" ? [] : [makeHit(1)])]));
    stubApi({ "GET /api/settings": () => SETTINGS, "POST /api/retrieval/compare": () => ({ query: "x", results }) });
    render(<Playground />);
    await userEvent.type(await screen.findByLabelText("Query"), "x");
    await userEvent.click(screen.getByRole("radio", { name: "Compare all" }));
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findAllByText("Text of passage 1")).toHaveLength(3);
    expect(screen.getByText("No passage matches.")).toBeInTheDocument();
  });

  it("rejects impossible parameters", async () => {
    stubApi({ "GET /api/settings": () => SETTINGS });
    render(<Playground />);
    await userEvent.type(await screen.findByLabelText("Query"), "x");
    fireEvent.change(screen.getByLabelText("Results"), { target: { value: "0" } });
    expect(screen.getByRole("button", { name: "Search" })).toBeDisabled();
    expect(screen.getByText("Enter a number from 1 to 100.")).toBeInTheDocument();
  });
});

describe("documents", () => {
  it("follows the indexing progress", async () => {
    let requests = 0;
    stubApi({
      "GET /api/documents": () => {
        requests += 1;
        return [
          requests === 1 ? makeDocument({ status: "processing", stage: "embedding", progress: 0.4 }) : makeDocument(),
        ];
      },
    });
    render(<Documents />);
    expect(await screen.findByText("40%")).toBeInTheDocument();
    expect(await screen.findByText("Ready", {}, { timeout: 3000 })).toBeInTheDocument();
  });

  it("uploads and reports rejected files", async () => {
    const rejected = [
      { filename: "a.md", code: "duplicate_document", message: "Already here.", existing_document_id: null },
    ];
    const calls = stubApi({
      "GET /api/documents": () => [],
      "POST /api/documents/upload": () => errorResponse(409, "duplicate_document", "Already here.", { rejected }),
    });
    render(<Documents />);
    expect(await screen.findByText("No documents yet")).toBeInTheDocument();
    const files = [new File(["# A"], "a.md"), new File(["# B"], "b.md")];
    fireEvent.change(screen.getByLabelText("Files to upload"), { target: { files } });
    expect(await screen.findByText(/was not added. Already here./)).toBeInTheDocument();
    const form = calls.find((call) => call.key === "POST /api/documents/upload")?.body as FormData;
    expect(form.getAll("files")).toHaveLength(2);
  });

  it("asks before deleting", async () => {
    let deleted = false;
    stubApi({
      "GET /api/documents": () => (deleted ? [] : [makeDocument()]),
      "DELETE /api/documents/doc_1": () => {
        deleted = true;
        return new Response(null, { status: 204 });
      },
    });
    render(<Documents />);
    await userEvent.click(await screen.findByRole("button", { name: "Delete manual.pdf" }));
    expect(deleted).toBe(false);
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("No documents yet")).toBeInTheDocument();
  });
});

describe("runs", () => {
  it("never shows numbers that were not measured", async () => {
    stubApi({
      "GET /api/benchmark/results": () => [],
      "GET /api/evaluation/results": () => [],
      "GET /api/settings": () => SETTINGS,
      "GET /api/stats": () => STATS,
    });
    const { unmount } = render(<Benchmarks />);
    expect(await screen.findByText("No results yet")).toBeInTheDocument();
    unmount();
    const evaluation = render(<Evaluation />);
    expect(await screen.findByText("No results yet")).toBeInTheDocument();
    evaluation.unmount();
    render(<Overview />);
    expect(await screen.findByText("Retrieval has not been measured yet")).toBeInTheDocument();
    expect(screen.getByText("None, chat is off")).toBeInTheDocument();
  });

  it("starts a benchmark and shows its progress", async () => {
    const running = {
      id: "r1", kind: "benchmark", status: "running", progress: 0.3, message: "Pass 1 of 3", error: null, dataset: "d", config: {}, created_at: "2026-01-01T10:00:00Z", finished_at: null, summary: null,
    }; // prettier-ignore
    let started = false;
    const calls = stubApi({
      "GET /api/settings": () => SETTINGS,
      "GET /api/benchmark/results": () => (started ? [running] : []),
      "POST /api/benchmark/run": () => {
        started = true;
        return Response.json(running, { status: 202 });
      },
    });
    render(<Benchmarks />);
    await userEvent.click(await screen.findByRole("button", { name: "Run benchmark" }));
    expect(await screen.findByText("Pass 1 of 3")).toBeInTheDocument();
    expect(calls.find((call) => call.key.startsWith("POST"))?.body).toMatchObject({ repeats: 3 });
  });
});

describe("settings", () => {
  it("sends only what changed", () => {
    const draft = { ...SETTINGS, chunking: { chunk_size: 300, chunk_overlap: 40 } };
    expect(changedSections(SETTINGS, draft, null)).toEqual({ chunking: draft.chunking });
    expect(changedSections(SETTINGS, SETTINGS, "")).toEqual({ llm_api_key: "" });
    expect(changedSections(SETTINGS, SETTINGS, null)).toEqual({});
  });

  it("saves a provider and tests the connection", async () => {
    let saved = SETTINGS;
    const calls = stubApi({
      "GET /api/settings": () => saved,
      "PUT /api/settings": ({ body }) => (saved = { ...saved, ...(body as object) }),
      "POST /api/settings/llm/check": () => ({
        configured: true, reachable: true, model_available: false, models: ["other"], message: "Not installed.",
      }), // prettier-ignore
    });
    render(<Settings />);
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Provider"), "ollama");
    await user.type(screen.getByLabelText("Model"), "llama");
    await user.click(screen.getByRole("button", { name: "Save and test connection" }));
    expect(await screen.findByText("Available: other")).toBeInTheDocument();
    expect(calls.find((call) => call.key === "PUT /api/settings")?.body).toEqual({
      llm: { ...SETTINGS.llm, provider: "ollama", model: "llama" },
    });
    await waitFor(() => expect(screen.queryByText("You have unsaved changes.")).not.toBeInTheDocument());
  });
});
