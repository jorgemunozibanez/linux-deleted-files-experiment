# Name

`01a_deleted_file_experiment.py`

# Description

A small Linux experiment for the operating systems research project
"Why Deleted Files Can Still Use Disk Space in Linux". It compares unlinking
an open file with unlinking a file after its final descriptor has closed.
The first case also appends 1 MiB through the descriptor after deletion.

Use a local Linux disk filesystem, preferably ext4 inside Ubuntu. Put the
output directory inside the Linux home directory. The Ubuntu disk's free
space is the quantity being measured. The size of a VirtualBox VDI file on
Windows is a different quantity.

# Inputs

- No existing data files are required.
- A running Linux environment with `/proc`, Python 3.8 or later and the
  `findmnt` command from util-linux. Python uses only its standard library.
- Free space of at least the requested file size plus 128 MiB.

# Outputs

Each invocation creates a unique `run_*` directory under the output root.

- `measurements.csv` contains all raw measurements, including path existence,
  descriptor status, inode, hard-link count, logical size, allocated bytes,
  filesystem free bytes, user-available bytes and descriptor target.
- `environment.json` records the system, parameters, source hash and run status.
- English progress lines appear in the terminal.
- A generated `sample.bin` holds random bytes during each case and is removed
  by the experiment. Each case uses at most the initial file size plus 1 MiB
  of logical file contents.

`additional_used_bytes` is baseline filesystem free bytes minus current free
bytes. Background activity can affect this number. `allocated_bytes` comes
from the file's `st_blocks * 512`, and can exceed its logical size because of
filesystem allocation behavior. Fields describing the file are blank after
it becomes inaccessible through both its pathname and the final descriptor.

Measurements continue for three seconds after the final release operation.
Compare the observed totals with the baseline and the file's allocation.
The code verifies descriptor behavior; it does not assume an exact free-space
delta. It retains partial results with an incomplete status after a failure.
It writes the CSV and environment record after the measurements to avoid
counting those output writes during the experiment.

# Parameters

- Required `--output-root`: Linux directory for the generated run folders.
  Default `N/A`.
- Optional `--size-mib`: positive integer initial file size in MiB. Default `64`.
- Optional `--repeats`: positive integer repetitions per case. Default `3`.
- Optional `--help` / `-h`: display command-line help. Default `N/A`.

Run from an Ubuntu terminal after copying the script into Linux.

```bash
python3 01a_deleted_file_experiment.py --output-root "$HOME/os_deleted_file_results"
```

The script is a standalone course experiment stored in the host workspace's
temporary area. It does not form part of the plant segmentation pipeline.

## Runtime verification

The six trials completed on Ubuntu 24.04.1 LTS using ext4, kernel
7.0.0-28-generic, Python 3.12.5 (conda-forge) and util-linux 2.39.3.
All 39 measurement rows were checked against the intended operations.
The measured filesystem usage returned to its baseline in each trial.
The source SHA-256 in the environment record matches this script.
Windows Python 3.14.6 was used for preparation, syntax and help checks.
No Python packages need to be installed.

Raw evidence is retained in `actual_results/`. See
`actual_results_README.md` for the observed results and their limits.

## Sources

- https://man7.org/linux/man-pages/man2/unlink.2.html
- https://man7.org/linux/man-pages/man2/open.2.html
- https://man7.org/linux/man-pages/man2/stat.2.html

# Suggestions and potential improvements
