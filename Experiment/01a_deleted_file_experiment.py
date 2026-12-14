#!/usr/bin/env python3
"""Measure Linux file allocation before and after unlinking an open file."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

MIB = 1024 * 1024


# Require positive integer sizes and repetition counts before creating files.
def positive_integer(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Must be a positive integer.")
    return number


# Write real, incompressible bytes and flush them to the filesystem.
def write_data(handle, size_mib):
    for _ in range(size_mib):
        handle.write(os.urandom(MIB))
    handle.flush()
    os.fsync(handle.fileno())


# Record filesystem totals and the file object while a descriptor is available.
def measure(rows, case, repeat, stage, path, baseline, started, handle=None):
    space = os.statvfs(path.parent)
    free_bytes = space.f_bfree * space.f_frsize
    info = None
    target = ""
    if handle is not None:
        info = os.fstat(handle.fileno())
        target = os.readlink("/proc/self/fd/" + str(handle.fileno()))
    elif path.exists():
        info = path.stat()
    row = {
        "case": case,
        "repeat": repeat,
        "stage": stage,
        "elapsed_seconds": round(time.monotonic() - started, 6),
        "path_exists": path.exists(),
        "descriptor_open": handle is not None,
        "device": info.st_dev if info is not None else "",
        "inode": info.st_ino if info is not None else "",
        "hard_links": info.st_nlink if info is not None else "",
        "logical_bytes": info.st_size if info is not None else "",
        "allocated_bytes": info.st_blocks * 512 if info is not None else "",
        "filesystem_free_bytes": free_bytes,
        "user_available_bytes": space.f_bavail * space.f_frsize,
        "additional_used_bytes": baseline - free_bytes,
        "descriptor_target": target,
    }
    rows.append(row)
    print("{} | run {} | {} | exists={} | used={:.3f} MiB".format(
        case, repeat, stage, row["path_exists"],
        row["additional_used_bytes"] / MIB), flush=True)


# Compare deletion with a live descriptor against deletion after closing it.
def run_case(rows, folder, case, repeat, size_mib):
    started = time.monotonic()
    path = folder / "sample.bin"
    space = os.statvfs(folder)
    baseline = space.f_bfree * space.f_frsize
    measure(rows, case, repeat, "baseline", path, baseline, started)
    try:
        with path.open("xb") as handle:
            write_data(handle, size_mib)
            original = os.fstat(handle.fileno())
            measure(rows, case, repeat, "created_open", path, baseline, started, handle)
            if case == "delete_while_open":
                path.unlink()
                measure(rows, case, repeat, "deleted_open", path, baseline, started, handle)
                after_delete = os.fstat(handle.fileno())
                if path.exists() or after_delete.st_nlink != 0:
                    raise RuntimeError("Unexpected path or link count after deletion.")
                if (original.st_dev, original.st_ino) != (after_delete.st_dev, after_delete.st_ino):
                    raise RuntimeError("The file identity changed after deletion.")
                write_data(handle, 1)
                measure(rows, case, repeat, "appended_open", path, baseline, started, handle)
                if os.fstat(handle.fileno()).st_size != (size_mib + 1) * MIB:
                    raise RuntimeError("Appending through the open descriptor failed.")
        if case == "close_before_delete":
            measure(rows, case, repeat, "closed_named", path, baseline, started)
            path.unlink()
        measure(rows, case, repeat, "released_immediate", path, baseline, started)
        time.sleep(1)
        measure(rows, case, repeat, "released_after_1s", path, baseline, started)
        time.sleep(2)
        measure(rows, case, repeat, "released_after_3s", path, baseline, started)
    finally:
        # Remove only this run's generated file if an earlier step failed.
        if path.exists():
            path.unlink()


# Create an isolated run and save raw measurements only after measuring finishes.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, required=True,
                        help="Linux directory for isolated runs and measurements.")
    parser.add_argument("--size-mib", type=positive_integer, default=64,
                        help="Initial file size in MiB (default: 64).")
    parser.add_argument("--repeats", type=positive_integer, default=3,
                        help="Repetitions of each case (default: 3).")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("Run this experiment in Linux.")
    if not Path("/proc/self/fd").is_dir():
        parser.error("Linux /proc/self/fd must be available.")
    root = args.output_root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    space = os.statvfs(root)
    if space.f_bavail * space.f_frsize < (args.size_mib + 128) * MIB:
        parser.error("The output filesystem needs the file size plus 128 MiB free.")
    filesystem = subprocess.check_output(
        ["findmnt", "--noheadings", "--output", "FSTYPE", "--target", str(root)],
        universal_newlines=True).strip()
    folder = Path(tempfile.mkdtemp(prefix="run_", dir=str(root)))
    print("Run directory: " + str(folder), flush=True)
    print("Filesystem: " + filesystem, flush=True)
    environment = {
        "kernel": platform.release(),
        "platform": platform.platform(),
        "python": sys.version,
        "filesystem": filesystem,
        "output_directory": str(folder),
        "size_mib": args.size_mib,
        "appended_mib": 1,
        "repeats": args.repeats,
        "process_id": os.getpid(),
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "os_release": Path("/etc/os-release").read_text(),
        "findmnt_version": subprocess.check_output(
            ["findmnt", "--version"], universal_newlines=True).strip(),
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "incomplete",
    }
    rows = []
    try:
        for repeat in range(1, args.repeats + 1):
            for case in ("delete_while_open", "close_before_delete"):
                run_case(rows, folder, case, repeat, args.size_mib)
        environment["status"] = "completed"
    finally:
        (folder / "environment.json").write_text(
            json.dumps(environment, indent=2) + "\n", encoding="utf-8")
        if rows:
            with (folder / "measurements.csv").open("w", newline="", encoding="utf-8") as output:
                writer = csv.DictWriter(output, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    print("Saved measurements.csv and environment.json", flush=True)


if __name__ == "__main__":
    main()
