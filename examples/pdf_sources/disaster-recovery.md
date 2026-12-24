---
title: Disaster Recovery Plan
author: Nimbus Reliability Team
subject: Plan
---

# Disaster Recovery Plan

This plan describes how Nimbus continues to operate after the loss of a complete region. It covers events that ordinary redundancy does not absorb, such as floods, fires, long power failures or a destructive attack.

## Objectives

| System | Maximum downtime | Maximum data loss |
|---|---|---|
| Object API | 1 hour | 5 minutes |
| Customer console | 4 hours | 1 hour |
| Billing | 24 hours | 1 hour |
| Internal tools | 3 days | 24 hours |

The first column is the recovery time objective, the second is the recovery point objective. Systems are restored in the order of the table.

## Backups

The object index is copied continuously to a partner region. In addition, a full backup is taken every Sunday and an incremental one every six hours. Backups are encrypted with a key that is separate from the production keys.

One copy per month is written to storage that cannot be changed or deleted for 12 months, not even by administrators. This copy protects us against ransomware and against insiders who want to cause damage.

## Declaring a disaster

Only the head of infrastructure or their deputy can declare a disaster. The decision should be made no later than 20 minutes after a region has become unreachable. Waiting for certainty is the most common mistake: a failover that turns out to be unnecessary costs some hours of work, while hesitation costs the recovery objective.

## Failover procedure

First, stop writes in the failed region by revoking its storage lease. This step is essential, since two regions that accept writes at the same time produce conflicts that must be resolved by hand.

Second, promote the replica in the partner region with the command `cinderctl promote --region <partner>`. Promotion takes about six minutes for the largest customers.

Third, change the anycast announcements so that the edge sends traffic to the partner region. Finally, scale the gateway in the partner region to 200 percent of its normal size before traffic arrives.

## Returning to normal

Going back is a planned operation and never an emergency. Data written in the meantime is first replicated in the reverse direction. The return takes place at the earliest 48 hours after the original region is stable, on a weekday and during working hours.

## Exercises

The complete failover is rehearsed twice a year, in April and in October, with real production traffic. Restoring a randomly chosen backup is tested automatically every night, because a backup that has never been restored is only a hope.

During the exercise of October the promotion took 11 minutes instead of 6. The cause was an outdated runbook that asked for a manual confirmation. The step has been automated since then.

## Contact list

Phone numbers of all people named in this plan are printed and kept in every office, because the company directory may be unavailable during a disaster. The list is checked in January and July.
