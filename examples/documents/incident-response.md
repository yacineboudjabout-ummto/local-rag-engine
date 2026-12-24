# Incident Response

This document defines how Nimbus reacts when something breaks. The aim is to restore service first and to understand the cause afterwards.

## Severity levels

| Level | Meaning | First response | Updates |
|---|---|---|---|
| SEV1 | Customers cannot read or write data, or data has been lost | 5 minutes | every 30 minutes |
| SEV2 | A major feature is unavailable or very slow for many customers | 15 minutes | every 60 minutes |
| SEV3 | Degraded behaviour with a workaround | 4 hours | daily |
| SEV4 | Cosmetic problem or internal annoyance | next working day | none |

When in doubt, choose the more serious level. Downgrading an incident later costs nothing, while a late escalation costs customers.

## Roles

The incident commander coordinates and makes decisions but does not debug. The operations lead is the only person who changes production systems during the incident. The communications lead writes the status page and answers questions from support, so that the engineers are left alone.

The first responder is commander by default until somebody explicitly takes over. Say the handover aloud in the call and write it in the channel: "Maya is now incident commander."

## On-call

Rotations last one week and change on Tuesdays at 10:00 UTC, a time when most teams are awake and no weekend is near. Each rotation has a primary and a secondary. If the primary does not acknowledge a page within 5 minutes, the secondary is paged; after 10 more minutes the engineering manager is called.

Engineers who are woken between 22:00 and 07:00 local time take the following morning off. This is not a favour to be negotiated, it is the rule.

## During an incident

Open a dedicated channel named after the date and the affected system. Prefer reversible actions. Rolling back the latest release is almost always faster than writing a fix, so try it first whenever the start of the problem coincides with a deployment.

Write down every action with its time. Memory is unreliable at three in the morning and the timeline is needed for the review.

## Reviews

A written review is mandatory for every SEV1 and SEV2 and is due within five working days. Reviews are blameless: they describe what the system allowed to happen, not who typed the command.

Each review ends with action items that have one owner and a due date. Items that prevent a recurrence of a SEV1 take priority over feature work until they are finished.
