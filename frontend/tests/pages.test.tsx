import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Ask } from "@/components/ask/ask";
import { ConversationsProvider } from "@/components/ask/conversations";
import { Bench } from "@/components/lab/bench";
import { Library } from "@/components/library/library";
import { DropTarget, UploadsProvider } from "@/components/library/uploads";
import { RunComparison } from "@/components/lab/run-comparison";
import { TestQuestions } from "@/components/lab/test-questions";
import { Benchmarks } from "@/components/runs/benchmarks";
import { Evaluation } from "@/components/runs/evaluation";
import { changedSections, Settings } from "@/components/settings/settings";
import { CommandPalette } from "@/components/shell/palette";
import { Preparing } from "@/components/shell/shell";
import { errorResponse, makeDocument, makeHit, makeResponse, SETTINGS, sse, streamOf, stubApi } from "./helpers";

const WITH_LLM = { ...SETTINGS, llm: { ...SETTINGS.llm, provider: "ollama" as const, model: "test" } };

const dataset = (key: string, name: string, questions: number, problem: string | null = null) => ({
  key, name, version: "1", description: "", documents: 2, questions, categories: {}, problem, editable: key === "mine",
}); // prettier-ignore
const DATASETS = [
  dataset("nimbus_handbook", "Nimbus handbook", 56),
  dataset("mine", "Mine", 12),
  dataset("typo", "typo", 0, "The dataset 'typo' is invalid."),
];

const navigation = vi.hoisted(() => ({ search: "", pushed: "" }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: (url: string) => {
      navigation.pushed = url;
      navigation.search = url.split("?")[1] ?? "";
    },
    refresh: () => {},
  }),
  useSearchParams: () => new URLSearchParams(navigation.search),
  usePathname: () => "/",
}));
// Drawing a PDF needs a real browser; e2e/ask.spec.ts covers it.
vi.mock("@/components/reader/pdf-page", () => ({
  PdfPage: ({ page, active }: { page: number; active: number | null }) => (
    <p>
      page {page}, marked {String(active)}
    </p>
  ),
}));

describe("ask", () => {
  const sources = [1, 2].map((n) => ({ number: n, label: `[Source ${n}, Page ${n}]`, hit: makeHit(n) }));
  const stage = (name: string, keys: number[], ms: number) => ({
    type: "stage",
    stage: name,
    ranking: keys.map((key) => ({ key, score: 1 })),
    elapsed_ms: ms,
  });
  const events = [
    { type: "query", original: "How long?", query: "How long does a restart take?", duration_ms: 5 },
    stage("dense", [1, 2, 3], 10),
    stage("bm25", [2], 11),
    stage("fused", [2, 1, 3], 12),
    stage("reranked", [1, 2, 3], 90),
    { type: "sources", strategy: "hybrid_rerank", sources, timings_ms: {}, retrieval_ms: 90 },
    { type: "token", text: "It takes **30 seconds** " },
    { type: "token", text: "[Source 2, Page 2]." },
    {
      type: "done", answer: "It takes **30 seconds** [Source 2, Page 2].", cited_sources: [2], removed_citations: 1,
      insufficient_context: false, model: "test", first_token_ms: 5, generation_ms: 40, total_ms: 52,
    },
  ]; // prettier-ignore
  const stream = (list: { type: string }[]) => () =>
    new Response(streamOf(sse(list)), { headers: { "Content-Type": "text/event-stream" } });
  const base = {
    "GET /api/settings": () => WITH_LLM,
    "GET /api/documents": () => [makeDocument()],
    "GET /api/suggestions": () => [{ document: "The Manual", section: "Restarting" }],
    "GET /api/conversations": () => [],
    "GET /api/models": () => [{ role: "embedding", name: "m", cached: true, loaded: false }],
  };
  const open = () =>
    render(
      <ConversationsProvider>
        <Ask />
      </ConversationsProvider>,
    );
  beforeEach(() => {
    navigation.search = "";
  });

  it("answers, marks the cited passage and explains how it was found", async () => {
    const calls = stubApi({ ...base, "POST /api/chat": stream(events) });
    open();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Question"), "How long?{Enter}");

    const citation = await screen.findByRole("button", { name: "Source 2: manual.pdf, page 2" });
    expect(screen.getByText("30 seconds").tagName).toBe("STRONG");
    expect(await screen.findByText("Searched for “How long does a restart take?”")).toBeInTheDocument();
    expect(screen.getByText(/1 citation pointed to a source that does not exist/)).toBeInTheDocument();
    // The first cited source is open without a click.
    expect(await screen.findByText("page 2, marked 2")).toBeInTheDocument();
    expect(citation).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/3 passages compared in 90.0 ms/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Source 1: manual.pdf, page 1, not cited/ }));
    expect(screen.getByText("page 1, marked 1")).toBeInTheDocument();

    // The growing text is not a live region, or a screen reader would start over with every token.
    expect(citation.closest("[aria-live]")).toBeNull();
    expect(screen.getByRole("status", { name: "Answer" })).toHaveTextContent("It takes 30 seconds");
    const sent = calls.find((call) => call.key === "POST /api/chat")?.body;
    expect(sent).toMatchObject({ question: "How long?", stream: true, history: [] });
    expect(sent).not.toHaveProperty("conversation_id"); // nothing is kept before the user has chosen
  });

  it("does not blame the question while documents are still being read", async () => {
    stubApi({
      ...base,
      "GET /api/settings": () => SETTINGS,
      "GET /api/documents": () => [makeDocument({ status: "processing", chunk_count: 0 })],
      "POST /api/retrieval/stream": stream([{ type: "result", response: makeResponse("hybrid", []) } as { type: string }]),
    }); // prettier-ignore
    open();
    await userEvent.setup().type(await screen.findByLabelText("Question"), "How long?{Enter}");
    expect(await screen.findByText(/still being read when you asked/)).toBeInTheDocument();
    expect(screen.queryByText(/No passage matches/)).not.toBeInTheDocument();
    expect(screen.getByText("Reading 1 document…")).toBeInTheDocument();
  });

  it("keeps conversations only after the user has agreed", async () => {
    const calls = stubApi({
      ...base,
      "PUT /api/settings": ({ body }) => ({ ...WITH_LLM, ...(body as object) }),
      "POST /api/conversations": () => ({ id: "c1", title: "", questions: 0, scope: null }),
      "POST /api/chat": stream(events),
    });
    open();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Keep conversations" }));
    await waitFor(() => expect(screen.queryByText(/Should conversations be kept/)).not.toBeInTheDocument());
    await user.type(screen.getByLabelText("Question"), "How long?{Enter}");
    await screen.findByText(/Written by test/);
    const sent = calls.find((call) => call.key === "POST /api/chat")?.body as Record<string, unknown>;
    expect(sent.conversation_id).toBe("c1");
    expect(sent.exchange_id).toMatch(/^[0-9a-f]{32}$/);
  });

  it("sends an edited question in place of the old one", async () => {
    const calls = stubApi({ ...base, "POST /api/chat": stream(events) });
    open();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Question"), "How long?{Enter}");
    await screen.findByText(/Written by test/);
    await user.click(screen.getByRole("button", { name: "Edit question" }));
    const field = screen.getAllByLabelText("Question")[0] as HTMLElement;
    await user.clear(field);
    await user.type(field, "How often?{Enter}");
    expect(await screen.findByRole("heading", { name: "How often?" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "How long?" })).not.toBeInTheDocument();
    expect(calls.filter((call) => call.key === "POST /api/chat").at(-1)?.body).toMatchObject({ history: [] });
  });

  it("shows the passages when there is no language model", async () => {
    const response = makeResponse("hybrid_rerank", [makeHit(1), makeHit(2)]);
    stubApi({
      ...base,
      "GET /api/settings": () => SETTINGS,
      "POST /api/retrieval/stream": stream([...events.slice(1, 5), { type: "result", response } as { type: string }]),
    });
    open();
    const user = userEvent.setup();
    expect(await screen.findByRole("link", { name: "Set up a model" })).toHaveAttribute("href", "/settings");
    await user.click(await screen.findByRole("button", { name: "What does “The Manual” say about Restarting?" }));
    expect((await screen.findAllByText("2 passages found"))[0]).toBeInTheDocument();
    expect(screen.getByText("Text of passage 2")).toBeInTheDocument();
    expect(screen.getByText("page 1, marked 1")).toBeInTheDocument();
  });

  it("shows errors with a way forward", async () => {
    stubApi({ ...base, "POST /api/chat": () => errorResponse(502, "llm_error", "Ollama is not running.") });
    open();
    await userEvent.type(await screen.findByLabelText("Question"), "Hi there{Enter}");
    expect(await screen.findByText("Ollama is not running.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ask again" })).toBeInTheDocument();
  });

  it("sets up a new installation in three steps", async () => {
    let loaded = false;
    let saved = SETTINGS;
    const calls = stubApi({
      ...base,
      "GET /api/settings": () => saved,
      "PUT /api/settings": ({ body }) => (saved = { ...saved, ...(body as object) }),
      "POST /api/settings/llm/check": () => ({
        configured: true, reachable: true, model_available: false, models: ["llama3.2:3b"], message: "",
      }), // prettier-ignore
      "GET /api/documents": () => (loaded ? [makeDocument()] : []),
      "POST /api/documents/examples": () => {
        loaded = true;
        return { accepted: [], rejected: [] };
      },
    });
    open();
    const user = userEvent.setup();
    expect(await screen.findByText("Both are on this computer.")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Use llama3.2:3b" }));
    expect(await screen.findByText("llama3.2:3b writes the answers.")).toBeInTheDocument();
    expect(calls.find((call) => call.key === "PUT /api/settings")?.body).toMatchObject({
      llm: { provider: "ollama", model: "llama3.2:3b" },
    });
    await user.click(screen.getByRole("button", { name: "Load the example library" }));
    expect(await screen.findByLabelText("Question")).toBeInTheDocument();
  });
});

describe("lab", () => {
  const passage = (key: number) => ({
    key, chunk_id: `c${key}`, document_id: "doc_1", filename: "manual.pdf", page_number: 1, section: `Topic ${key}`,
    chunk_index: key, text: `Text ${key}`, positions: null,
  }); // prettier-ignore
  const items = (...keys: number[]) => keys.map((key) => ({ key, score: 1 }));
  const handlers = {
    "GET /api/settings": () => SETTINGS,
    "GET /api/documents": () => [makeDocument()],
    "POST /api/retrieval/rankings": () => ({
      query: "x", index_size: 40, dense: items(1, 2, 3), bm25: items(3, 4), timings_ms: {},
    }), // prettier-ignore
    "POST /api/retrieval/rerank": ({ body }: { body: unknown }) => ({
      // The higher the key, the better.
      scores: Object.fromEntries((body as { keys: number[] }).keys.map((key) => [key, key])),
      duration_ms: 1,
    }),
    "POST /api/retrieval/passages": ({ body }: { body: unknown }) => (body as { keys: number[] }).keys.map(passage),
    "POST /api/retrieval/locate": ({ body }: { body: unknown }) => {
      const key = Number((body as { chunk_id: string }).chunk_id.slice(1));
      return {
        passage: passage(key), index_size: 40, dense_rank: key < 4 ? key : 35, dense_score: 0.5,
        bm25_rank: key === 3 ? 1 : key === 4 ? 2 : null, bm25_score: null, shared_words: key > 2 ? ["key"] : [],
      }; // prettier-ignore
    },
    "GET /api/documents/doc_1/chunks": () => ({
      items: [{ ...passage(9), id: "c9", token_count: 5, metadata: {} }], total: 1, offset: 0, limit: 200,
    }), // prettier-ignore
  };
  const start = async () => {
    const calls = stubApi(handlers);
    render(<Bench />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Question or search term"), "x{Enter}");
    await screen.findByRole("button", { name: /^Topic 4, .*Hybrid \+ reranking 1$/ });
    return { calls, user };
  };

  it("draws every passage through the four rankings", async () => {
    await start();
    expect(
      screen.getByRole("button", {
        name: "Topic 3, manual.pdf, page 1: Dense 3, BM25 1, Hybrid 1, Hybrid + reranking 2",
      }),
    ).toBeInTheDocument();
  });

  it("applies a new weight at once and without a request", async () => {
    const { calls } = await start();
    // The panel beside the figure loads its passage too.
    await screen.findByRole("heading", { name: "Why is this passage here?" });
    const before = calls.length;
    fireEvent.change(screen.getByLabelText("BM25 weight"), { target: { value: "0" } });
    // Passage 4 came from BM25 only, so it is gone in the same moment.
    expect(screen.queryByRole("button", { name: /^Topic 4, .*reranking 1$/ })).not.toBeInTheDocument();
    expect(screen.getByText("3 of the first 3 results are different from your saved settings.")).toBeInTheDocument();
    expect(calls).toHaveLength(before);
    fireEvent.click(screen.getByRole("button", { name: "Back to saved" }));
    expect(screen.getByRole("button", { name: /^Topic 4, .*reranking 1$/ })).toBeInTheDocument();
  });

  it("says at which stage any passage was lost", async () => {
    const { user } = await start();
    expect(await screen.findByRole("heading", { name: "Why is this passage here?" })).toBeInTheDocument();
    await user.click(screen.getByText("Find another passage"));
    await user.selectOptions(screen.getByLabelText("Document"), "doc_1");
    await user.selectOptions(await screen.findByLabelText("Passage"), "c9");
    expect(await screen.findByRole("heading", { name: "Why is this passage not here?" })).toBeInTheDocument();
    expect(screen.getByText("35 of 40")).toBeInTheDocument();
    expect(screen.getByText(/Beyond the depth of 30/)).toBeInTheDocument();
    expect(screen.getByText(/It dropped out before the fusion/)).toBeInTheDocument();
  });

  it("compares two runs and never calls chance an improvement", async () => {
    const run = (id: string) => ({
      id, status: "completed", dataset: "mine", created_at: "2026-01-01T10:00:00Z", config: {},
    }); // prettier-ignore
    stubApi({
      "POST /api/evaluation/compare": () => ({
        questions: 40,
        metrics: {
          mrr: { before: 0.5, after: 0.6, difference: 0.1, low: 0.02, high: 0.2 },
          "recall@5": { before: 0.5, after: 0.6, difference: 0.1, low: -0.02, high: 0.2 },
        },
        changes: [{ id: "q", question: "Why?", category: "keyword", before_rank: null, after_rank: 2 }],
        settings_changed: { "retrieval.rrf_k": [60, 20] },
      }),
    });
    render(<RunComparison kind="evaluation" runs={[run("a"), run("b")]} selected={run("a")} describe={(r) => r.id} />);
    await userEvent.selectOptions(screen.getByLabelText("Compare with"), "b");
    const row = async (name: string) => (await screen.findByRole("rowheader", { name })).closest("tr") as HTMLElement;
    expect(within(await row("MRR@10")).getByText("Better")).toBeInTheDocument();
    expect(within(await row("Recall@5")).getByText("Could be chance")).toBeInTheDocument();
    expect(screen.getByText("Rank 2")).toBeInTheDocument();
    expect(screen.getByText("retrieval.rrf_k")).toBeInTheDocument();
  });

  it("makes a test question from a marked passage", async () => {
    const saved = { key: "my-set", name: "my set", editable: true, documents: ["manual.pdf"], questions: [] };
    const long = { ...passage(9), id: "c9", text: "The keys are rotated every 90 days.", token_count: 5, metadata: {} };
    const calls = stubApi({
      "GET /api/evaluation/datasets": () => [DATASETS[0]],
      "GET /api/documents": () => [makeDocument()],
      "GET /api/documents/doc_1/chunks": () => ({ items: [long], total: 1, offset: 0, limit: 200 }),
      "POST /api/evaluation/datasets/my-set/questions": () => saved,
    });
    render(<TestQuestions />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/Name of the new set/), "my set");
    await user.selectOptions(await screen.findByLabelText("Document"), "doc_1");
    await user.click(await screen.findByRole("button", { name: "Take this passage" }));
    await user.type(screen.getByLabelText("Question"), "How often are keys rotated?");
    await user.click(screen.getByRole("button", { name: "Save question" }));
    await waitFor(() => expect(calls.some((call) => call.key.startsWith("POST"))).toBe(true));
    expect(calls.find((call) => call.key.startsWith("POST"))?.body).toEqual({
      question: "How often are keys rotated?",
      category: "semantic",
      evidence: [{ document_id: "doc_1", quote: "The keys are rotated every 90 days.", page: 1 }],
    });
  });
});

describe("library", () => {
  const open = () =>
    render(
      <UploadsProvider>
        <DropTarget />
        <Library />
      </UploadsProvider>,
    );
  const base = {
    "GET /api/collections": () => [{ id: "col", name: "Work", documents: 1 }],
    "GET /api/settings": () => SETTINGS,
  };

  it("says when the models cannot read some documents by meaning", async () => {
    stubApi({
      ...base,
      "GET /api/settings": () => ({ ...SETTINGS, unsuited_documents: 3 }),
      "GET /api/documents": () => [makeDocument({ id: "1", filename: "a.md" })],
    });
    render(<Library />);
    expect(await screen.findByText(/^3 documents are not in English\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Choose models for several languages" })).toHaveAttribute(
      "href",
      "/settings#languages",
    );
  });
  const file = (name: string) => new File(["# A"], name);

  it("follows the indexing progress", async () => {
    let requests = 0;
    stubApi({
      ...base,
      "GET /api/documents": () => {
        requests += 1;
        return [
          requests === 1 ? makeDocument({ status: "processing", stage: "embedding", progress: 0.4 }) : makeDocument(),
        ];
      },
    });
    open();
    expect(await screen.findByRole("progressbar", { name: "manual.pdf" })).toHaveAttribute("aria-valuenow", "40");
    expect(await screen.findByText("Ready", {}, { timeout: 3000 })).toBeInTheDocument();
  });

  it("sends each file alone, says why one was refused and tries it again", async () => {
    const rejected = [
      { filename: "a.md", code: "duplicate_document", message: "Already here.", existing_document_id: null },
    ];
    const names = (body: unknown) => (body as FormData).getAll("files").map((item) => (item as File).name);
    let refuse = true;
    const calls = stubApi({
      ...base,
      "GET /api/documents": () => [],
      "POST /api/documents/upload": ({ body }) =>
        refuse && names(body)[0] === "a.md"
          ? errorResponse(409, "duplicate_document", "Already here.", { rejected })
          : { accepted: [makeDocument()], rejected: [] },
    });
    open();
    expect(await screen.findByText("The library is empty")).toBeInTheDocument();
    // More than the server takes in one request: each file is judged alone.
    const files = [file("a.md"), ...Array.from({ length: 24 }, (_, n) => file(`b${n}.md`))];
    fireEvent.change(screen.getByLabelText("Files to add"), { target: { files } });
    expect(await screen.findByText("Already here.")).toBeInTheDocument();
    const sent = () =>
      calls.filter((call) => call.key === "POST /api/documents/upload").map((call) => names(call.body));
    await waitFor(() => expect(sent()).toHaveLength(25));
    expect(sent().every((list) => list.length === 1)).toBe(true);
    refuse = false;
    await userEvent.click(await screen.findByRole("button", { name: "Try a.md again" }));
    await waitFor(() => expect(screen.queryByText("Already here.")).not.toBeInTheDocument());
    expect(sent().at(-1)).toEqual(["a.md"]);
  });

  it("accepts files dropped anywhere in the window", async () => {
    const calls = stubApi({
      ...base,
      "GET /api/documents": () => [],
      "POST /api/documents/upload": () => ({ accepted: [makeDocument()], rejected: [] }),
    });
    open();
    await screen.findByText("The library is empty");
    const dataTransfer = { files: [file("a.md")], types: ["Files"] };
    // fireEvent returns false when the default action, leaving the application, was prevented.
    expect(fireEvent.dragOver(document.body, { dataTransfer })).toBe(false);
    expect(await screen.findByText("Drop the files to add them to the library")).toBeInTheDocument();
    expect(fireEvent.drop(document.body, { dataTransfer })).toBe(false);
    await waitFor(() => expect(calls.some((call) => call.key === "POST /api/documents/upload")).toBe(true));
  });

  it("takes a deletion back, and carries it out when the page is left", async () => {
    const deleted: string[] = [];
    stubApi({
      ...base,
      "GET /api/documents": () => [makeDocument()],
      "DELETE /api/documents/doc_1": () => {
        deleted.push("doc_1");
        return new Response(null, { status: 204 });
      },
    });
    const { unmount } = open();
    const user = userEvent.setup();
    const remove = async () => {
      await user.click(await screen.findByLabelText("Select manual.pdf"));
      await user.click(screen.getByRole("button", { name: "Delete" }));
    };
    await remove();
    expect(screen.queryByRole("link", { name: "manual.pdf" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(screen.getByRole("link", { name: "manual.pdf" })).toBeInTheDocument();
    expect(deleted).toEqual([]);
    await remove();
    unmount();
    await waitFor(() => expect(deleted).toEqual(["doc_1"]));
  });

  it("finds without accents and changes several documents at once", async () => {
    const calls = stubApi({
      ...base,
      "GET /api/documents": () => [
        makeDocument({ id: "1", filename: "résumé.md" }),
        makeDocument({ id: "2", filename: "notes.md", title: "Resume of the year" }),
        makeDocument({ id: "3", filename: "other.md" }),
      ],
      "POST /api/documents/organize": () => [],
    });
    open();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Search by name or title"), "resume");
    expect(screen.queryByRole("link", { name: "other.md" })).not.toBeInTheDocument();
    await user.click(screen.getByLabelText("Select all shown"));
    expect(screen.getByRole("toolbar", { name: "2 selected" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add to a collection" }));
    await user.click(screen.getByRole("button", { name: "Work" }));
    const body = calls.find((call) => call.key === "POST /api/documents/organize")?.body as { document_ids: string[] };
    expect(body).toMatchObject({ add_collections: ["col"] });
    expect(body.document_ids.toSorted()).toEqual(["1", "2"]);
  });
});

describe("start with a lost index", () => {
  it("says that search is incomplete until everything is ready", async () => {
    let preparing: { done: number; total: number } | null = { done: 128, total: 512 };
    stubApi({ "GET /api/health": () => ({ status: "ok", preparing }) });
    render(<Preparing />);
    expect(await screen.findByText(/128 of 512 passages/)).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "25");
    preparing = null;
    await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument(), { timeout: 4000 });
  });
});

describe("runs", () => {
  it("never shows numbers that were not measured", async () => {
    stubApi({
      "GET /api/benchmark/results": () => [],
      "GET /api/evaluation/results": () => [],
      "GET /api/settings": () => SETTINGS,
      "GET /api/evaluation/datasets": () => DATASETS,
    });
    const { unmount } = render(<Benchmarks />);
    expect(await screen.findByText("No results yet")).toBeInTheDocument();
    unmount();
    render(<Evaluation />);
    expect(await screen.findByText("No results yet")).toBeInTheDocument();
  });

  it("starts a benchmark and shows its progress", async () => {
    const running = {
      id: "r1", kind: "benchmark", status: "running", progress: 0.3, message: "Pass 1 of 3", error: null, dataset: "d", config: {}, created_at: "2026-01-01T10:00:00Z", finished_at: null, summary: null,
    }; // prettier-ignore
    let started = false;
    const calls = stubApi({
      "GET /api/settings": () => SETTINGS,
      "GET /api/evaluation/datasets": () => DATASETS,
      "GET /api/benchmark/results": () => (started ? [running] : []),
      "POST /api/benchmark/run": () => {
        started = true;
        return Response.json(running, { status: 202 });
      },
    });
    render(<Benchmarks />);
    const choice = await screen.findByLabelText("Set of questions");
    await screen.findByRole("option", { name: "Mine, 12 questions" });
    expect(screen.getByRole("option", { name: "typo: cannot be used" })).toBeDisabled();
    await userEvent.selectOptions(choice, "mine");
    await userEvent.click(screen.getByRole("button", { name: "Run benchmark" }));
    expect(await screen.findByText("Pass 1 of 3")).toBeInTheDocument();
    expect(calls.find((call) => call.key.startsWith("POST"))?.body).toMatchObject({ repeats: 3, dataset: "mine" });
  });
});

describe("settings", () => {
  const check = (models: string[], reachable = true) => ({
    configured: true, reachable, model_available: false, models, message: "No answer.",
  }); // prettier-ignore

  it("sends only what changed", () => {
    const draft = { ...SETTINGS, chunking: { chunk_size: 300, chunk_overlap: 40 } };
    expect(changedSections(SETTINGS, draft, null)).toEqual({ chunking: draft.chunking });
    expect(changedSections(SETTINGS, SETTINGS, "")).toEqual({ llm_api_key: "" });
    expect(changedSections(SETTINGS, SETTINGS, null)).toEqual({});
  });

  it("discards the text of the K values as well", async () => {
    stubApi({ "GET /api/settings": () => SETTINGS });
    render(<Settings />);
    const user = userEvent.setup();
    const field = await screen.findByLabelText(/^Cut-offs K/);
    const before = (field as HTMLInputElement).value;
    await user.clear(field);
    await user.type(field, "2, 4");
    expect(field).toHaveValue("2, 4");
    await user.click(screen.getByRole("button", { name: "Discard" }));
    expect(screen.getByLabelText(/^Cut-offs K/)).toHaveValue(before);
  });

  it("says that the library was built with other settings, also after a reload", async () => {
    const stale = { ...SETTINGS, index_stale: true, stale_reasons: ["chunking" as const], stale_documents: 3 };
    stubApi({ "GET /api/settings": () => ({ ...stale, reset_sections: ["llm"] }) });
    render(<Settings />);
    expect(await screen.findByText(/3 documents still have the old chunks/)).toBeInTheDocument();
    expect(screen.getByText(/The saved settings for “Written answers” could not be read/)).toBeInTheDocument();
  });

  it("changes both search models together", async () => {
    const calls = stubApi({
      "GET /api/settings": () => ({ ...SETTINGS, unsuited_documents: 1 }),
      "PUT /api/settings": () => SETTINGS,
    });
    render(<Settings />);
    expect(await screen.findByText(/^1 document is not in English\./)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: /^Several languages/ }));
    expect(screen.queryByText(/is not in English/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(calls.at(-1)?.body).toMatchObject({
      embedding: { model: "intfloat/multilingual-e5-small" },
      reranker: { model: "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1" },
    });
  });

  it("offers the models that Ollama really has", async () => {
    let saved = SETTINGS;
    const calls = stubApi({
      "GET /api/settings": () => saved,
      "PUT /api/settings": ({ body }) => (saved = { ...saved, ...(body as object) }),
      "POST /api/settings/llm/check": () => check(["llama3.2:3b", "qwen3:4b"]),
    });
    render(<Settings />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: /^Ollama/ }));
    await user.selectOptions(await screen.findByRole("combobox", { name: /^Model/ }), "qwen3:4b");
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(calls.find((call) => call.key === "PUT /api/settings")?.body).toEqual({
      llm: { ...SETTINGS.llm, provider: "ollama", model: "qwen3:4b", base_url: "http://127.0.0.1:11434" },
    });
    expect(screen.queryByText("You have unsaved changes.")).not.toBeInTheDocument();
  });

  it("explains what to do when Ollama does not answer", async () => {
    stubApi({ "GET /api/settings": () => SETTINGS, "POST /api/settings/llm/check": () => check([], false) });
    render(<Settings />);
    await userEvent.click(await screen.findByRole("radio", { name: /^Ollama/ }));
    expect(await screen.findByText("ollama serve")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Look again" })).toBeInTheDocument();
  });

  it("shows what a preset changes before it is chosen", async () => {
    const calls = stubApi({ "GET /api/settings": () => SETTINGS, "PUT /api/settings": () => SETTINGS });
    render(<Settings />);
    const user = userEvent.setup();
    expect(await screen.findByRole("radio", { name: /^Balanced/ })).toBeChecked();
    const thorough = screen.getByRole("radio", { name: /^Thorough/ });
    expect(thorough).toHaveAccessibleName(/20 › 40.*5 › 8/);
    await user.click(thorough);
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    expect(calls.find((call) => call.key === "PUT /api/settings")?.body).toEqual({
      retrieval: { ...SETTINGS.retrieval, rerank_candidates: 40, final_top_k: 8 },
    });
  });

  it("asks before it deletes every conversation", async () => {
    let deleted = false;
    stubApi({
      "GET /api/settings": () => SETTINGS,
      "DELETE /api/conversations": () => {
        deleted = true;
        return { conversations: 4 };
      },
    });
    render(<Settings />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Delete all conversations" }));
    expect(deleted).toBe(false);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete all conversations" }));
    expect(await screen.findByText("4 conversations deleted.")).toBeInTheDocument();
  });
});

describe("command palette", () => {
  const start = () => {
    stubApi({
      "GET /api/documents": () => [makeDocument()],
      "GET /api/conversations": () => [],
      "GET /api/settings": () => SETTINGS,
    });
    navigation.pushed = "";
    render(
      <ConversationsProvider>
        <input aria-label="other" />
        <CommandPalette />
      </ConversationsProvider>,
    );
    return userEvent.setup();
  };

  it("goes to a document by keyboard alone", async () => {
    const user = start();
    await user.keyboard("{Control>}k{/Control}");
    await user.keyboard("manual");
    await screen.findByRole("option", { name: /manual.pdf/ });
    await user.keyboard("{Enter}");
    expect(navigation.pushed).toBe("/library/doc_1");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("knows pages by letter, but leaves text fields alone", async () => {
    const user = start();
    await user.keyboard("gl");
    expect(navigation.pushed).toBe("/library");
    navigation.pushed = "";
    await user.click(screen.getByLabelText("other"));
    await user.keyboard("gl?");
    expect(navigation.pushed).toBe("");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.click(document.body);
    await user.keyboard("?");
    expect(screen.getByRole("dialog", { name: "Keyboard shortcuts" })).toBeInTheDocument();
  });
});
