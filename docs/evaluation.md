# Evaluation

An evaluation measures **one strategy in depth**: retrieval quality, time per stage and, if a
language model is configured, the generated answers. To compare strategies, use the
[benchmark](benchmarking.md).

```bash
make evaluate ARGS="--strategy hybrid_rerank"
```

The dataset gets its own in-memory index. Your library is neither searched nor changed.

## Dataset

`examples/evaluation_dataset/nimbus_handbook.json` contains 56 questions about 14 documents of a
fictional company.

| Type | Questions | Purpose |
|---|---|---|
| `semantic` | 22 | Deliberately avoids the document's words |
| `keyword` | 16 | Depends on an exact code, command, name or number |
| `mixed` | 12 | Shares some words with the document |
| `multi` | 6 | Needs two passages |

### Ground truth is a quote

Labels are short quotes from the documents and not chunk ids. Ids change with the chunk size, which
would make old labels wrong without anyone noticing. When a run starts, every quote is located in
the current chunks:

1. All chunks that contain the quote are relevant. Overlapping chunks can both contain it.
2. If a chunk boundary cuts the quote, chunks that hold at least half of it are relevant.
3. If it is not found at all, the run stops with an error. A broken label never counts as a miss.

### Your own dataset

Under Lab, "Test questions" makes one from your library: choose a document, mark the sentence that contains the answer
and write the question. The quote is checked when it is saved. The result is an ordinary file in `data/evaluation/`
with a copy of the documents beside it, so later changes to the library do not affect it.

You can also write it by hand. Put a JSON file of the same form into `data/evaluation/`, with its documents next to it, and pass
its name: `make evaluate ARGS="--dataset my_dataset"`.

## Retrieval metrics

`R` is the set of relevant chunks of a question and `top_k` the first k results. All values are
averaged over the questions.

| Metric | Definition |
|---|---|
| Recall@k | `\|R ∩ top_k\| / \|R\|`. With two relevant chunks, Recall@1 cannot exceed 0.5. |
| Precision@k | `\|R ∩ top_k\| / k`. With one relevant chunk, Precision@10 cannot exceed 0.1. |
| Hit rate@k | 1 if `top_k` contains any relevant chunk, else 0 |
| MRR@10 | 1 / rank of the first relevant chunk, or 0 if it is not among the first 10 |
| NDCG@10 | `DCG / IDCG` with `DCG = Σ rel_i / log2(i + 1)` and binary relevance |
| Context precision | Average of Precision@i over the ranks i that hold a relevant chunk, within the passages given to the model |
| Context recall | Share of the evidence quotes covered by the passages given to the model. Overlapping chunks count once. |

The implementations are in `backend/app/evaluation/metrics.py`. The tests compare them with values
calculated by hand. A metric that is not defined, such as recall without a relevant chunk, raises an
error instead of returning 0.

## Faithfulness

For a sample spread evenly over the dataset (10 questions by default), the configured model answers
from the retrieved passages exactly as in the chat. The answer is split into sentences, and a judge
model decides for each one whether the passages support it:

```
faithfulness = supported statements / all statements
```

### Checking the judge

The first version let the judge split the answer itself. With `llama3.2:1b` it reported 0.96, but the
details showed that the model had listed sentences from the passages instead of the answer, and had
approved an answer that was wrong. Two things changed:

- **The program splits the answer**, so the judge cannot choose easier statements.
- **Every request contains control statements**: a sentence from the passages, which is supported, and one
  from a document that is not among them, which is not. If the judge gets fewer than 80% of the controls
  right over the whole run, no faithfulness is reported. Guessing gives about 50%.

`llama3.2:1b` got 7 of 18 controls right and is therefore rejected. "Judge model" in Settings selects a
different, larger model on the same server for judging only. Whether a particular model passes is shown
after each run.

**Faithfulness is an estimate and not ground truth**, even with a judge that passes.

- The judge is a language model and makes mistakes, small local models more than large ones.
- Without a separate judge model, the model judges its own answers, which tends to be lenient.
- The controls are easier than real statements. Passing them is necessary, not sufficient.
- Supported does not mean correct or complete. It only means that the passages say so.
- Ten answers are a small sample.

If no model is configured, the server is unreachable or the judge's reply cannot be read, the result
is "not measured" together with the reason. No value is filled in. Answers in which the model says
that the documents do not contain the information are counted separately and not judged.

## Declining questions

Small models answer unrelated questions from memory and attach a citation, whatever the prompt says.
`llama3.2:1b` answered "Who won the football world cup in 1998?" with a citation to the gateway manual. The
model is therefore only asked if the best passage reaches a minimum reranker score ("Relevance limit" in
Settings).

The default of −10.5 was chosen by comparing the 56 questions of the dataset with 20 unrelated ones:

| Limit | Answerable questions declined | Unrelated questions declined |
|---|---|---|
| −11 | 1 of 56 | 14 of 20 |
| **−10.5** | **2 of 56** | **18 of 20** |
| −10 | 2 of 56 | 19 of 20 |
| −9 | 4 of 56 | 20 of 20 |
| −8 | 8 of 56 | 20 of 20 |

The value belongs to `ms-marco-MiniLM-L6-v2` and was chosen on this small set, so check it on your own
documents. It is used only for that reranker and only for questions in English: the model gives every French or
Arabic question a low score, which says nothing about the documents. Other rerankers have no limit until you enter
one. It has no effect on strategies without reranking. It
does not influence the retrieval metrics or the benchmark.

This was checked with version 1.0 and a real model. Version 2.0 did not change the English prompt.

## Latency

Times are measured with a monotonic clock around each stage. Queries are embedded anew every time;
the cache that speeds up repeated questions in normal use is switched off. The first question runs
once before the measurement so that loading the models is not counted.
