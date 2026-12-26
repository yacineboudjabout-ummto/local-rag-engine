# Retrieval experiments

Ideas that sounded good were measured before they became part of version 2.0. Most of them did not help, and they are
listed here with their numbers. The scripts are in [`scripts/experiments/`](../scripts/experiments/):

```bash
cd scripts/experiments && ../../backend/.venv/bin/python fusion.py
```

They download the public question sets once into `.cache/experiments/`. All values were measured on 26 December 2026 with
the application's own code.

## Rules

- **Tuning and reporting never share questions.** Every value was chosen on one half and reported on the other. The
  halves are split by article, or by the publisher of the set.
- **An interval decides, not an average.** Differences are per question with a 95% interval (paired bootstrap). If it
  contains 0, the set cannot tell which version is better.
- **A change becomes the default only if it is better, or equal and cheaper.**

| Set | Language | Passages | Questions tuned on / reported on |
|---|---|---|---|
| [SciFact](https://github.com/allenai/scifact) (BEIR) | English | 5,183 | 809 / 300 |
| [XQuAD](https://github.com/google-deepmind/xquad) | Arabic, English | 240 | 612 / 578 |
| [PIAF](https://huggingface.co/datasets/AgentPublic/piaf) | French | 761 | 2,025 / 1,810 |

In XQuAD and PIAF the questions were written while looking at the passage, so they share many words with it. This
flatters keyword search. SciFact contains scientific claims and is the hardest of the three.

## Kept

### Models for several languages

`multilingual-e5-small` with `mmarco-mMiniLMv2-L12-H384-v1` instead of the English pair. Nothing was tuned. MRR@10 on the
reporting half (600 questions of PIAF):

| Questions and documents | BM25 | Hybrid, English model | Hybrid, multilingual model | Difference (95%) |
|---|---|---|---|---|
| Arabic, about Arabic text | 0.930 | 0.347 | **0.946** | +0.599 (0.574 to 0.624) |
| Arabic, about English text | 0.060 | 0.065 | **0.786** | +0.721 (0.692 to 0.750) |
| French, about French text | 0.767 | 0.670 | **0.790** | +0.120 (0.095 to 0.145) |
| English (SciFact) | 0.639 | 0.679 | 0.673 | −0.006 (−0.027 to +0.014) |

An English model is worse than none for Arabic: fusion mixes its useless ranking with the good one of BM25. The
application therefore counts the documents that are not in English and says so in the library and in Settings. English
stays the default because its vectors alone are better for English (MRR@10 0.682 against 0.645, difference 0.037, 95% interval 0.005 to
0.068), and its models are a quarter of the size.

With the second model, as the application searches by default, on the first 80 questions of each set:

| Questions and documents | English models | Multilingual models | Difference (95%) | Time for 20 candidates |
|---|---|---|---|---|
| Arabic, about Arabic text | 0.181 | **0.954** | +0.773 (0.701 to 0.839) | 1,083 and 1,287 ms |
| Arabic, about English text | 0.048 | **0.849** | +0.801 (0.726 to 0.866) | 667 and 1,169 ms |
| French, about French text | 0.791 | **0.925** | +0.134 (0.060 to 0.213) | 509 and 932 ms |

The times were measured while other programs were running, so only their ratio means something: 1.2 to 1.8. Whether the
second model helps differs: it improved French (0.863 to 0.925) and did nothing for Arabic (0.978 to 0.954).

### French and Arabic word forms

BM25 now ignores French and Arabic stopwords and accents, and treats common forms of a word as one.

| Set | MRR@10 before | after | Difference (95%) |
|---|---|---|---|
| French (PIAF) | 0.725 | 0.748 | +0.023 (0.014 to 0.032) |
| Arabic (XQuAD) | 0.889 | 0.930 | +0.041 (0.023 to 0.059) |
| English (SciFact) | 0.639 | 0.639 | unchanged by design |

The stemmers of Snowball were not better on the tuning half, so there is no new dependency.

## Not kept

### A quantised reranker

The authors of the reranker also publish it in 8 bits (23 MB) for ONNX Runtime. On 40 SciFact questions with 20 candidates
each, both versions took turns: median 996 ms for the full model and 940 ms for the small one. MRR@10 differed by +0.019
(0.000 to +0.054). 6% is not worth a second way to run a model. The processor, a Ryzen 5 5625U, has no special
instructions for 8-bit networks; on one that has, the result may be different.

### Fusion that adapts to the question

In the published benchmark, fusion alone was behind dense search. Five ideas were tuned on 809 SciFact questions:
other weights, averaging scaled scores, trusting BM25 only as far as it finds the words of the question, a special case
for questions with codes, and a combination. All of them won on the tuning half. On the reporting half none is
certain:

| Fusion | MRR@10 | Difference to plain RRF (95%) | Recall@10 |
|---|---|---|---|
| **RRF, equal weights** | 0.679 | | 0.863 |
| RRF, BM25 at half weight | 0.680 | +0.001 (−0.009 to +0.011) | 0.847 |
| Averaged scores, 30% BM25 | 0.693 | +0.014 (−0.006 to +0.035) | 0.863 |
| Weight by words found | 0.687 | +0.009 (−0.005 to +0.023) | 0.850 |
| Full weight only for codes | 0.684 | +0.005 (−0.002 to +0.013) | 0.854 |
| Averaged scores by words found | 0.697 | +0.018 (−0.003 to +0.039) | 0.843 |

Averaging scaled scores is the most promising. It is not used, because the gain is not certain and the reranker puts the
candidates in a new order anyway. The Lab lets you change the weights for your own documents.

### The neighbours of a passage

Should the language model also read the passages before and after a hit? Both ways of filling the context got the same
number of tokens. The value is the share of questions whose answer is somewhere in the context, on 48 English
articles in 229 chunks:

| Context | More hits | Hits with neighbours | Difference (95%) |
|---|---|---|---|
| 600 tokens, hybrid | **0.984** | 0.950 | −0.035 (−0.050 to −0.021) |
| 1,100 tokens, hybrid | 0.993 | 0.988 | −0.005 (−0.012 to 0.000) |
| 2,000 tokens, hybrid | **1.000** | 0.993 | −0.007 (−0.014 to −0.002) |
| 600 tokens, reranked | **0.995** | 0.984 | −0.010 (−0.021 to −0.002) |

The next hit is more useful than the neighbour of the last one. The limit of this test: it shows whether the answer is in
the context, not whether a model writes a better answer with more of the surrounding text.

### Checking whether a citation supports its sentence

A small language inference model (`multilingual-MiniLMv2-L6-mnli-xnli`) compared 71 hand-written statements with
passages: some supported, some slightly wrong, some not in the passage at all. Limits were set on 33 of them. On the
other 38:

| The statement is really | "supported" | "unclear" | "not supported" |
|---|---|---|---|
| supported (17) | 10 | 6 | 1 |
| slightly wrong (14) | 1 | 6 | 7 |
| not in the passage (7) | 0 | 7 | 0 |

Half of the statements stay unclear, and of the 19 verdicts 2 are wrong. A mark beside a sentence looks like
proof, so an unreliable one is worse than none. Each sentence also took about 0.4 s. The application keeps the
check it can guarantee, that a citation points to a passage that was found, and says that it is not more than that.
The statements were written by the author, so these numbers are an indication and not a benchmark.
