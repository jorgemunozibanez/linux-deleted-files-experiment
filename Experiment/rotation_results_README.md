# Name

The `rotation_results/` evidence directory, including its `measurements.csv`,
`environment.json`, `evidence.json`, `transcript.txt` and per-trial records.

# Description

Actual results from six ordinary logrotate trials and one separate controlled
copytruncate interleaving. The ordinary tests used the installed logrotate
3.21.0 executable without injected delays. Each began with 32,768 numbered
256-byte messages, totaling 8 MiB, and continued generating messages during
rotation with a requested 0.0005-second delay between writes.

| Method | Trial | Generated messages | Retained messages | Missing messages |
| --- | --- | --- | --- | --- |
| Rename and reopen | 1 | 33,351 | 33,351 | 0 |
| Rename and reopen | 2 | 33,227 | 33,227 | 0 |
| Rename and reopen | 3 | 33,694 | 33,694 | 0 |
| Copy and truncate | 1 | 33,667 | 33,249 | 418 |
| Copy and truncate | 2 | 33,245 | 33,195 | 50 |
| Copy and truncate | 3 | 33,554 | 33,187 | 367 |
| Controlled copy and truncate | 1 | 120 | 110 | 10 |

The missing IDs in the ordinary copytruncate trials form contiguous ranges
33004 through 33421, 32991 through 33040, and 32998 through 33364. The controlled
trial lost IDs 100 through 109. Its ten gap records were acknowledged by the
writer and read back before truncation. This deliberate schedule has its own
evidence flag and remains separate from the ordinary measurements.

Every trial retained the same writer PID across rotation, reported that the
writer remained alive and successfully generated additional messages afterward.
The final files contained zero duplicates, malformed records or unexpected
IDs. Rename and reopen switched the writer to a new inode and left the original
inode in the archive. Copytruncate preserved the original active inode and
placed the archive in a separate inode.

The upstream source for logrotate 3.21.0 completes the archive copy, calls
`fsync()` on the archive, and then calls `ftruncate()` on the active file.
Concurrent messages written after the copying finishes can be removed by the
subsequent truncation. Archive synchronization and scheduling provide a
plausible explanation for a noticeable vulnerable interval in this virtual
machine. Individual system-call durations were not measured, so these results
do not assign a measured cause to the length of each gap.

The counters are internally consistent with the executed script. Each record
number is incremented only after a complete unbuffered write, the writer is
stopped and synchronized before the final audit, and the archived and active
record counts plus the missing count equal the final successful-write count.
The exact missing-ID ranges occur after the copy boundary and before the
postrotation writer state. The original large logs were removed after auditing.
Their hashes remain as provenance, while independent re-parsing would require
rerunning the experiment.

These seven trials describe this workload and environment. They do not estimate
a general loss probability, establish safety for every service, or rank the
methods by performance. `rotation_ms` includes process startup and writer
acknowledgments. The writer intentionally implements a SIGHUP reopen handler.

Source consulted for the operation order is
https://github.com/logrotate/logrotate/blob/3.21.0/logrotate.c#L1211-L1234.

# Inputs

- `01b_log_rotation_experiment.py`, with the matching source hash recorded in
  `environment.json`.
- The installed logrotate executable and generated numbered messages.
- Runtime and setup information is documented in
  `01b_log_rotation_experiment_README.md`.

# Outputs

- `measurements.csv` contains seven trial summaries.
- `environment.json` records the source hash, configuration and tested runtime.
- `evidence.json` contains all exact missing-ID lists, writer states and hashes.
- `transcript.txt` contains the experiment's captured progress output.
- Each ordinary trial directory contains `evidence.json`, `logrotate.conf`,
  `logrotate.state` and `logrotate_output.txt`. The captured tool output is empty
  for these successful executions.
- The controlled trial directory contains `evidence.json` and
  `confirmed_gap_records.txt`.

# Parameters

- Required `--output-root`: Linux directory for isolated trial runs. Default
  `N/A`. The recorded run used a new directory under the Ubuntu user's home.
- Optional `--repeats`: trials per ordinary method. Default and tested value `3`.
- Optional `--initial-size-mib`: initial ordinary log size. Default and tested
  value `8`.
- Optional `--interval-seconds`: requested delay between ordinary writes.
  Default and tested value `0.0005`.
- Optional `--logrotate`: executable override. Default auto-discovery, with
  `/usr/sbin/logrotate` as fallback. Tested executable `/usr/sbin/logrotate`.
- Optional `--help` / `-h`: display usage. Default `N/A`.
- The controlled sequence uses fixed counts of 100 initial, 10 gap and 10
  subsequent messages.

# Suggestions and potential improvements
