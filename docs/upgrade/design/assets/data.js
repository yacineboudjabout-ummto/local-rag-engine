// Real output of the backend for the example documents. Do not edit.
const DATA = {
 "question": "How do we recover when a whole region fails, and how often is that tested?",
 "stages": {
  "dense": {
   "ms": 24.2,
   "ranking": [
    161,
    163,
    160,
    125,
    129,
    99,
    162,
    178,
    124,
    157,
    106,
    116,
    109,
    158,
    159,
    139,
    126,
    168,
    133,
    132,
    118,
    167,
    134,
    130,
    138,
    156,
    135,
    166,
    97,
    170
   ]
  },
  "bm25": {
   "ms": 25.0,
   "ranking": [
    124,
    118,
    133,
    144,
    161,
    169,
    163,
    119,
    114,
    178,
    116,
    172,
    99,
    132,
    157,
    160,
    162,
    159,
    108
   ]
  },
  "fused": {
   "ms": 25.1,
   "ranking": [
    161,
    163,
    124,
    160,
    178,
    99,
    133,
    118,
    116,
    162,
    157,
    159,
    132,
    125,
    144,
    129,
    169,
    119,
    114,
    106,
    172,
    109,
    158,
    139,
    126,
    168,
    108,
    167,
    134,
    130,
    138,
    156,
    135,
    166,
    97,
    170
   ]
  },
  "reranked": {
   "ms": 311.0,
   "ranking": [
    160,
    161,
    163,
    157,
    162,
    159,
    124,
    178,
    99,
    116,
    114,
    118,
    125,
    106,
    133,
    144,
    169,
    119,
    129,
    132
   ]
  }
 },
 "final": [
  160,
  161,
  163,
  157,
  162
 ],
 "timings": {
  "preprocess": 0.07,
  "embed_query": 23.86,
  "vector_search": 0.11,
  "bm25": 0.68,
  "fusion": 0.07,
  "load_chunks": 1.78,
  "rerank": 284.07
 },
 "total": 311.2,
 "passages": {
  "160": {
   "file": "disaster-recovery.pdf",
   "page": 2,
   "section": "Declaring a disaster",
   "text": "The decision should be made no later than 20 minutes after a region has become unreachable. Waiting for certainty is the most common mistake: a failover that turns out to be unnecessary costs some hours of work, while hesitation costs the recovery objective.",
   "positions": {
    "kind": "pdf",
    "page": 2,
    "rects": [
     [
      0.13095,
      0.092,
      0.8531,
      0.11669
     ],
     [
      0.13095,
      0.11469,
      0.84293,
      0.13938
     ],
     [
      0.13095,
      0.13738,
      0.85629,
      0.16207
     ],
     [
      0.13095,
      0.16007,
      0.70012,
      0.18476
     ]
    ]
   },
   "rerank": -0.98
  },
  "161": {
   "file": "disaster-recovery.pdf",
   "page": 2,
   "section": "Failover procedure",
   "text": "First, stop writes in the failed region by revoking its storage lease. This step is essential, since two regions that accept writes at the same time produce conflicts that must be resolved by hand.\n\nSecond, promote the replica in the partner region with the command cinderctl promote --region <partner>. Promotion takes about six minutes for the largest customers.\n\nThird, change the anycast announcements so that the edge sends traffic to the partner region. Finally, scale the gateway in the partner region to 200 percent of its normal size before traffic arrives.",
   "positions": {
    "kind": "pdf",
    "page": 2,
    "rects": [
     [
      0.13095,
      0.23914,
      0.82695,
      0.26383
     ],
     [
      0.13095,
      0.26183,
      0.86455,
      0.28652
     ],
     [
      0.13095,
      0.28452,
      0.69831,
      0.30921
     ],
     [
      0.13095,
      0.31729,
      0.85848,
      0.34198
     ],
     [
      0.13095,
      0.33998,
      0.84602,
      0.36496
     ],
     [
      0.13095,
      0.36267,
      0.52402,
      0.38736
     ],
     [
      0.13095,
      0.39545,
      0.81371,
      0.42013
     ],
     [
      0.13095,
      0.41813,
      0.85881,
      0.44282
     ],
     [
      0.13095,
      0.44082,
      0.77521,
      0.46551
     ]
    ]
   },
   "rerank": -1.14
  },
  "163": {
   "file": "disaster-recovery.pdf",
   "page": 2,
   "section": "Exercises",
   "text": "The complete failover is rehearsed twice a year, in April and in October, with real production traffic. Restoring a randomly chosen backup is tested automatically every night, because a backup that has never been restored is only a hope.\n\nDuring the exercise of October the promotion took 11 minutes instead of 6. The cause was an outdated runbook that asked for a manual confirmation. The step has been automated since then.",
   "positions": {
    "kind": "pdf",
    "page": 2,
    "rects": [
     [
      0.13095,
      0.66704,
      0.79686,
      0.69173
     ],
     [
      0.13095,
      0.68973,
      0.83524,
      0.71442
     ],
     [
      0.13095,
      0.71242,
      0.86669,
      0.73711
     ],
     [
      0.13095,
      0.73511,
      0.50021,
      0.7598
     ],
     [
      0.13095,
      0.76788,
      0.78883,
      0.79257
     ],
     [
      0.13095,
      0.79057,
      0.81824,
      0.81526
     ],
     [
      0.13095,
      0.81326,
      0.79329,
      0.83795
     ]
    ]
   },
   "rerank": -1.41
  },
  "157": {
   "file": "disaster-recovery.pdf",
   "page": 1,
   "section": "Disaster Recovery Plan",
   "text": "This plan describes how Nimbus continues to operate after the loss of a complete region. It covers events that ordinary redundancy does not absorb, such as floods, fires, long power failures or a destructive attack.",
   "positions": {
    "kind": "pdf",
    "page": 1,
    "rects": [
     [
      0.13095,
      0.16319,
      0.86326,
      0.18788
     ],
     [
      0.13095,
      0.18588,
      0.82888,
      0.21057
     ],
     [
      0.13095,
      0.20857,
      0.85045,
      0.23326
     ],
     [
      0.13095,
      0.23126,
      0.20171,
      0.25595
     ]
    ]
   },
   "rerank": -3.0
  },
  "162": {
   "file": "disaster-recovery.pdf",
   "page": 2,
   "section": "Returning to normal",
   "text": "Going back is a planned operation and never an emergency. Data written in the meantime is first replicated in the reverse direction. The return takes place at the earliest 48 hours after the original region is stable, on a weekday and during working hours.",
   "positions": {
    "kind": "pdf",
    "page": 2,
    "rects": [
     [
      0.13095,
      0.5199,
      0.81929,
      0.54459
     ],
     [
      0.13095,
      0.54259,
      0.82974,
      0.56728
     ],
     [
      0.13095,
      0.56528,
      0.80138,
      0.58997
     ],
     [
      0.13095,
      0.58797,
      0.7374,
      0.61266
     ]
    ]
   },
   "rerank": -3.34
  },
  "159": {
   "file": "disaster-recovery.pdf",
   "page": 1,
   "section": "Backups",
   "text": "The object index is copied continuously to a partner region. In addition, a full backup is taken every Sunday and an incremental one every six hours. Backups are encrypted with a key that is separate from the production keys.\n\nOne copy per month is written to storage that cannot be changed or deleted for 12 months, not even by administrators. This copy protects us against ransomware and against insiders who want to cause damage.\n\nDeclaring a disaster\n\nOnly the head of infrastructure or their deputy can declare a disaster.",
   "positions": {
    "kind": "pdf",
    "page": 1,
    "rects": [
     [
      0.13095,
      0.62723,
      0.78879,
      0.65192
     ],
     [
      0.13095,
      0.64992,
      0.86321,
      0.67461
     ],
     [
      0.13095,
      0.67261,
      0.82664,
      0.69729
     ],
     [
      0.13095,
      0.69529,
      0.40376,
      0.71998
     ],
     [
      0.13095,
      0.72807,
      0.8476,
      0.75276
     ],
     [
      0.13095,
      0.75076,
      0.86567,
      0.77545
     ],
     [
      0.13095,
      0.77345,
      0.79198,
      0.79813
     ],
     [
      0.13095,
      0.79613,
      0.21957,
      0.82082
     ],
     [
      0.13095,
      0.84071,
      0.42512,
      0.8708
     ],
     [
      0.13095,
      0.87521,
      0.86376,
      0.8999
     ]
    ]
   },
   "rerank": -3.56
  },
  "124": {
   "file": "networking.md",
   "page": null,
   "section": "Links between regions",
   "text": "Regions are connected by two independent fibre providers with 100 Gbit/s each. Replication traffic has the lowest priority, so it slows down first when one of the links fails. The loss of a single provider therefore does not affect customers, although replicas in other regions may fall behind.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       34,
       34
      ],
      "start": 0,
      "end": 294
     }
    ]
   },
   "rerank": -5.21
  },
  "178": {
   "file": "billing-and-quotas.md",
   "page": null,
   "section": "Failed payments",
   "text": "If a payment fails, we try again after 3, 7 and 12 days and inform the billing contact every time. When the grace period ends without payment, the account becomes read-only. It is closed 60 days later.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       36,
       36
      ],
      "start": 0,
      "end": 201
     }
    ]
   },
   "rerank": -5.67
  },
  "99": {
   "file": "storage-engine.md",
   "page": null,
   "section": "Integrity",
   "text": "Every block carries a CRC32C checksum that is verified on each read. In addition, a scrubber reads the complete data set once every 14 days to find damage in data that nobody has requested.\n\nA block that fails verification is reported as CND-1107 and is repaired from a healthy replica automatically. Two or more such errors from the same drive within a day mean the drive is failing and must be replaced.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       27,
       27
      ],
      "start": 0,
      "end": 189
     },
     {
      "lines": [
       29,
       29
      ],
      "start": 0,
      "end": 214
     }
    ]
   },
   "rerank": -6.6
  },
  "172": {
   "file": "data-retention.md",
   "page": null,
   "section": "Where data is stored",
   "text": "Customers choose a home region when they create an account and content never leaves it. Metadata needed for billing is processed in the Frankfurt region for all customers. Moving an account to a different region is possible, takes up to ten days and is free of charge once per year.\n\nLegal hold\n\nIf a court or authority requires evidence to be preserved, the legal team places a hold on the affected accounts. A hold overrides every deletion schedule in this document until it is lifted in writing.\n\nAnalytics\n\nProduct analytics use pseudonymous identifiers that change every 24 hours. IP addresses are shortened before they are stored. We do not sell data and do not use the contents of customer objects to train machine learning models.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       27,
       27
      ],
      "start": 0,
      "end": 282
     },
     {
      "lines": [
       29,
       29
      ],
      "start": 0,
      "end": 10
     },
     {
      "lines": [
       31,
       31
      ],
      "start": 0,
      "end": 202
     },
     {
      "lines": [
       33,
       33
      ],
      "start": 0,
      "end": 9
     },
     {
      "lines": [
       35,
       35
      ],
      "start": 0,
      "end": 227
     }
    ]
   },
   "rerank": -8.15
  },
  "116": {
   "file": "observability.md",
   "page": null,
   "section": "Traces",
   "text": "One percent of requests are traced. Requests that fail or take longer than two seconds are always kept, regardless of the sampling rate, because those are the ones people look for.\n\nContext is propagated with the W3C traceparent header. If a trace breaks off in the middle, the service at that point most likely uses a client that does not forward the header.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       19,
       19
      ],
      "start": 0,
      "end": 180
     },
     {
      "lines": [
       21,
       21
      ],
      "start": 0,
      "end": 177
     }
    ]
   },
   "rerank": -8.96
  },
  "158": {
   "file": "disaster-recovery.pdf",
   "page": 1,
   "section": "Objectives",
   "text": "System Maximum downtime Maximum data loss\n\nObject API 1 hour 5 minutes\n\nCustomer console 4 hours 1 hour\n\nBilling 24 hours 1 hour\n\nInternal tools 3 days 24 hours\n\nThe first column is the recovery time objective, the second is the recovery point objective. Systems are restored in the order of the table.",
   "positions": {
    "kind": "pdf",
    "page": 1,
    "rects": [
     [
      0.14405,
      0.31956,
      0.22388,
      0.34472
     ],
     [
      0.35137,
      0.31956,
      0.58594,
      0.34472
     ],
     [
      0.60758,
      0.31956,
      0.82758,
      0.34472
     ],
     [
      0.14405,
      0.35739,
      0.257,
      0.38208
     ],
     [
      0.35137,
      0.35739,
      0.42113,
      0.38208
     ],
     [
      0.60758,
      0.35739,
      0.71156,
      0.38208
     ],
     [
      0.14405,
      0.39521,
      0.32967,
      0.4199
     ],
     [
      0.35137,
      0.39521,
      0.43059,
      0.4199
     ],
     [
      0.60758,
      0.39521,
      0.67734,
      0.4199
     ],
     [
      0.14405,
      0.43303,
      0.2129,
      0.45771
     ],
     [
      0.35137,
      0.43303,
      0.44397,
      0.45771
     ],
     [
      0.60758,
      0.43303,
      0.67734,
      0.45771
     ],
     [
      0.14405,
      0.47084,
      0.28443,
      0.49553
     ],
     [
      0.35137,
      0.47084,
      0.41925,
      0.49553
     ],
     [
      0.60758,
      0.47084,
      0.70018,
      0.49553
     ],
     [
      0.13095,
      0.50277,
      0.81293,
      0.52746
     ],
     [
      0.13095,
      0.52546,
      0.81612,
      0.55015
     ],
     [
      0.13095,
      0.54815,
      0.18969,
      0.57284
     ]
    ]
   },
   "rerank": -9.6
  },
  "170": {
   "file": "data-retention.md",
   "page": null,
   "section": "Customer data",
   "text": "When a customer deletes an object, it stays recoverable for 7 days in the trash. After that it is removed from the live systems and it disappears from the last backup 35 days later. Support staff cannot shorten or skip this process on request.\n\nWhen a contract ends, all data of the account is erased after 60 days. The customer receives a signed certificate of erasure by email.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       5,
       5
      ],
      "start": 0,
      "end": 243
     },
     {
      "lines": [
       7,
       7
      ],
      "start": 0,
      "end": 134
     }
    ]
   },
   "rerank": -9.69
  },
  "114": {
   "file": "observability.md",
   "page": null,
   "section": "Metrics",
   "text": "Services expose metrics on port 9464 in the Prometheus text format. They are scraped every 15 seconds. Raw samples are kept for 30 days and five-minute averages for 13 months, so that a month can be compared with the same month of the previous year.\n\nDo not put user ids, request ids or object names into metric labels. Each distinct label value creates a new time series, and a single careless label once took the metrics cluster down for a whole afternoon.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       5,
       5
      ],
      "start": 0,
      "end": 249
     },
     {
      "lines": [
       7,
       7
      ],
      "start": 0,
      "end": 207
     }
    ]
   },
   "rerank": -10.05
  },
  "109": {
   "file": "python-sdk.md",
   "page": null,
   "section": "Retries",
   "text": "The client repeats failed calls up to four times with exponential backoff that starts at 250 milliseconds. Only network errors and the codes GW-429, GW-502 and CND-1110 are repeated. Uploads carry an idempotency key automatically, so repeating them cannot create duplicates.\n\nSet Client(retries=0) when the calling code has its own retry logic. Two layers of retries multiply each other and can turn a small outage into a flood of requests.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       22,
       22
      ],
      "start": 0,
      "end": 274
     },
     {
      "lines": [
       24,
       24
      ],
      "start": 0,
      "end": 164
     }
    ]
   },
   "rerank": -10.11
  },
  "126": {
   "file": "incident-response.md",
   "page": null,
   "section": "Incident Response",
   "text": "This document defines how Nimbus reacts when something breaks. The aim is to restore service first and to understand the cause afterwards.\n\nSeverity levels\n\nLevel | Meaning | First response | Updates\nSEV1 | Customers cannot read or write data, or data has been lost | 5 minutes | every 30 minutes\nSEV2 | A major feature is unavailable or very slow for many customers | 15 minutes | every 60 minutes\nSEV3 | Degraded behaviour with a workaround | 4 hours | daily\nSEV4 | Cosmetic problem or internal annoyance | next working day | none\n\nWhen in doubt, choose the more serious level. Downgrading an incident later costs nothing, while a late escalation costs customers.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       3,
       3
      ],
      "start": 0,
      "end": 138
     },
     {
      "lines": [
       5,
       5
      ],
      "start": 0,
      "end": 15
     },
     {
      "lines": [
       7,
       7
      ],
      "start": 0,
      "end": null
     },
     {
      "lines": [
       9,
       9
      ],
      "start": 0,
      "end": null
     },
     {
      "lines": [
       10,
       10
      ],
      "start": 0,
      "end": null
     },
     {
      "lines": [
       11,
       11
      ],
      "start": 0,
      "end": null
     },
     {
      "lines": [
       12,
       12
      ],
      "start": 0,
      "end": null
     },
     {
      "lines": [
       14,
       14
      ],
      "start": 0,
      "end": 131
     }
    ]
   },
   "rerank": -10.12
  },
  "118": {
   "file": "observability.md",
   "page": null,
   "section": "Service level objectives",
   "text": "The object API promises 99.95 percent availability per calendar month, which leaves about 22 minutes of downtime. When the error budget is used up, the team stops shipping features and works on reliability until the budget recovers.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       36,
       36
      ],
      "start": 0,
      "end": 232
     }
    ]
   },
   "rerank": -10.26
  },
  "125": {
   "file": "networking.md",
   "page": null,
   "section": "Troubleshooting",
   "text": "Start with netprobe <source> <destination>, which checks name resolution, policies, the TLS handshake and latency in this order and stops at the first failure. Packet loss between zones above 0.1 percent is abnormal and should be reported to the network team in the channel #net-ops.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       38,
       38
      ],
      "start": 0,
      "end": 283
     }
    ]
   },
   "rerank": -10.33
  },
  "106": {
   "file": "security-policy.pdf",
   "page": 2,
   "section": "Vulnerability management",
   "text": "Findings are rated with CVSS. Critical vulnerabilities are fixed within 48 hours, high ones within 14 days and medium ones within 60 days. Dependencies are scanned with every build, and a build with a critical finding cannot be released.\n\nExternal researchers can report problems through the bug bounty programme. Rewards range from 200 to 15,000 euros. We confirm every report within two working days and do not take legal action against people who follow the rules of the programme.",
   "positions": {
    "kind": "pdf",
    "page": 2,
    "rects": [
     [
      0.13095,
      0.70654,
      0.86171,
      0.73123
     ],
     [
      0.13095,
      0.72923,
      0.86583,
      0.75392
     ],
     [
      0.13095,
      0.75192,
      0.79443,
      0.7766
     ],
     [
      0.13095,
      0.7746,
      0.49581,
      0.79929
     ],
     [
      0.13095,
      0.80738,
      0.82138,
      0.83207
     ],
     [
      0.13095,
      0.83007,
      0.83502,
      0.85476
     ],
     [
      0.13095,
      0.85276,
      0.8316,
      0.87745
     ],
     [
      0.13095,
      0.87545,
      0.70969,
      0.90013
     ]
    ]
   },
   "rerank": -10.44
  },
  "133": {
   "file": "gateway-operations.md",
   "page": null,
   "section": "Rate limiting",
   "text": "Limits are enforced with a token bucket per API key. The bucket holds 200 tokens and refills at 50 tokens per second on the standard plan. Short bursts are therefore fine, while sustained traffic above the refill rate is rejected with GW-429.\n\nRejected responses carry a Retry-After header in whole seconds. Well-behaved clients wait for that long and then add random jitter, which prevents a crowd of clients from returning at the same instant.\n\nBucket state lives in a replicated in-memory store. If the store is unreachable the gateway fails open: it lets traffic through without limits, because refusing every customer would be worse than briefly letting one of them exceed a quota.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       15,
       15
      ],
      "start": 0,
      "end": 242
     },
     {
      "lines": [
       17,
       17
      ],
      "start": 0,
      "end": 201
     },
     {
      "lines": [
       19,
       19
      ],
      "start": 0,
      "end": 239
     }
    ]
   },
   "rerank": -10.47
  },
  "144": {
   "file": "employee-handbook.md",
   "page": null,
   "section": "Remote work",
   "text": "Everybody can work from home as often as they like. Working from another country is possible for up to 30 days per calendar year and has to be announced to the people team four weeks ahead, because of tax and insurance rules.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       9,
       9
      ],
      "start": 0,
      "end": 225
     }
    ]
   },
   "rerank": -10.54
  },
  "167": {
   "file": "deployment-guide.md",
   "page": null,
   "section": "Canary analysis",
   "text": "The canary is compared with the current version, not with fixed thresholds. The rollout stops by itself if the canary's error rate is more than 0.5 percentage points higher, or if its 99th percentile latency is more than 20 percent worse.\n\nA canary with fewer than 500 requests is inconclusive. The analysis then extends the window once by 20 minutes and, if there is still too little traffic, asks a human to decide.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       21,
       21
      ],
      "start": 0,
      "end": 238
     },
     {
      "lines": [
       23,
       23
      ],
      "start": 0,
      "end": 177
     }
    ]
   },
   "rerank": -10.59
  },
  "130": {
   "file": "incident-response.md",
   "page": null,
   "section": "Reviews",
   "text": "A written review is mandatory for every SEV1 and SEV2 and is due within five working days. Reviews are blameless: they describe what the system allowed to happen, not who typed the command.\n\nEach review ends with action items that have one owner and a due date. Items that prevent a recurrence of a SEV1 take priority over feature work until they are finished.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       36,
       36
      ],
      "start": 0,
      "end": 189
     },
     {
      "lines": [
       38,
       38
      ],
      "start": 0,
      "end": 169
     }
    ]
   },
   "rerank": -10.68
  },
  "156": {
   "file": "edge-appliance-datasheet.pdf",
   "page": 3,
   "section": "Resetting",
   "text": "To erase an appliance, hold the front button for 20 seconds while switching it on. This destroys the encryption key, which makes all local data unreadable at once. Data that has not been synchronised is lost.\n\nWarranty and service\n\nThe warranty is three years and can be extended to five. Replacement parts are shipped on the next working day within Europe and North America. Drives that contain customer data do not have to be returned.",
   "positions": {
    "kind": "pdf",
    "page": 3,
    "rects": [
     [
      0.13095,
      0.08864,
      0.82005,
      0.11333
     ],
     [
      0.13095,
      0.11133,
      0.82833,
      0.13602
     ],
     [
      0.13095,
      0.13402,
      0.86155,
      0.15871
     ],
     [
      0.13095,
      0.15671,
      0.1751,
      0.18139
     ],
     [
      0.13095,
      0.20129,
      0.44404,
      0.23137
     ],
     [
      0.13095,
      0.23578,
      0.86733,
      0.26047
     ],
     [
      0.13095,
      0.25847,
      0.84779,
      0.28316
     ],
     [
      0.13095,
      0.28116,
      0.78036,
      0.30585
     ],
     [
      0.13095,
      0.30385,
      0.22802,
      0.32854
     ]
    ]
   },
   "rerank": -10.7
  },
  "139": {
   "file": "error-code-reference.md",
   "page": null,
   "section": "Storage codes",
   "text": "- CND-1101: The object does not exist or has been deleted.\n- CND-1104: The write quorum was not reached because fewer than two replicas are available. The write was not applied.\n- CND-1107: A block failed its checksum. The data is repaired from another replica and the read is retried transparently.\n- CND-1110: The partition is moving to another node. Retry after 200 milliseconds.\n- CND-1115: The node is in read-only mode because less than 5 percent of its disk is free.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       17,
       17
      ],
      "start": 0,
      "end": 56
     },
     {
      "lines": [
       18,
       18
      ],
      "start": 0,
      "end": 116
     },
     {
      "lines": [
       19,
       19
      ],
      "start": 0,
      "end": 119
     },
     {
      "lines": [
       20,
       20
      ],
      "start": 0,
      "end": 80
     },
     {
      "lines": [
       21,
       21
      ],
      "start": 0,
      "end": 88
     }
    ]
   },
   "rerank": -10.8
  },
  "169": {
   "file": "deployment-guide.md",
   "page": null,
   "section": "Feature flags",
   "text": "Risky changes ship behind a flag that is off by default. Flags separate deploying code from releasing behaviour, which makes it possible to turn something off in seconds without a deployment.\n\nA flag that has been fully on for 30 days is considered permanent. Remove it from the code, since forgotten flags accumulate into combinations that nobody has tested.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       33,
       33
      ],
      "start": 0,
      "end": 191
     },
     {
      "lines": [
       35,
       35
      ],
      "start": 0,
      "end": 166
     }
    ]
   },
   "rerank": -10.95
  },
  "119": {
   "file": "networking.md",
   "page": null,
   "section": "Addressing",
   "text": "Each region gets a /16 network that is divided into three zones with a /18 each. The remaining /18 is reserved for growth. Pods receive addresses from the range 100.64.0.0/10, which is never routed outside a region.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       5,
       5
      ],
      "start": 0,
      "end": 215
     }
    ]
   },
   "rerank": -11.04
  },
  "135": {
   "file": "gateway-operations.md",
   "page": null,
   "section": "Draining a node",
   "text": "Before maintenance, run gwctl drain <node>. The node stops accepting new connections and waits up to 120 seconds for the existing ones to finish. Connections still open after that are cut.\n\nTake no more than one node per zone out of rotation at a time. The remaining nodes are sized to absorb the loss of a single neighbour at peak hours, not two.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       29,
       29
      ],
      "start": 0,
      "end": 188
     },
     {
      "lines": [
       31,
       31
      ],
      "start": 0,
      "end": 157
     }
    ]
   },
   "rerank": -11.05
  },
  "166": {
   "file": "deployment-guide.md",
   "page": null,
   "section": "Pipeline",
   "text": "1. The build job compiles the service and produces a signed container image.\n2. Unit and integration tests run against the image.\n3. The image is deployed to staging, where it serves a copy of production traffic for one hour.\n4. A canary receives one percent of production traffic for 20 minutes.\n5. The rollout continues to 10, 50 and 100 percent with a 15 minute pause at each step.\n\nUnsigned images are rejected by the cluster with the admission error DPL-203. This normally means that somebody pushed an image by hand instead of using the pipeline.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       11,
       11
      ],
      "start": 0,
      "end": 73
     },
     {
      "lines": [
       12,
       12
      ],
      "start": 0,
      "end": 49
     },
     {
      "lines": [
       13,
       13
      ],
      "start": 0,
      "end": 92
     },
     {
      "lines": [
       14,
       14
      ],
      "start": 0,
      "end": 67
     },
     {
      "lines": [
       15,
       15
      ],
      "start": 0,
      "end": 84
     },
     {
      "lines": [
       17,
       17
      ],
      "start": 0,
      "end": 166
     }
    ]
   },
   "rerank": -11.14
  },
  "129": {
   "file": "incident-response.md",
   "page": null,
   "section": "During an incident",
   "text": "Open a dedicated channel named after the date and the affected system. Prefer reversible actions. Rolling back the latest release is almost always faster than writing a fix, so try it first whenever the start of the problem coincides with a deployment.\n\nWrite down every action with its time. Memory is unreliable at three in the morning and the timeline is needed for the review.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       30,
       30
      ],
      "start": 0,
      "end": 252
     },
     {
      "lines": [
       32,
       32
      ],
      "start": 0,
      "end": 126
     }
    ]
   },
   "rerank": -11.2
  },
  "138": {
   "file": "error-code-reference.md",
   "page": null,
   "section": "Gateway codes",
   "text": "- GW-401: The API key is missing, malformed or revoked. The client must not retry with the same key.\n- GW-403: The key is valid but does not have the scope required by the endpoint. Add the scope in the console.\n- GW-409: Two requests used the same idempotency key with different bodies. Generate a new key for each distinct operation.\n- GW-413: The request body exceeds 5 GiB. Use a multipart upload for larger objects.\n- GW-429: The rate limit was exceeded. Wait for the time given in the Retry-After header.\n- GW-502: The upstream service closed the connection before answering. Safe to retry for idempotent calls.\n- GW-504: The upstream service did not start to answer in time. The operation may still have succeeded, so check before repeating it.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       7,
       7
      ],
      "start": 0,
      "end": 98
     },
     {
      "lines": [
       8,
       8
      ],
      "start": 0,
      "end": 108
     },
     {
      "lines": [
       9,
       9
      ],
      "start": 0,
      "end": 121
     },
     {
      "lines": [
       10,
       10
      ],
      "start": 0,
      "end": 82
     },
     {
      "lines": [
       11,
       11
      ],
      "start": 0,
      "end": 87
     },
     {
      "lines": [
       12,
       12
      ],
      "start": 0,
      "end": 104
     },
     {
      "lines": [
       13,
       13
      ],
      "start": 0,
      "end": 131
     }
    ]
   },
   "rerank": -11.26
  },
  "132": {
   "file": "gateway-operations.md",
   "page": null,
   "section": "Request lifecycle",
   "text": "Every request passes through four filters in a fixed order: authentication, quota, routing and transformation. A request rejected by an early filter never reaches the later ones, so a call with a bad token does not count against the customer's quota.\n\nThe gateway gives an upstream service 30 seconds to send the first response byte. After that it abandons the call and returns GW-504 to the client. Streaming endpoints are exempt once the first byte has arrived.\n\nConnections that stay silent are closed after 75 seconds. Clients behind corporate proxies often see this as a random disconnect; asking them to enable keep-alive probes solves it in nearly every case.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       7,
       7
      ],
      "start": 0,
      "end": 250
     },
     {
      "lines": [
       9,
       9
      ],
      "start": 0,
      "end": 211
     },
     {
      "lines": [
       11,
       11
      ],
      "start": 0,
      "end": 201
     }
    ]
   },
   "rerank": -11.27
  },
  "168": {
   "file": "deployment-guide.md",
   "page": null,
   "section": "Rolling back",
   "text": "Run shipit rollback <service>. It restores the previous image and configuration together and takes about 90 seconds. The five most recent releases are kept; to go back further, rebuild from the tag.\n\nRolling back does not undo database migrations. For this reason a migration has to be compatible with the version before it: add the new column in one release, start using it in the next, and remove the old column in a third.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       27,
       27
      ],
      "start": 0,
      "end": 198
     },
     {
      "lines": [
       29,
       29
      ],
      "start": 0,
      "end": 225
     }
    ]
   },
   "rerank": -11.32
  },
  "97": {
   "file": "storage-engine.md",
   "page": null,
   "section": "Read path",
   "text": "A lookup checks the memtable, then the frozen memtables, then the sorted files from newest to oldest. Each sorted file has a Bloom filter that uses 10 bits per key, which keeps the false positive rate just under one percent. Most lookups of keys that do not exist are therefore answered without touching the disk.\n\nFrequently used blocks are kept in the block cache, which takes 40 percent of the machine's memory by default. Raising block_cache_ratio above 0.6 has caused out-of-memory kills in production and is not supported.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       13,
       13
      ],
      "start": 0,
      "end": 313
     },
     {
      "lines": [
       15,
       15
      ],
      "start": 0,
      "end": 213
     }
    ]
   },
   "rerank": -11.34
  },
  "108": {
   "file": "python-sdk.md",
   "page": null,
   "section": "Python SDK",
   "text": "The nimbus-sdk package supports Python 3.10 and later.\n\nInstallation and authentication\n\npip install nimbus-sdk\n\nThe client looks for credentials in this order: the arguments of the constructor, the environment variable NIMBUS_API_KEY, the file ~/.nimbus/credentials, and finally the metadata service of the machine.\n\nfrom nimbus import Client\nclient = Client(region=\"eu-central\")\nclient.upload(\"reports\", \"2024/summary.pdf\", path=\"summary.pdf\")",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       3,
       3
      ],
      "start": 0,
      "end": 54
     },
     {
      "lines": [
       5,
       5
      ],
      "start": 0,
      "end": 31
     },
     {
      "lines": [
       8,
       8
      ],
      "start": 0,
      "end": 22
     },
     {
      "lines": [
       11,
       11
      ],
      "start": 0,
      "end": 203
     },
     {
      "lines": [
       14,
       14
      ],
      "start": 0,
      "end": 25
     },
     {
      "lines": [
       15,
       15
      ],
      "start": 0,
      "end": 0
     },
     {
      "lines": [
       16,
       16
      ],
      "start": 0,
      "end": 36
     },
     {
      "lines": [
       17,
       17
      ],
      "start": 0,
      "end": 64
     }
    ]
   },
   "rerank": -11.35
  },
  "134": {
   "file": "gateway-operations.md",
   "page": null,
   "section": "Configuration reload",
   "text": "Routes are declared in routes.yaml. The process watches the file and applies changes without dropping connections. A file that does not validate is ignored, the previous routes stay active, and the metric gateway_config_rejected_total increases by one.\n\nTo force a reload, send the process a SIGHUP. Never restart a gateway node just to change a route, because a restart drains its connections and shifts load to the neighbouring nodes for about two minutes.",
   "positions": {
    "kind": "text",
    "ranges": [
     {
      "lines": [
       23,
       23
      ],
      "start": 0,
      "end": 252
     },
     {
      "lines": [
       25,
       25
      ],
      "start": 0,
      "end": 204
     }
    ]
   },
   "rerank": -11.4
  }
 }
};
