"""Write ``examples/evaluation_dataset/nimbus_handbook.json``.

Questions are kept here as compact tuples because they are easier to review and extend than
JSON. The script fails if a quote does not occur in its document, so labels cannot rot.

Categories
    semantic  worded differently from the document
    keyword   depends on an exact code, command, name or number
    mixed     shares some vocabulary with the document
    multi     needs two passages
"""

# ruff: noqa: E501
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.evaluation.dataset import Dataset  # noqa: E402
from app.ingestion.extractors import get_extractor  # noqa: E402

GATEWAY, STORAGE = "gateway-operations.md", "storage-engine.md"
INCIDENT, DEPLOY = "incident-response.md", "deployment-guide.md"
OBSERVE, CODES = "observability.md", "error-code-reference.md"
RETENTION, SDK = "data-retention.md", "python-sdk.md"
HANDBOOK, NETWORK = "employee-handbook.md", "networking.md"
BILLING, SECURITY = "billing-and-quotas.md", "security-policy.pdf"
DISASTER, APPLIANCE = "disaster-recovery.pdf", "edge-appliance-datasheet.pdf"

# (category, question, expected answer, [(document, quote), ...])
QUESTIONS: list[tuple[str, str, str, list[tuple[str, str]]]] = [
    # ------------------------------------------------------------ semantic
    ("semantic", "Do we stop serving customers when the system that counts their calls goes down?",
     "No. The gateway fails open and lets traffic through without limits.",
     [(GATEWAY, "it lets traffic through without limits")]),
    ("semantic", "Why do idle clients get kicked off, and what should we tell them?",
     "Silent connections are closed after 75 seconds; enable keep-alive probes.",
     [(GATEWAY, "Connections that stay silent are closed after 75 seconds")]),
    ("semantic", "How come disk space is not freed right after I remove something from the database?",
     "Deletion writes a tombstone; compaction reclaims the space after at least 72 hours.",
     [(STORAGE, "Deleting a key only writes a marker, known as a tombstone")]),
    ("semantic", "How do we notice data that has silently gone bad if no one ever opens it?",
     "A scrubber reads the complete data set every 14 days.",
     [(STORAGE, "a scrubber reads the complete data set once every 14 days")]),
    ("semantic", "I was paged in the middle of the night. Do I still have to show up early?",
     "No. Engineers woken between 22:00 and 07:00 take the following morning off.",
     [(INCIDENT, "Engineers who are woken between 22:00 and 07:00 local time")]),
    ("semantic", "Will someone be blamed in the write-up after an outage?",
     "No, reviews are blameless.",
     [(INCIDENT, "Reviews are blameless: they describe what the system allowed to happen")]),
    ("semantic", "Can I ship a new version right before the weekend?",
     "There are no scheduled releases on Fridays.",
     [(DEPLOY, "There are no scheduled releases on Fridays")]),
    ("semantic", "Why must I split removing a database field over several versions?",
     "A rollback does not undo migrations, so each must work with the previous version.",
     [(DEPLOY, "a migration has to be compatible with the version before it")]),
    ("semantic", "What happens if I tag measurements with a customer's identifier?",
     "Each distinct value creates a new time series and can overload the metrics cluster.",
     [(OBSERVE, "Each distinct label value creates a new time series")]),
    ("semantic", "When should a noisy notification be thrown out?",
     "When it led to no action in three consecutive occurrences.",
     [(OBSERVE, "An alert that has not led to any action in three consecutive occurrences")]),
    ("semantic", "A user threw away a file by accident last week. Can they get it back?",
     "Deleted objects stay recoverable for 7 days in the trash.",
     [(RETENTION, "it stays recoverable for 7 days in the trash")]),
    ("semantic", "Is content uploaded by clients used for artificial intelligence?",
     "No, customer objects are not used to train machine learning models.",
     [(RETENTION, "do not use the contents of customer objects to train machine learning")]),
    ("semantic", "How much time off do new mothers and fathers get?",
     "20 weeks of fully paid leave, regardless of gender.",
     [(HANDBOOK, "Parents receive 20 weeks of fully paid leave")]),
    ("semantic", "Could I spend a month working from a beach abroad?",
     "Yes, up to 30 days per calendar year, announced four weeks ahead.",
     [(HANDBOOK, "Working from another country is possible for up to 30 days")]),
    ("semantic", "Can I log in to a production machine directly to look around?",
     "No. The session broker opens a recorded shell after a second person approves.",
     [(NETWORK, "Direct SSH access to servers does not exist")]),
    ("semantic", "My notebook was taken on the train. What now?",
     "Report it immediately by calling the security hotline; it is wiped remotely.",
     [(SECURITY, "Report a lost or stolen device immediately")]),
    ("semantic", "Are staff made to choose a new passphrase every few months?",
     "No, only when there are signs that it has become known to others.",
     [(SECURITY, "We do not force regular changes")]),
    ("semantic", "How do we make sure an attacker who takes over an admin account cannot destroy all "
     "our safety copies?",
     "One monthly copy cannot be changed or deleted for 12 months, even by administrators.",
     [(DISASTER, "storage that cannot be changed or deleted for 12 months")]),
    ("semantic", "Is it better to wait until we are sure a location is really gone before switching?",
     "No, waiting for certainty is the most common mistake.",
     [(DISASTER, "Waiting for certainty is the most common mistake")]),
    ("semantic", "Which box can I hang up in a quiet office?",
     "The NX-200: it is fanless and can be mounted on a wall.",
     [(APPLIANCE, "The fanless case makes no noise and can be mounted on a wall")]),
    ("semantic", "Does hitting my budget cap take my public site down?",
     "No, new uploads are refused but downloads continue.",
     [(BILLING, "At 100 percent new uploads are refused while downloads continue to work")]),
    ("semantic", "Why does storing lots of small files cost more than expected?",
     "Objects smaller than 128 KB are counted as 128 KB.",
     [(BILLING, "Objects smaller than 128 KB are counted as 128 KB")]),
    # ------------------------------------------------------------- keyword
    ("keyword", "What does CND-1115 mean?",
     "The node is read-only because less than 5 percent of its disk is free.",
     [(CODES, "CND-1115: The node is in read-only mode")]),
    ("keyword", "GW-409",
     "Two requests used the same idempotency key with different bodies.",
     [(CODES, "GW-409: Two requests used the same idempotency key with different bodies")]),
    ("keyword", "IDN-508 account locked",
     "The second factor was rejected five times; the account is locked for 30 minutes.",
     [(CODES, "IDN-508: The second factor was rejected five times in a row")]),
    ("keyword", "BIL-309 invoice",
     "The invoice is locked because it was sent to the tax authority.",
     [(CODES, "BIL-309: The invoice is locked")]),
    ("keyword", "DPL-210",
     "The service has reached its limit of one concurrent rollout.",
     [(CODES, "DPL-210: The service has reached its limit of concurrent rollouts")]),
    ("keyword", "gateway_upstream_pool_wait_seconds threshold",
     "Anything above 0.2 means requests are queuing for a connection.",
     [(GATEWAY, "Check gateway_upstream_pool_wait_seconds; anything above 0.2")]),
    ("keyword", "gwctl drain",
     "It stops new connections and waits up to 120 seconds for existing ones.",
     [(GATEWAY, "Before maintenance, run gwctl drain")]),
    ("keyword", "block_cache_ratio maximum",
     "Values above 0.6 are not supported.",
     [(STORAGE, "Raising block_cache_ratio above 0.6")]),
    ("keyword", "part number 910-0450-02",
     "It is the NX-450.",
     [(APPLIANCE, "The part number is 910-0450-02")]),
    ("keyword", "NX-400 power consumption",
     "350 watts in normal operation and 480 watts at most.",
     [(APPLIANCE, "Its power consumption is 350 watts in normal operation")]),
    ("keyword", "What is port 7400 used for?",
     "Replication between Cinder nodes.",
     [(NETWORK, "7400 | Replication between Cinder nodes")]),
    ("keyword", "netprobe",
     "It checks name resolution, policies, the TLS handshake and latency.",
     [(NETWORK, "Start with netprobe")]),
    ("keyword", "ReplicaLagHigh",
     "It fires when a storage replica is more than 90 seconds behind its leader.",
     [(OBSERVE, "ReplicaLagHigh fires when a storage replica is more than 90 seconds")]),
    ("keyword", "put_file removed",
     "Version 3 removed put_file; use upload instead.",
     [(SDK, "Version 3 removed the method put_file")]),
    ("keyword", "resume_upload",
     "Interrupted uploads can be continued for up to 24 hours.",
     [(SDK, "An interrupted upload can be continued with client.resume_upload")]),
    ("keyword", "AES-256-GCM",
     "Customer data is encrypted at rest with AES-256-GCM.",
     [(SECURITY, "Customer data is encrypted at rest with AES-256-GCM")]),
    # --------------------------------------------------------------- mixed
    ("mixed", "How long are audit logs of administrators kept?",
     "7 years.",
     [(RETENTION, "Audit logs of administrative actions | 7 years")]),
    ("mixed", "How often are the master encryption keys rotated?",
     "Every 90 days.",
     [(SECURITY, "Master keys are rotated every 90 days")]),
    ("mixed", "How quickly does somebody have to react to a SEV2?",
     "Within 15 minutes.",
     [(INCIDENT, "SEV2 | A major feature is unavailable or very slow for many customers")]),
    ("mixed", "What makes the canary stop a rollout?",
     "An error rate 0.5 points higher or a 99th percentile latency 20 percent worse.",
     [(DEPLOY, "The rollout stops by itself if the canary's error rate")]),
    ("mixed", "How much does the Business plan cost per month?",
     "390 euros.",
     [(BILLING, "Business | 390 euros")]),
    ("mixed", "Where does the Python client look for the API key?",
     "Constructor, NIMBUS_API_KEY, ~/.nimbus/credentials, metadata service.",
     [(SDK, "The client looks for credentials in this order")]),
    ("mixed", "What does an amber status light on the appliance mean?",
     "It has been without a connection for more than an hour.",
     [(APPLIANCE, "Amber means that the appliance has been without a connection")]),
    ("mixed", "What is the hotel limit per night on business trips?",
     "160 euros, or 220 euros in high-cost cities.",
     [(HANDBOOK, "Hotels are reimbursed up to 160 euros per night")]),
    ("mixed", "How much downtime does the availability target of the object API allow?",
     "About 22 minutes per month at 99.95 percent.",
     [(OBSERVE, "The object API promises 99.95 percent availability")]),
    ("mixed", "How fast must critical vulnerabilities be fixed?",
     "Within 48 hours.",
     [(SECURITY, "Critical vulnerabilities are fixed within 48 hours")]),
    ("mixed", "When is the disaster failover rehearsed?",
     "Twice a year, in April and October.",
     [(DISASTER, "The complete failover is rehearsed twice a year")]),
    ("mixed", "Which TLS versions do public endpoints accept?",
     "TLS 1.2 and TLS 1.3.",
     [(NETWORK, "Public endpoints accept TLS 1.2 and TLS 1.3 only")]),
    # --------------------------------------------------------------- multi
    ("multi", "A deployment fails because of the image signature. Which code is shown and what is "
     "the usual reason?",
     "DPL-203; somebody pushed an image by hand instead of using the pipeline.",
     [(DEPLOY, "Unsigned images are rejected by the cluster with the admission error DPL-203"),
      (CODES, "DPL-203: The image signature is missing or invalid")]),
    ("multi", "What happens when a storage block fails its checksum, and when should the drive be "
     "replaced?",
     "CND-1107 is reported and repaired from a replica; replace after two errors in a day.",
     [(STORAGE, "A block that fails verification is reported as CND-1107"),
      (CODES, "CND-1107: A block failed its checksum")]),
    ("multi", "How should a client behave when it is rate limited, and what does the Python SDK do "
     "by itself?",
     "Wait for Retry-After plus jitter; the SDK retries up to four times with backoff.",
     [(GATEWAY, "Rejected responses carry a Retry-After header in whole seconds"),
      (SDK, "The client repeats failed calls up to four times with exponential backoff")]),
    ("multi", "What happens to an account when payments keep failing?",
     "14 days of grace, then read-only, then closed 60 days later.",
     [(BILLING, "When the grace period ends without payment, the account becomes read-only"),
      (CODES, "BIL-301: The payment method was declined")]),
    ("multi", "How do we move traffic to another region and how long may the object API be down?",
     "Revoke the lease, promote the replica, change anycast; at most 1 hour of downtime.",
     [(DISASTER, "promote the replica in the partner region with the command"),
      (DISASTER, "Object API 1 hour 5 minutes")]),
    ("multi", "What deletes an object for good, and can a court order stop it?",
     "Trash for 7 days, backups for 35 more; a legal hold overrides every schedule.",
     [(RETENTION, "it disappears from the last backup 35 days later"),
      (RETENTION, "A hold overrides every deletion schedule in this document")]),
]  # fmt: skip


def words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def main() -> None:
    documents = sorted({name for *_, evidence in QUESTIONS for name, _ in evidence})
    contents: dict[str, list[tuple[int | None, str]]] = {}
    for name in documents:
        path = ROOT / "examples" / "documents" / name
        extracted = get_extractor("pdf" if path.suffix == ".pdf" else "markdown").extract(path)
        pages: dict[int | None, list[str]] = {}
        for block in extracted.blocks:
            pages.setdefault(block.page_number, []).append(block.text)
        contents[name] = [(page, words(" ".join(texts))) for page, texts in pages.items()]

    questions = []
    counters: dict[str, int] = {}
    for category, question, answer, evidence in QUESTIONS:
        counters[category] = counters.get(category, 0) + 1
        located = []
        for name, quote in evidence:
            pages_found = [page for page, text in contents[name] if words(quote) in text]
            if len(pages_found) != 1:
                sys.exit(f"{name}: quote found {len(pages_found)} times: {quote}")
            item: dict[str, object] = {"document": name, "quote": quote}
            if pages_found[0] is not None:
                item["page"] = pages_found[0]
            located.append(item)
        questions.append(
            {
                "id": f"{category}-{counters[category]:02d}",
                "category": category,
                "question": question,
                "evidence": located,
                "expected_answer": answer,
            }
        )
    dataset = {
        "name": "Nimbus handbook",
        "version": "1.0",
        "description": "Questions about 14 documents of a fictional cloud storage company. "
        "Written for this project; no real company, person or product is described.",
        "documents": documents,
        "questions": questions,
    }
    Dataset.model_validate(dataset)
    target = ROOT / "examples" / "evaluation_dataset" / "nimbus_handbook.json"
    target.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(questions)} questions {counters} over {len(documents)} documents")


if __name__ == "__main__":
    main()
