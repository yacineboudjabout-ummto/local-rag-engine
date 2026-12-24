# Deployment Guide

## Release train

Services are released from the main branch by an automatic release train that departs on Monday, Wednesday and Thursday at 09:00 UTC. A change that misses the train waits for the next one. There are no scheduled releases on Fridays, because nobody wants to repair a bad release over the weekend.

The company-wide freeze runs from 18 December to 3 January. During that time only fixes for SEV1 and SEV2 incidents are deployed, and they need approval from a director.

## Pipeline

1. The build job compiles the service and produces a signed container image.
2. Unit and integration tests run against the image.
3. The image is deployed to staging, where it serves a copy of production traffic for one hour.
4. A canary receives one percent of production traffic for 20 minutes.
5. The rollout continues to 10, 50 and 100 percent with a 15 minute pause at each step.

Unsigned images are rejected by the cluster with the admission error `DPL-203`. This normally means that somebody pushed an image by hand instead of using the pipeline.

## Canary analysis

The canary is compared with the current version, not with fixed thresholds. The rollout stops by itself if the canary's error rate is more than 0.5 percentage points higher, or if its 99th percentile latency is more than 20 percent worse.

A canary with fewer than 500 requests is inconclusive. The analysis then extends the window once by 20 minutes and, if there is still too little traffic, asks a human to decide.

## Rolling back

Run `shipit rollback <service>`. It restores the previous image and configuration together and takes about 90 seconds. The five most recent releases are kept; to go back further, rebuild from the tag.

Rolling back does not undo database migrations. For this reason a migration has to be compatible with the version before it: add the new column in one release, start using it in the next, and remove the old column in a third.

## Feature flags

Risky changes ship behind a flag that is off by default. Flags separate deploying code from releasing behaviour, which makes it possible to turn something off in seconds without a deployment.

A flag that has been fully on for 30 days is considered permanent. Remove it from the code, since forgotten flags accumulate into combinations that nobody has tested.
