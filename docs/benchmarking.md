# Benchmarking

A benchmark runs **all four strategies** on the same questions, documents and parameters.

```bash
make benchmark                      # the number of passes from the settings, 3 by default
make benchmark ARGS="--repeats 10"  # steadier latencies
```

The same benchmark can be started in the Lab. Both write to the same history.

## Protocol

1. The dataset documents go through the normal ingestion pipeline into an isolated index.
2. Three questions run through every strategy as a warm-up. They are not counted.
3. Every question runs through every strategy, in several passes. The order of the strategies
   rotates, so that none always runs first or profits from a warm CPU cache.
4. The query embedding cache is off. Otherwise, whichever strategy came second would get its
   embedding for free.
5. Quality is calculated from the first pass. Later passes check that the rankings are identical and
   report it if they are not.

**Retrieval latency** is the search itself: query embedding, vector search, BM25, fusion and
reranking. **Total latency** adds query preprocessing and loading the passages from the database.
Neither includes generating an answer, since that does not depend on the strategy.

## Is a difference real?

56 questions are few. For every strategy the benchmark therefore reports the average difference to
dense search per question with a 95% confidence interval (paired bootstrap, 10,000 resamples, fixed
seed). If the interval contains 0, the dataset cannot tell which strategy is better, no matter what
the averages look like.

## Output

Every run is stored in the database and exported to `data/benchmarks/<run id>/`:

| File | Content |
|---|---|
| `results.json` | Everything: metrics, latencies, parameters, hardware, versions, all rankings |
| `summary.csv` | One row per metric, one column per strategy |
| `questions.csv` | One row per question and strategy |
| `quality.png`, `latency.png` | Charts |

The run published in the README is in [`benchmark_results/`](benchmark_results/).

## Reproducing the published results

```bash
make install
make benchmark
```

The quality metrics should match the published ones to about three decimals, because models, documents
and questions are the same. Other versions of PyTorch or another processor can change a ranking where
two scores are almost equal. Latencies depend on your hardware; close other programs while measuring.

The example files can be regenerated from their sources:

```bash
backend/.venv/bin/python scripts/build_example_pdfs.py
backend/.venv/bin/python scripts/build_example_dataset.py
```

## Limits of this benchmark

- The documents and questions were written by the author of this project. The questions were fixed
  before the first run and were not changed afterwards, and no parameter was tuned on them, but they
  still reflect one idea of what people ask.
- The corpus is small. With 83 chunks, finding the right one among the first ten is easy. Expect lower
  recall and larger differences on a large library.
- The mix of question types decides the averages. A set with more exact terms favours BM25, one with
  more paraphrases favours dense search. Look at the results by question type.
- It covers English prose and one pair of models. [Experiments](experiments.md) has results on public sets in English,
  French and Arabic, but without the comparison of all four strategies.
