# Observability

## Metrics

Services expose metrics on port 9464 in the Prometheus text format. They are scraped every 15 seconds. Raw samples are kept for 30 days and five-minute averages for 13 months, so that a month can be compared with the same month of the previous year.

Do not put user ids, request ids or object names into metric labels. Each distinct label value creates a new time series, and a single careless label once took the metrics cluster down for a whole afternoon.

## Logs

Logs are structured JSON written to standard output. The required fields are `ts`, `level`, `service`, `trace_id` and `msg`. Lines longer than 16 KiB are truncated by the collector.

Production services log at level INFO. Debug logging can be switched on for one instance with `logctl level debug --for 15m` and reverts by itself, which protects us from forgotten debug output filling the disks.

Never log credentials, authorization headers or the contents of customer objects. The collector masks strings that look like keys, but this is a safety net and not a permission.

## Traces

One percent of requests are traced. Requests that fail or take longer than two seconds are always kept, regardless of the sampling rate, because those are the ones people look for.

Context is propagated with the W3C `traceparent` header. If a trace breaks off in the middle, the service at that point most likely uses a client that does not forward the header.

## Alerts

An alert must be urgent, actionable and visible to customers. Everything else belongs on a dashboard or in a ticket.

- `HighErrorBudgetBurn` fires when a service uses 2 percent of its monthly error budget within an hour.
- `ReplicaLagHigh` fires when a storage replica is more than 90 seconds behind its leader.
- `CertExpirySoon` fires 21 days before a TLS certificate runs out.
- `DiskWillFillSoon` fires when the current growth would fill a disk within 24 hours.

Every alert links to a runbook. An alert that has not led to any action in three consecutive occurrences is removed or rewritten.

## Service level objectives

The object API promises 99.95 percent availability per calendar month, which leaves about 22 minutes of downtime. When the error budget is used up, the team stops shipping features and works on reliability until the budget recovers.
