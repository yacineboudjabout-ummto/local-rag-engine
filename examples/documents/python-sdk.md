# Python SDK

The `nimbus-sdk` package supports Python 3.10 and later.

## Installation and authentication

```bash
pip install nimbus-sdk
```

The client looks for credentials in this order: the arguments of the constructor, the environment variable `NIMBUS_API_KEY`, the file `~/.nimbus/credentials`, and finally the metadata service of the machine.

```python
from nimbus import Client

client = Client(region="eu-central")
client.upload("reports", "2024/summary.pdf", path="summary.pdf")
```

## Retries

The client repeats failed calls up to four times with exponential backoff that starts at 250 milliseconds. Only network errors and the codes GW-429, GW-502 and CND-1110 are repeated. Uploads carry an idempotency key automatically, so repeating them cannot create duplicates.

Set `Client(retries=0)` when the calling code has its own retry logic. Two layers of retries multiply each other and can turn a small outage into a flood of requests.

## Large files

Files above 64 MiB are split into parts of 16 MiB that are uploaded in parallel by eight threads. An interrupted upload can be continued with `client.resume_upload(upload_id)` for up to 24 hours. Parts that were never completed are billed as storage until they expire.

## Listing objects

`client.list_objects()` returns an iterator that fetches pages of 1000 entries when they are needed. Do not wrap it in `list()` for big buckets, since that loads every entry into memory.

## Async client

`AsyncClient` offers the same methods for asyncio programs. Create one instance and share it. Creating a client for every request throws away the connection pool and adds a TLS handshake to each call.

```python
async with AsyncClient() as client:
    await client.download("reports", "2024/summary.pdf")
```

## Timeouts

The default timeout is 10 seconds for connecting and 60 seconds for reading. Both can be changed with `Client(timeout=(connect, read))`.

## Breaking changes in version 3

Version 3 removed the method `put_file`; use `upload` instead. Timestamps are now timezone-aware, so comparing them with naive datetime objects raises a `TypeError`. The minimum Python version went up from 3.8 to 3.10.
