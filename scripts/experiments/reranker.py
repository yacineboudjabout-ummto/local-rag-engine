"""Is the quantised reranker as good as the full one, and how much faster is it?

The authors of the model publish it in 8 bits for ONNX Runtime. Both versions put the same 20
candidates in order. They take turns question by question, so other programs slow both equally.
"""

# ruff: noqa: E501
from __future__ import annotations

import sys
import time

import numpy as np
from fusion import MODEL, rrf
from rankings import Keywords, dense, evaluate, mean, models, versus
from sets import load

from app.retrieval.text import preprocess_query

NAME = "cross-encoder/ms-marco-MiniLM-L6-v2"
FILE = "onnx/model_quint8_avx2.onnx"


class Quantised:
    def __init__(self, threads: int) -> None:
        import onnxruntime
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        self.session = onnxruntime.InferenceSession(
            hf_hub_download(NAME, FILE), options, providers=["CPUExecutionProvider"]
        )
        self.tokenizer = Tokenizer.from_file(hf_hub_download(NAME, "tokenizer.json"))
        self.tokenizer.enable_truncation(512)
        self.tokenizer.enable_padding()
        self.inputs = {item.name for item in self.session.get_inputs()}

    def score(self, query: str, passages: list[str], batch: int = 8) -> list[float]:
        order = sorted(range(len(passages)), key=lambda i: len(passages[i]))
        scores = np.empty(len(passages))
        for start in range(0, len(order), batch):
            part = order[start : start + batch]
            encoded = self.tokenizer.encode_batch([(query, passages[i]) for i in part])
            feed = {
                "input_ids": np.array([e.ids for e in encoded]),
                "attention_mask": np.array([e.attention_mask for e in encoded]),
                "token_type_ids": np.array([e.type_ids for e in encoded]),
            }
            output = self.session.run(None, {k: v for k, v in feed.items() if k in self.inputs})
            scores[part] = output[0].reshape(-1)
        return scores.tolist()


def main() -> None:
    import torch

    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    data = load("scifact")
    questions = data.report[:count]
    keywords = Keywords.build(data.passages)
    merged = [
        [i for i, _ in rrf(a, keywords.search(q.text), 1.0)][:20]
        for a, q in zip(dense(data, data.report, MODEL), questions, strict=False)
    ]
    versions = {"full": models.reranker(NAME), "8 bit": Quantised(torch.get_num_threads())}
    found, spent = {name: [] for name in versions}, {name: [] for name in versions}
    for number, (question, ids) in enumerate(zip(questions, merged, strict=True)):
        text = preprocess_query(question.text).text
        for name in list(versions) if number % 2 else reversed(versions):
            started = time.perf_counter()
            scores = versions[name].score(text, [data.passages[i] for i in ids], 8)
            spent[name].append((time.perf_counter() - started) * 1000)
            found[name].append(sorted(zip(ids, scores, strict=True), key=lambda e: -e[1]))
    results = {name: evaluate(ranking, questions) for name, ranking in found.items()}
    for name in versions:
        print(f"{name:6}", mean(results[name]), f"median {np.median(spent[name]):.0f} ms")
    print("8 bit - full:", versus(results["8 bit"], results["full"]))
    same = [a[0][0] == b[0][0] for a, b in zip(found["full"], found["8 bit"], strict=True)]
    gaps = [
        abs(dict(a)[i] - s)
        for a, b in zip(found["full"], found["8 bit"], strict=True)
        for i, s in b
    ]
    print(
        f"same first passage: {np.mean(same):.3f}, score differs by {np.mean(gaps):.3f}, at most {max(gaps):.3f}"
    )


if __name__ == "__main__":
    main()
