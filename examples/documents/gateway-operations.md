# API Gateway Operations

The gateway is the single entry point for all customer traffic to Nimbus. It terminates TLS, authenticates requests, applies rate limits and forwards calls to the internal services. This guide is for engineers who operate it.

## Request lifecycle

Every request passes through four filters in a fixed order: authentication, quota, routing and transformation. A request rejected by an early filter never reaches the later ones, so a call with a bad token does not count against the customer's quota.

The gateway gives an upstream service 30 seconds to send the first response byte. After that it abandons the call and returns `GW-504` to the client. Streaming endpoints are exempt once the first byte has arrived.

Connections that stay silent are closed after 75 seconds. Clients behind corporate proxies often see this as a random disconnect; asking them to enable keep-alive probes solves it in nearly every case.

## Rate limiting

Limits are enforced with a token bucket per API key. The bucket holds 200 tokens and refills at 50 tokens per second on the standard plan. Short bursts are therefore fine, while sustained traffic above the refill rate is rejected with `GW-429`.

Rejected responses carry a `Retry-After` header in whole seconds. Well-behaved clients wait for that long and then add random jitter, which prevents a crowd of clients from returning at the same instant.

Bucket state lives in a replicated in-memory store. If the store is unreachable the gateway fails open: it lets traffic through without limits, because refusing every customer would be worse than briefly letting one of them exceed a quota.

## Configuration reload

Routes are declared in `routes.yaml`. The process watches the file and applies changes without dropping connections. A file that does not validate is ignored, the previous routes stay active, and the metric `gateway_config_rejected_total` increases by one.

To force a reload, send the process a SIGHUP. Never restart a gateway node just to change a route, because a restart drains its connections and shifts load to the neighbouring nodes for about two minutes.

## Draining a node

Before maintenance, run `gwctl drain <node>`. The node stops accepting new connections and waits up to 120 seconds for the existing ones to finish. Connections still open after that are cut.

Take no more than one node per zone out of rotation at a time. The remaining nodes are sized to absorb the loss of a single neighbour at peak hours, not two.

## Common problems

**A sudden rise in GW-401 responses** usually means that a customer rotated a key and one of their deployments still uses the old one. Compare the key fingerprints in the access log before suspecting the authentication service.

**High latency with idle CPUs** points to exhausted upstream connection pools. Check `gateway_upstream_pool_wait_seconds`; anything above 0.2 means requests are queuing for a connection. Raise `max_connections_per_upstream` in steps of 64.
