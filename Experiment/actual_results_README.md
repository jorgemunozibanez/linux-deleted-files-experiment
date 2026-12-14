# Name

`actual_results/measurements.csv`, `actual_results/environment.json`,
`actual_results/transcript.txt` and `actual_results/terminal_results.png`.

# Description

Measured evidence from six Linux trials, comprising three repetitions of each
case. The experiment used a 64 MiB initial file. After unlinking the open file,
the pathname disappeared, its hard-link count became zero, and its allocated
space remained 64 MiB. The same inode accepted another 1 MiB of data through
the surviving descriptor. Closing that descriptor restored the filesystem's
free-space baseline in the immediate measurement and both later measurements.

In the control case, closing the named file retained its 64 MiB allocation.
Deleting its remaining name then restored the baseline in all three samples.
Every repetition produced these same observed byte deltas.

These measurements describe this Ubuntu ext4 filesystem. They do not establish
a universal reclamation latency. Whole-filesystem free-space changes can include
unrelated activity. The open-file case grows to 65 MiB and the control remains
64 MiB, so evaluate each against its own baseline. Log rotation and an external
administrator's process-discovery workflow require separate observations.

The terminal screenshot shows selected rows from the first repetition after
the raw files were copied to Windows. The CSV contains all 39 observations.
The receiver verified the source hash and successful execution status, and
the copied measurements were checked for inode identity, link count, retained
allocation, successful appending and observed space reclamation.

# Inputs

- `01a_deleted_file_experiment.py`.
- Generated random file contents inside the Ubuntu home filesystem.
- Runtime and dependency versions are recorded in
  `01a_deleted_file_experiment_README.md` and `environment.json`.

# Outputs

- `measurements.csv` contains the 39 raw observations.
- `environment.json` records the environment, parameters, run directory and
  executed source SHA-256.
- `transcript.txt` records the experiment's English progress messages.
- `terminal_results.png` shows the first repetition's results in Ubuntu.

# Parameters

- Required `--output-root`: Linux directory for generated runs. Default `N/A`.
  This run used a new isolated directory under the Ubuntu user's home.
- Optional `--size-mib`: initial size in MiB. Default and tested value `64`.
- Optional `--repeats`: repetitions of each case. Default and tested value `3`.
- Optional `--help` / `-h`: display usage. Default `N/A`.
- The open-file case appends a fixed `1` MiB after deletion.

# Suggestions and potential improvements
