# Cinder Storage Engine

Cinder is the key-value engine underneath the Nimbus object index. It is a log-structured merge tree written for fast NVMe drives.

## Write path

A write is first appended to the write-ahead log and then inserted into an in-memory table called the memtable. The client gets its acknowledgement once the log record has reached stable storage on two of the three replicas.

When the memtable reaches 256 MiB it is frozen and flushed to disk as an immutable sorted file. Writes continue into a fresh memtable while the flush runs. If four frozen memtables pile up, Cinder deliberately slows down incoming writes until the flushes catch up.

## Read path

A lookup checks the memtable, then the frozen memtables, then the sorted files from newest to oldest. Each sorted file has a Bloom filter that uses 10 bits per key, which keeps the false positive rate just under one percent. Most lookups of keys that do not exist are therefore answered without touching the disk.

Frequently used blocks are kept in the block cache, which takes 40 percent of the machine's memory by default. Raising `block_cache_ratio` above 0.6 has caused out-of-memory kills in production and is not supported.

## Compaction

Compaction merges sorted files in the background, discards overwritten values and removes deleted keys. Cinder uses leveled compaction: every level is ten times larger than the one above it.

Deleting a key only writes a marker, known as a tombstone. The space is reclaimed when compaction reaches the bottom level, but never sooner than 72 hours after the deletion. This delay lets a replica that was offline learn about the deletion instead of bringing the old value back.

Compaction may use at most 200 MB/s of disk bandwidth per node. During a large import the limit can be raised with `cinderctl set compaction_rate_mb 600`; remember to put it back afterwards, since the higher value hurts read latency.

## Integrity

Every block carries a CRC32C checksum that is verified on each read. In addition, a scrubber reads the complete data set once every 14 days to find damage in data that nobody has requested.

A block that fails verification is reported as `CND-1107` and is repaired from a healthy replica automatically. Two or more such errors from the same drive within a day mean the drive is failing and must be replaced.

## Snapshots

A snapshot is a set of hard links to the current sorted files, so creating one takes less than a second and initially uses no additional space. Space use grows as compaction replaces files that the snapshot still needs. Delete snapshots that are older than a week unless they are part of a backup.
