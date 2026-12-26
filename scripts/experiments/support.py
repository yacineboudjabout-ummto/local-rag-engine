"""Can a small local model tell whether a passage supports a sentence?

The statements were written by hand for this test. Each belongs to one passage of an example
document: S states what it says in other words, W changes one detail, N is not mentioned there.
Thresholds are chosen on the first group of documents and reported on the second.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
from fusion import MODEL
from rankings import models

from app.ingestion.extractors import get_extractor
from app.ingestion.pipeline import split
from app.models.settings import ChunkingSettings

NLI = "MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli"
DOCUMENTS = Path(__file__).resolve().parents[2] / "examples" / "documents"

# file, words that identify the passage, statements
TUNE = [
    ("incident-response.md", "SEV1", [
        ("S", "A SEV1 incident must get a first response within 5 minutes."),
        ("S", "During a SEV2 incident, updates are published every hour."),
        ("S", "If you are unsure about the severity, pick the higher one."),
        ("W", "A SEV1 incident must get a first response within 15 minutes."),
        ("W", "SEV3 incidents need an update every 30 minutes."),
        ("N", "SEV1 incidents are reported to the authorities."),
    ]),
    ("incident-response.md", "Rotations last one week", [
        ("S", "On-call shifts change every Tuesday at 10:00 UTC."),
        ("S", "If the primary stays silent for five minutes, the secondary gets the page."),
        ("S", "Someone who was woken at 3 a.m. has the next morning off."),
        ("W", "On-call rotations last two weeks."),
        ("W", "The engineering manager is called first, before the secondary."),
        ("N", "On-call engineers receive extra pay for each page."),
    ]),
    ("incident-response.md", "A written review is mandatory", [
        ("S", "Every SEV2 needs a written review within five working days."),
        ("S", "Reviews do not look for a guilty person."),
        ("W", "Reviews are optional for SEV2 incidents."),
        ("W", "Action items can be shared by several owners."),
        ("N", "Reviews are published on the status page."),
    ]),
    ("networking.md", "Public endpoints accept TLS", [
        ("S", "TLS 1.1 is not accepted by public endpoints."),
        ("S", "Internal certificates are renewed after 16 hours."),
        ("S", "Services talk to each other over mutual TLS."),
        ("W", "Internal certificates are valid for 48 hours."),
        ("W", "Public endpoints accept only TLS 1.3."),
        ("N", "Certificates for customers cost extra."),
    ]),
    ("networking.md", "anycast", [
        ("S", "Traffic from a failed edge location moves away in about 40 seconds."),
        ("S", "There are 23 edge locations."),
        ("W", "An unhealthy location keeps announcing its addresses."),
        ("W", "Traffic moves to the next location after about four minutes."),
        ("N", "Edge locations store customer data permanently."),
    ]),
    ("networking.md", "two independent fibre providers", [
        ("S", "Customers are not affected when one fibre provider fails."),
        ("S", "Replication is slowed down first when a link between regions is lost."),
        ("W", "Replication traffic has the highest priority."),
        ("W", "Regions are connected by a single provider."),
        ("N", "The fibre contracts run for ten years."),
    ]),
]  # fmt: skip
REPORT = [
    ("employee-handbook.md", "28 days of paid vacation", [
        ("S", "Employees get 28 vacation days a year on top of public holidays."),
        ("S", "Unused holidays that were carried over expire at the end of March."),
        ("S", "Fathers can take the same 20 weeks of paid leave as mothers."),
        ("S", "You need a medical certificate from day four of an illness."),
        ("W", "Employees get 25 vacation days a year."),
        ("W", "Up to 10 unused days move to the next year."),
        ("W", "Parental leave has to be taken in one block."),
        ("N", "Employees can take an unpaid sabbatical after five years."),
        ("N", "Vacation requests are approved by the people team."),
    ]),
    ("employee-handbook.md", "one-time budget of 600 euros", [
        ("S", "The company pays up to 600 euros for home office furniture."),
        ("S", "Laptops are replaced every three years."),
        ("S", "An old laptop can be bought for 15 percent of what it cost."),
        ("W", "Receipts for the home office must be handed in within 30 days."),
        ("W", "The budget of 600 euros is paid every year."),
        ("N", "Employees may choose a phone as well."),
    ]),
    ("employee-handbook.md", "Trains are preferred", [
        ("S", "In expensive cities a hotel may cost up to 220 euros per night."),
        ("S", "For a journey of four hours the train is the preferred choice."),
        ("W", "Flights may be booked in business class."),
        ("W", "Receipts are needed for every amount above 20 euros."),
        ("N", "Travel must be booked through an agency."),
    ]),
    ("storage-engine.md", "write-ahead log", [
        ("S", "A write is confirmed when two of three replicas have stored the log record."),
        ("S", "New writes go to another memtable during a flush."),
        ("S", "Incoming writes are slowed down when four frozen memtables are waiting."),
        ("W", "The client is acknowledged once all three replicas have the record."),
        ("W", "A memtable is flushed when it reaches 512 MiB."),
        ("W", "Writes stop completely while a flush runs."),
        ("N", "The write-ahead log is encrypted with a customer key."),
    ]),
    ("storage-engine.md", "known as a tombstone", [
        ("S", "Deleted data takes up space for at least 72 hours."),
        ("S", "Each level is ten times the size of the previous one."),
        ("W", "Space is reclaimed immediately after a deletion."),
        ("W", "Compaction may use 600 MB/s by default."),
        ("N", "Tombstones can be listed with cinderctl."),
    ]),
    ("storage-engine.md", "CRC32C", [
        ("S", "The whole data set is checked for damage every two weeks."),
        ("S", "A damaged block is restored from another replica without manual work."),
        ("S", "A drive with several checksum errors in one day has to be replaced."),
        ("W", "Checksums are verified only by the scrubber."),
        ("W", "The scrubber runs every day."),
        ("N", "Damaged drives are shredded."),
    ]),
]  # fmt: skip


def pairs(groups) -> list[tuple[str, str, str]]:
    embedder = models.embedder(MODEL)
    rows = []
    for file, words, statements in groups:
        extracted = get_extractor("markdown").extract(DOCUMENTS / file)
        _, chunks = split(extracted, embedder, ChunkingSettings())
        text = next(c.text for c in chunks if words in c.text)
        rows += [(text, statement, label) for label, statement in statements]
    return rows


def windows(text: str, size: int) -> list[str]:
    from app.ingestion.chunking import split_sentences

    sentences = [s for line in text.split("\n") for s in split_sentences(line)]
    return [" ".join(sentences[i : i + size]) for i in range(max(1, len(sentences) - size + 1))]


def main() -> None:
    from sentence_transformers import CrossEncoder

    model = CrossEncoder(sys.argv[1] if len(sys.argv) > 1 else NLI, device="cpu")
    names = [model.config.id2label[i].lower() for i in range(3)]
    entail, contradict = names.index("entailment"), names.index("contradiction")

    def probabilities(rows, size: int | None):
        """The passage as a whole, or the best supporting window of ``size`` sentences."""
        result, spent = [], []
        for text, statement, _ in rows:
            started = time.perf_counter()
            parts = [text] + (windows(text, size) if size else [])
            scores = model.predict(
                [(p, statement) for p in parts], apply_softmax=True, show_progress_bar=False
            )
            spent.append((time.perf_counter() - started) * 1000)
            best = scores[np.argmax(scores[:, entail])]
            result.append((float(best[entail]), float(scores[:, contradict].max())))
        return np.array(result), spent

    for size in (None, 1, 2, 3):
        tuned, _ = probabilities(tune := pairs(TUNE), size)
        found, spent = probabilities(report := pairs(REPORT), size)
        good = np.array([r[2] == "S" for r in tune])
        limits = np.linspace(0.05, 0.99, 95)
        limit = max(limits, key=lambda x: ((tuned[:, 0] >= x) == good).mean())
        for name, rows, values in (("tune", tune, tuned), ("report", report, found)):
            said = values[:, 0] >= limit
            by = {k: [bool(v) for v, r in zip(said, rows, strict=True) if r[2] == k] for k in "SWN"}
            print(
                f"window {size} {name:6} limit {limit:.2f}: called supported:",
                ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in by.items()),
                f"accuracy {np.mean(said == np.array([r[2] == 'S' for r in rows])):.2f}",
            )
        print(f"          {np.mean(spent):.0f} ms per sentence")


if __name__ == "__main__":
    main()
