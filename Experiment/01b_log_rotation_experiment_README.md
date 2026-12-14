# Name

`01b_log_rotation_experiment.py`

# Description

Compare two log rotation strategies using the installed, unmodified `logrotate`
executable and a small continuously running Python writer. Three trials per
strategy are run by default. All logs, configurations and state files belong
to a newly created isolated run directory.

The writer emits numbered, fixed-width 256-byte records. Each ordinary trial
starts with 8 MiB of records and then writes one record per requested interval.
The actual rate also depends on scheduling and I/O. `rename_reopen` renames the
original log, creates a new file, and sends the writer SIGHUP through logrotate's
`postrotate` script. The writer handles that signal by reopening its log.
`copytruncate` copies the log and truncates the existing file. The writer keeps
its original descriptor. Both tests stop the writer cleanly and check every
record in the active and archived files against the number of successful writes.

A seventh, separate `controlled_copytruncate` trial demonstrates one deliberately
arranged interleaving with ordinary filesystem operations. It begins with 100
records, copies the log, asks the same writer to write another 10, waits for an
acknowledgment and reads those 10 records back from the source. It then truncates
the source and writes 10 more records. The confirmed gap records are preserved
as evidence. This controlled case demonstrates a possible mechanism and makes
no estimate of the frequency of loss in ordinary logrotate runs.

The ordinary trials record whether the writer remained alive, whether its PID
changed, which inode its descriptor used, and how many further messages it wrote
after rotation. These are continuity observations. The `rotation_ms` measurement
includes command invocation and communication with the writer, including the
reopen acknowledgment, so it is unsuitable as a performance ranking of the two
strategies. The configured writer implements SIGHUP deliberately. Each real
service's supported log reopening behavior must be checked separately.

# Inputs

- Linux with `/proc`, Python 3.8 or later, `findmnt` from util-linux, `/bin/kill`
  and an executable `logrotate` installation.
- Python uses only its standard library.
- No existing log files or system logrotate configurations are consumed.
- Space for two copies of the initial log plus a 64 MiB reserve.

# Outputs

Each invocation creates a unique `rotation_*` directory beneath the output root.

- `measurements.csv` contains one row for each completed trial.
- `environment.json` records the runtime, parameters, source SHA-256 and status.
- `evidence.json` contains the complete per-trial evidence, including exact
  missing and duplicated IDs, writer states and log hashes.
- Each trial directory contains its detailed `evidence.json`. Ordinary trials
  retain `logrotate.conf`, `logrotate.state` and `logrotate_output.txt`.
- The controlled trial retains `confirmed_gap_records.txt`, containing the
  actual ten messages read after their successful writes and before truncation.
- The generated active log and archive are removed after their sequence audit.
  Their SHA-256 hashes and record counts remain in the evidence.
- Progress and the results directory are printed in English.

On failure, completed observations remain and the run status stays incomplete.
The writer has a 45-second safety deadline after preloading, a maximum of 100,000
additional records, bounded control replies and bounded shutdown. These limits
bound experimental activity. The process cleanup only targets its own child.

# Parameters

- Required `--output-root`: Linux directory for isolated run folders.
  Default `N/A`.
- Optional `--repeats`: positive integer trials for each ordinary strategy.
  Default `3`.
- Optional `--initial-size-mib`: positive integer initial size of ordinary logs.
  Default `8`.
- Optional `--interval-seconds`: positive delay up to one second between ordinary
  writes. Default `0.0005`. This is a requested sleep interval, not a measured
  throughput guarantee.
- Optional `--logrotate`: executable path override. Default discovered
  `logrotate`, with `/usr/sbin/logrotate` as a conventional fallback.
- Optional `--help` / `-h`: display usage. Default `N/A`.
- The controlled trial uses fixed counts of 100 initial, 10 gap and 10 subsequent
  records. These are documented experimental steps rather than CLI parameters.

```bash
python3 01b_log_rotation_experiment.py --output-root "$HOME/os_rotation_results"
```

## Runtime verification

All seven trials completed on Ubuntu 24.04.1 LTS, ext4, kernel
7.0.0-28-generic, Python 3.12.5 (conda-forge) and logrotate 3.21.0. The executed
source SHA-256 is `89d20b210d2dd4452836306994a5efb03bfc1f8d49207f6e1b6860f2af6321cf`.
Windows Python 3.14.6 was used for preparation and syntax and CLI help checks.
No Python packages need to be installed. The executable is supplied by the
operating system's logrotate package and `findmnt` by util-linux.

The recorded rename and reopen trials retained every generated record. The
ordinary copytruncate trials lost 418, 50 and 367 records respectively. The
separate controlled trial lost the ten confirmed gap records. All seven trials
preserved the writer PID, continued writing and contained no duplicate,
malformed or unexpected records. See `rotation_results_README.md` and the raw
`rotation_results/` files for counts, exact missing IDs and interpretation.

## Sources

- https://man7.org/linux/man-pages/man8/logrotate.8.html
- https://man7.org/linux/man-pages/man7/signal.7.html

# Suggestions and potential improvements
