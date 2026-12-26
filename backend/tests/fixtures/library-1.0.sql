BEGIN TRANSACTION;
CREATE TABLE chunks (
	row_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	id VARCHAR(48) NOT NULL, 
	document_id VARCHAR(32) NOT NULL, 
	chunk_index INTEGER NOT NULL, 
	page_number INTEGER, 
	section TEXT, 
	text TEXT NOT NULL, 
	token_count INTEGER NOT NULL, 
	metadata JSON NOT NULL, 
	UNIQUE (document_id, chunk_index), 
	UNIQUE (id), 
	FOREIGN KEY(document_id) REFERENCES documents (id) ON DELETE CASCADE
);
INSERT INTO "chunks" VALUES(1,'doc_74b71421e35e_00000','doc_74b71421e35e',0,1,'Information Security Policy','This policy applies to all employees, contractors and systems of Nimbus. Exceptions are granted by the security team in writing and expire after six months at the latest.

Access control

Access follows the principle of least privilege. People get the permissions that their current task needs and nothing in reserve. Managers review the permissions of their team every quarter and remove what is no longer used.

Administrative rights are never permanent. An engineer requests elevation, a colleague approves it, and the rights disappear on their own after four hours. All commands issued during that time are recorded.

Every account requires a hardware security key as second factor. Codes sent by text message are not accepted, because phone numbers can be hijacked.',143,'{"content": ["paragraph"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(2,'doc_74b71421e35e_00001','doc_74b71421e35e',1,1,'Information Security Policy > Passwords','Passwords must have at least 14 characters. We do not force regular changes, since that leads to weak and predictable variations. A password is changed only when there are signs that it has become known to others.

Shared credentials belong in the team vault. Storing them in chat messages, wikis or source code is a violation of this policy even if the repository is private.

Encryption keys

Customer data is encrypted at rest with AES-256-GCM. Each object has its own data key, and data keys are wrapped by a master key that',112,'{"content": ["paragraph"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(3,'doc_74b71421e35e_00002','doc_74b71421e35e',2,2,'Information Security Policy > Encryption keys','never leaves the hardware security module.

Master keys are rotated every 90 days. Rotation only wraps the data keys again and does not rewrite the stored objects, so it finishes within minutes and customers do not notice it.

Signing keys for software releases are held by three custodians in different countries. Two of the three have to be present to use them.',72,'{"content": ["paragraph"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(4,'doc_74b71421e35e_00003','doc_74b71421e35e',3,2,'Information Security Policy > Data classification','Information falls into four classes. Public information may be shared freely. Internal information is meant for employees. Confidential information, such as contracts and salaries, is limited to named groups. Restricted information covers customer content and encryption keys and may only be processed on production systems.

If a document has no label, treat it as confidential.',64,'{"content": ["paragraph"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(5,'doc_74b71421e35e_00004','doc_74b71421e35e',4,2,'Information Security Policy > Devices','Laptops use full disk encryption and lock after five minutes without activity. Security updates are installed within 7 days, or within 24 hours if the flaw is already being exploited.

Report a lost or stolen device immediately, at any hour, by calling the security hotline. The device is then wiped remotely. Nobody is punished for reporting a loss; hiding one is a serious matter.',75,'{"content": ["paragraph"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(6,'doc_74b71421e35e_00005','doc_74b71421e35e',5,2,'Information Security Policy > Vulnerability management','Findings are rated with CVSS. Critical vulnerabilities are fixed within 48 hours, high ones within 14 days and medium ones within 60 days. Dependencies are scanned with every build, and a build with a critical finding cannot be released.

External researchers can report problems through the bug bounty programme. Rewards range from 200 to 15,000 euros. We confirm every report within two working days and do not take legal action against people who follow the rules of the programme.',94,'{"content": ["paragraph"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(7,'doc_74b71421e35e_00006','doc_74b71421e35e',6,3,'Information Security Policy > Suppliers','Suppliers that handle confidential or restricted information are assessed before the contract is signed and once a year after that. A supplier has to inform us about a breach within 24 hours.

Training

New employees complete the security course within their first two weeks. Simulated phishing messages are sent every month. People who click on one get a short explanation and no reprimand.',71,'{"content": ["paragraph"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(8,'doc_17259b802f0d_00000','doc_17259b802f0d',0,NULL,'Error Code Reference','Every error returned by a Nimbus service has a stable code. The prefix names the component and the number identifies the condition.',26,'{"content": ["paragraph"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(9,'doc_17259b802f0d_00001','doc_17259b802f0d',1,NULL,'Error Code Reference > Gateway codes','- GW-401: The API key is missing, malformed or revoked. The client must not retry with the same key.
- GW-403: The key is valid but does not have the scope required by the endpoint. Add the scope in the console.
- GW-409: Two requests used the same idempotency key with different bodies. Generate a new key for each distinct operation.
- GW-413: The request body exceeds 5 GiB. Use a multipart upload for larger objects.
- GW-429: The rate limit was exceeded. Wait for the time given in the Retry-After header.
- GW-502: The upstream service closed the connection before answering. Safe to retry for idempotent calls.
- GW-504: The upstream service did not start to answer in time. The operation may still have succeeded, so check before repeating it.',197,'{"content": ["list"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(10,'doc_17259b802f0d_00002','doc_17259b802f0d',2,NULL,'Error Code Reference > Storage codes','- CND-1101: The object does not exist or has been deleted.
- CND-1104: The write quorum was not reached because fewer than two replicas are available. The write was not applied.
- CND-1107: A block failed its checksum. The data is repaired from another replica and the read is retried transparently.
- CND-1110: The partition is moving to another node. Retry after 200 milliseconds.
- CND-1115: The node is in read-only mode because less than 5 percent of its disk is free.',127,'{"content": ["list"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(11,'doc_17259b802f0d_00003','doc_17259b802f0d',3,NULL,'Error Code Reference > Deployment codes','- DPL-201: The manifest references a configuration key that does not exist.
- DPL-203: The image signature is missing or invalid.
- DPL-207: The rollout was stopped by the canary analysis.
- DPL-210: The service has reached its limit of concurrent rollouts, which is one.',68,'{"content": ["list"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(12,'doc_17259b802f0d_00004','doc_17259b802f0d',4,NULL,'Error Code Reference > Billing codes','- BIL-301: The payment method was declined. The account keeps working for a grace period of 14 days.
- BIL-304: The account is suspended. Data can be read but not written.
- BIL-309: The invoice is locked because it has already been sent to the tax authority.',66,'{"content": ["list"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
INSERT INTO "chunks" VALUES(13,'doc_17259b802f0d_00005','doc_17259b802f0d',5,NULL,'Error Code Reference > Identity codes','- IDN-501: The single sign-on assertion has expired. The clocks of the identity provider and Nimbus differ by more than 3 minutes.
- IDN-504: The user belongs to no group that is mapped to a role.
- IDN-508: The second factor was rejected five times in a row. The account is locked for 30 minutes.',78,'{"content": ["list"], "embedding_model": "BAAI/bge-small-en-v1.5"}');
CREATE TABLE documents (
	id VARCHAR(32) NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	file_type VARCHAR(16) NOT NULL, 
	stored_path TEXT NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	title TEXT, 
	status VARCHAR(16) NOT NULL, 
	stage VARCHAR(32), 
	progress FLOAT NOT NULL, 
	error TEXT, 
	page_count INTEGER, 
	chunk_count INTEGER NOT NULL, 
	token_count INTEGER NOT NULL, 
	embedding_model VARCHAR(200), 
	metadata JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	indexed_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (content_hash)
);
INSERT INTO "documents" VALUES('doc_74b71421e35e','security-policy.pdf','74b71421e35ec8d456961663a68cf3b7e74e71da76b2e402f26384c01b5bb97d','pdf','doc_74b71421e35e.pdf',90827,'Information Security Policy','ready',NULL,1.0,NULL,3,7,631,'BAAI/bge-small-en-v1.5','{"author": "Nimbus Security Team", "subject": "Policy", "producer": "PyMuPDF", "creationDate": "D:20250110090000Z", "characters": 3232, "chunk_size": 220}','2026-12-25 22:20:10.924331','2026-12-25 22:20:15.047318','2026-12-25 22:20:15.047314');
INSERT INTO "documents" VALUES('doc_17259b802f0d','error-code-reference.md','17259b802f0dfc45a7b467985433eb0eda74ef76ed8c4831df70128cce4b03e6','markdown','doc_17259b802f0d.md',2399,'Error Code Reference','ready',NULL,1.0,NULL,NULL,6,562,'BAAI/bge-small-en-v1.5','{"characters": 2182, "chunk_size": 220}','2026-12-25 22:20:10.926613','2026-12-25 22:20:15.374646','2026-12-25 22:20:15.374642');
CREATE TABLE query_log (
	id INTEGER NOT NULL, 
	kind VARCHAR(16) NOT NULL, 
	strategy VARCHAR(32) NOT NULL, 
	retrieval_ms FLOAT NOT NULL, 
	total_ms FLOAT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "query_log" VALUES(1,'search','hybrid_rerank',4.73846466000395594e+02,4.73846466000395594e+02,'2026-12-25 22:20:15.854461');
CREATE TABLE runs (
	id VARCHAR(32) NOT NULL, 
	kind VARCHAR(16) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	progress FLOAT NOT NULL, 
	message TEXT, 
	error TEXT, 
	dataset VARCHAR(200) NOT NULL, 
	config JSON NOT NULL, 
	result JSON, 
	created_at DATETIME NOT NULL, 
	finished_at DATETIME, 
	PRIMARY KEY (id)
);
INSERT INTO "runs" VALUES('79eb08cd2f35','evaluation','completed',1.0,NULL,NULL,'mini','{"strategy": "hybrid_rerank", "dataset_version": "1", "settings": {"embedding": {"model": "BAAI/bge-small-en-v1.5", "batch_size": 32}, "reranker": {"model": "cross-encoder/ms-marco-MiniLM-L6-v2", "batch_size": 8}, "chunking": {"chunk_size": 220, "chunk_overlap": 40}, "retrieval": {"dense_top_k": 30, "bm25_top_k": 30, "rrf_k": 60, "dense_weight": 1.0, "bm25_weight": 1.0, "rerank_candidates": 20, "final_top_k": 7, "strategy": "hybrid_rerank"}, "llm": {"provider": "openai", "model": "kept-model", "base_url": "http://127.0.0.1:8080/v1", "temperature": 0.1, "max_tokens": 768, "context_window": 4096, "stream": true, "timeout_seconds": 180, "min_relevance": -10.5}, "evaluation": {"k_values": [1, 3, 5, 10], "faithfulness_enabled": true, "max_generated_answers": 10, "judge_model": "", "benchmark_repeats": 3}}}','{"strategy": "hybrid_rerank", "metrics": {"recall@1": 1.0, "precision@1": 1.0, "hit_rate@1": 1.0, "recall@3": 1.0, "precision@3": 0.3333333333333333, "hit_rate@3": 1.0, "recall@5": 1.0, "precision@5": 0.2, "hit_rate@5": 1.0, "recall@10": 1.0, "precision@10": 0.1, "hit_rate@10": 1.0, "mrr": 1.0, "ndcg@10": 1.0, "context_precision": 1.0, "context_recall": 1.0}, "by_category": {"keyword": {"recall@1": 1.0, "precision@1": 1.0, "hit_rate@1": 1.0, "recall@3": 1.0, "precision@3": 0.3333333333333333, "hit_rate@3": 1.0, "recall@5": 1.0, "precision@5": 0.2, "hit_rate@5": 1.0, "recall@10": 1.0, "precision@10": 0.1, "hit_rate@10": 1.0, "mrr": 1.0, "ndcg@10": 1.0, "context_precision": 1.0, "context_recall": 1.0, "questions": 1}, "semantic": {"recall@1": 1.0, "precision@1": 1.0, "hit_rate@1": 1.0, "recall@3": 1.0, "precision@3": 0.3333333333333333, "hit_rate@3": 1.0, "recall@5": 1.0, "precision@5": 0.2, "hit_rate@5": 1.0, "recall@10": 1.0, "precision@10": 0.1, "hit_rate@10": 1.0, "mrr": 1.0, "ndcg@10": 1.0, "context_precision": 1.0, "context_recall": 1.0, "questions": 1}}, "latency_ms": {"bm25": {"mean": 0.10881600019274629, "std": 0.022401143234471486, "p50": 0.10881600019274629, "p95": 0.12307200045142963, "samples": 2}, "embed_query": {"mean": 18.61445750000712, "std": 1.4338492106160639, "p50": 18.61445750000712, "p95": 19.526953550030157, "samples": 2}, "fusion": {"mean": 0.0334179999299522, "std": 0.0013958281730307356, "p50": 0.0334179999299522, "p95": 0.03430629953982134, "samples": 2}, "load_chunks": {"mean": 1.190588000099524, "std": 0.040183463657550406, "p50": 1.190588000099524, "p95": 1.2161605997789593, "samples": 2}, "preprocess": {"mean": 0.053792000016983366, "std": 0.002578111070260524, "p50": 0.053792000016983366, "p95": 0.05543269985537336, "samples": 2}, "rerank": {"mean": 296.27899599972807, "std": 9.655254597833247, "p50": 296.27899599972807, "p95": 302.4235623999175, "samples": 2}, "vector_search": {"mean": 0.07995100031621405, "std": 0.0027633730170413813, "p50": 0.07995100031621405, "p95": 0.08170960013558215, "samples": 2}, "retrieval_total": {"mean": 316.5609760003463, "std": 8.158870984697247, "p50": 316.5609760003463, "p95": 321.7532497004413, "samples": 2}}, "generation": {"status": "unavailable", "reason": "No LLM server is reachable at http://127.0.0.1:8080/v1.", "faithfulness": null}, "corpus": {"documents": 2, "chunks": 13, "questions": 2}, "context_k": 7, "questions": [{"id": "m1", "question": "How long must a password be?", "category": "semantic", "expected_answer": null, "relevant_chunks": ["eval_000_00001"], "retrieved_chunks": ["eval_000_00001", "eval_000_00004", "eval_000_00006", "eval_001_00005", "eval_000_00005", "eval_000_00002", "eval_000_00000", "eval_001_00004", "eval_001_00001", "eval_000_00003"], "metrics": {"recall@1": 1.0, "precision@1": 1.0, "hit_rate@1": 1.0, "recall@3": 1.0, "precision@3": 0.3333333333333333, "hit_rate@3": 1.0, "recall@5": 1.0, "precision@5": 0.2, "hit_rate@5": 1.0, "recall@10": 1.0, "precision@10": 0.1, "hit_rate@10": 1.0, "mrr": 1.0, "ndcg@10": 1.0, "context_precision": 1.0, "context_recall": 1.0}, "retrieval_ms": 322.33016900045186}, {"id": "m2", "question": "What does GW-504 mean?", "category": "keyword", "expected_answer": null, "relevant_chunks": ["eval_001_00001"], "retrieved_chunks": ["eval_001_00001", "eval_001_00005", "eval_000_00001", "eval_001_00002", "eval_001_00003", "eval_001_00000", "eval_000_00003", "eval_001_00004", "eval_000_00000", "eval_000_00006"], "metrics": {"recall@1": 1.0, "precision@1": 1.0, "hit_rate@1": 1.0, "recall@3": 1.0, "precision@3": 0.3333333333333333, "hit_rate@3": 1.0, "recall@5": 1.0, "precision@5": 0.2, "hit_rate@5": 1.0, "recall@10": 1.0, "precision@10": 0.1, "hit_rate@10": 1.0, "mrr": 1.0, "ndcg@10": 1.0, "context_precision": 1.0, "context_recall": 1.0}, "retrieval_ms": 310.7917830002407}]}','2026-12-25 22:20:15.857470','2026-12-25 22:20:17.462424');
CREATE TABLE settings (
	"key" VARCHAR(64) NOT NULL, 
	value JSON NOT NULL, 
	PRIMARY KEY ("key")
);
INSERT INTO "settings" VALUES('llm_api_key','"fixture-key-not-real"');
INSERT INTO "settings" VALUES('runtime','{"embedding": {"model": "BAAI/bge-small-en-v1.5", "batch_size": 32}, "reranker": {"model": "cross-encoder/ms-marco-MiniLM-L6-v2", "batch_size": 8}, "chunking": {"chunk_size": 220, "chunk_overlap": 40}, "retrieval": {"dense_top_k": 30, "bm25_top_k": 30, "rrf_k": 60, "dense_weight": 1.0, "bm25_weight": 1.0, "rerank_candidates": 20, "final_top_k": 7, "strategy": "hybrid_rerank"}, "llm": {"provider": "openai", "model": "kept-model", "base_url": "http://127.0.0.1:8080/v1", "temperature": 0.1, "max_tokens": 768, "context_window": 4096, "stream": true, "timeout_seconds": 180, "min_relevance": -10.5}, "evaluation": {"k_values": [1, 3, 5, 10], "faithfulness_enabled": true, "max_generated_answers": 10, "judge_model": "", "benchmark_repeats": 3}}');
CREATE INDEX ix_documents_status ON documents (status);
CREATE INDEX ix_query_log_created_at ON query_log (created_at);
CREATE INDEX ix_query_log_kind ON query_log (kind);
CREATE INDEX ix_runs_created_at ON runs (created_at);
CREATE INDEX ix_runs_kind ON runs (kind);
CREATE INDEX ix_chunks_document ON chunks (document_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('chunks',13);
COMMIT;
