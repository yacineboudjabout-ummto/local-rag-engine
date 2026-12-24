# Network Architecture

## Addressing

Each region gets a /16 network that is divided into three zones with a /18 each. The remaining /18 is reserved for growth. Pods receive addresses from the range 100.64.0.0/10, which is never routed outside a region.

## Edge

Customers reach the closest edge location through anycast. All 23 locations announce the same addresses with BGP, and the internet's routing picks the nearest one. If a location becomes unhealthy it withdraws its announcement, and traffic moves to the next location within about 40 seconds.

## Encryption in transit

Public endpoints accept TLS 1.2 and TLS 1.3 only. Older protocol versions were switched off in 2022. Traffic between services is encrypted with mutual TLS; the certificates are issued by an internal authority, are valid for 24 hours and are renewed after 16 hours.

## Service discovery

Services find each other by names such as `billing.svc.nimbus.internal`. The resolver caches answers for 5 seconds. A longer time would send traffic to instances that no longer exist after a deployment.

## Firewall rules

Traffic between services is denied unless a policy allows it. Policies are written in the repository of the receiving service, since its owners know best who should be able to call it.

| Port | Purpose |
|---|---|
| 443 | Public HTTPS and internal mutual TLS |
| 7400 | Replication between Cinder nodes |
| 9464 | Metrics |
| 22 | Closed everywhere; use the session broker |

Direct SSH access to servers does not exist. The session broker opens a recorded shell after a second person has approved the request.

## Links between regions

Regions are connected by two independent fibre providers with 100 Gbit/s each. Replication traffic has the lowest priority, so it slows down first when one of the links fails. The loss of a single provider therefore does not affect customers, although replicas in other regions may fall behind.

## Troubleshooting

Start with `netprobe <source> <destination>`, which checks name resolution, policies, the TLS handshake and latency in this order and stops at the first failure. Packet loss between zones above 0.1 percent is abnormal and should be reported to the network team in the channel #net-ops.
