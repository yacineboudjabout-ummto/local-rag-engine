# Error Code Reference

Every error returned by a Nimbus service has a stable code. The prefix names the component and the number identifies the condition.

## Gateway codes

- **GW-401**: The API key is missing, malformed or revoked. The client must not retry with the same key.
- **GW-403**: The key is valid but does not have the scope required by the endpoint. Add the scope in the console.
- **GW-409**: Two requests used the same idempotency key with different bodies. Generate a new key for each distinct operation.
- **GW-413**: The request body exceeds 5 GiB. Use a multipart upload for larger objects.
- **GW-429**: The rate limit was exceeded. Wait for the time given in the Retry-After header.
- **GW-502**: The upstream service closed the connection before answering. Safe to retry for idempotent calls.
- **GW-504**: The upstream service did not start to answer in time. The operation may still have succeeded, so check before repeating it.

## Storage codes

- **CND-1101**: The object does not exist or has been deleted.
- **CND-1104**: The write quorum was not reached because fewer than two replicas are available. The write was not applied.
- **CND-1107**: A block failed its checksum. The data is repaired from another replica and the read is retried transparently.
- **CND-1110**: The partition is moving to another node. Retry after 200 milliseconds.
- **CND-1115**: The node is in read-only mode because less than 5 percent of its disk is free.

## Deployment codes

- **DPL-201**: The manifest references a configuration key that does not exist.
- **DPL-203**: The image signature is missing or invalid.
- **DPL-207**: The rollout was stopped by the canary analysis.
- **DPL-210**: The service has reached its limit of concurrent rollouts, which is one.

## Billing codes

- **BIL-301**: The payment method was declined. The account keeps working for a grace period of 14 days.
- **BIL-304**: The account is suspended. Data can be read but not written.
- **BIL-309**: The invoice is locked because it has already been sent to the tax authority.

## Identity codes

- **IDN-501**: The single sign-on assertion has expired. The clocks of the identity provider and Nimbus differ by more than 3 minutes.
- **IDN-504**: The user belongs to no group that is mapped to a role.
- **IDN-508**: The second factor was rejected five times in a row. The account is locked for 30 minutes.
