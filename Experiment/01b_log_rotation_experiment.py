#!/usr/bin/env python3
"""Compare logrotate strategies and demonstrate a controlled copytruncate race."""

import argparse
from collections import Counter
import csv
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time

RECORD_BYTES = 256


# Validate numeric command-line parameters before creating output files.
def positive_number(value):
    number = float(value)
    if not 0 < number <= 1:
        raise argparse.ArgumentTypeError("Must be greater than zero and at most one second.")
    return number


# Keep one process writing numbered records and reopen only after SIGHUP.
def writer(path, initial_records, interval, controlled, connection):
    reopen_requested = False
    count = 0
    reopens = 0
    handle = None

    def request_reopen(signum, frame):
        nonlocal reopen_requested
        reopen_requested = True

    def emit(number):
        nonlocal count
        for _ in range(number):
            line = ("{:012d}|".format(count) + "x" * 242 + "\n").encode()
            if handle.write(line) != RECORD_BYTES:
                raise RuntimeError("Incomplete record write.")
            count += 1

    def state(stopped=False):
        return {"count": count, "pid": os.getpid(), "inode": os.fstat(handle.fileno()).st_ino,
                "reopens": reopens, "stopped": stopped}

    try:
        signal.signal(signal.SIGHUP, request_reopen)
        descriptor = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o600)
        handle = os.fdopen(descriptor, "wb", buffering=0)
        emit(initial_records)
        os.fsync(handle.fileno())
        connection.send(state())
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and count < initial_records + 100000:
            if reopen_requested:
                handle.close()
                handle = path.open("ab", buffering=0)
                reopen_requested = False
                reopens += 1
            if connection.poll(0.1 if controlled else 0):
                command, number = connection.recv()
                if command == "stop":
                    os.fsync(handle.fileno())
                    connection.send(state(stopped=True))
                    return
                if command == "write":
                    emit(number)
                    os.fsync(handle.fileno())
                connection.send(state())
            if not controlled:
                emit(1)
                time.sleep(interval)
        raise RuntimeError("Writer safety limit reached before the stop request.")
    except BaseException as error:
        connection.send({"error": str(error)})
    finally:
        if handle is not None:
            handle.close()
        connection.close()


# Bound every communication with the child and surface its errors immediately.
def exchange(connection, command=None, number=0):
    if command is not None:
        connection.send((command, number))
    if not connection.poll(15):
        raise RuntimeError("Writer did not acknowledge within 15 seconds.")
    result = connection.recv()
    if "error" in result:
        raise RuntimeError(result["error"])
    return result


# Read actual records, checking their full fixed-width format before counting IDs.
def read_records(path):
    counts = Counter()
    malformed = 0
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for line in handle:
            digest.update(line)
            if len(line) != RECORD_BYTES or not line[:12].isdigit() or line[12:13] != b"|" or line[13:] != b"x" * 242 + b"\n":
                malformed += 1
            else:
                counts[int(line[:12])] += 1
    return counts, malformed, digest.hexdigest()


# Run one isolated trial and retain compact evidence after auditing both logs.
def run_trial(run, strategy, repeat, args, logrotate):
    folder = run / (strategy + "_" + str(repeat))
    folder.mkdir()
    active = folder / "service.log"
    archive = folder / "service.log.1"
    controlled = strategy == "controlled_copytruncate"
    initial = 100 if controlled else args.initial_size_mib * 1048576 // RECORD_BYTES
    context = multiprocessing.get_context("fork")
    connection, child_connection = context.Pipe()
    process = context.Process(target=writer, args=(active, initial, args.interval_seconds, controlled, child_connection))
    process.start()
    child_connection.close()
    try:
        ready = exchange(connection)
        if not controlled:
            time.sleep(0.15)
        before = exchange(connection, "status")
        original_inode = active.stat().st_ino
        details = {"initial_writer_state": ready, "before_rotation": before}
        started = time.monotonic()
        if controlled:
            shutil.copyfile(active, archive)
            gap = exchange(connection, "write", 10)
            gap_records = active.read_bytes()[-10 * RECORD_BYTES:]
            gap_ids = [int(line[:12]) for line in gap_records.splitlines()]
            if gap_ids != list(range(initial, initial + 10)) or gap["count"] != initial + 10:
                raise RuntimeError("The controlled gap writes were not confirmed.")
            (folder / "confirmed_gap_records.txt").write_bytes(gap_records)
            with active.open("r+b") as handle:
                handle.truncate(0)
            details["controlled_gap_ids"] = gap_ids
            details["after_gap_write"] = gap
            after = exchange(connection, "status")
            exchange(connection, "write", 10)
        else:
            rotation = "copytruncate\n" if strategy == "copytruncate" else (
                "create 0600\npostrotate\n    /bin/kill -HUP " + str(process.pid) + "\nendscript\n")
            config = folder / "logrotate.conf"
            config.write_text(json.dumps(str(active)) + " {\nrotate 1\nnocompress\n" + rotation + "}\n")
            completed = subprocess.run([logrotate, "--force", "--state", str(folder / "logrotate.state"), str(config)],
                                       capture_output=True, text=True, timeout=30)
            (folder / "logrotate_output.txt").write_text(completed.stdout + completed.stderr)
            if completed.returncode:
                raise RuntimeError("logrotate failed: " + completed.stderr.strip())
            after = exchange(connection, "status")
            if strategy == "rename_reopen":
                deadline = time.monotonic() + 3
                while after["reopens"] != 1 and time.monotonic() < deadline:
                    time.sleep(0.01)
                    after = exchange(connection, "status")
                if after["reopens"] != 1:
                    raise RuntimeError("Writer did not reopen after SIGHUP.")
        rotation_ms = (time.monotonic() - started) * 1000
        alive_after_rotation = process.is_alive()
        if not controlled:
            time.sleep(0.15)
        final = exchange(connection, "stop")
        process.join(5)
        if process.is_alive() or process.exitcode != 0:
            raise RuntimeError("Writer did not finish cleanly.")
        archived_ids, archive_bad, archive_hash = read_records(archive)
        active_ids, active_bad, active_hash = read_records(active)
        counts = archived_ids + active_ids
        missing = sorted(set(range(final["count"])) - counts.keys())
        duplicate_ids = sorted(key for key, value in counts.items() if value > 1)
        unexpected_ids = sorted(key for key in counts if key >= final["count"])
        row = {
            "strategy": strategy, "repeat": repeat, "controlled_interleaving": controlled,
            "initial_records": initial, "generated_records": final["count"],
            "archive_records": sum(archived_ids.values()), "active_records": sum(active_ids.values()),
            "missing_count": len(missing), "duplicate_count": sum(value - 1 for value in counts.values()),
            "malformed_count": archive_bad + active_bad, "unexpected_count": len(unexpected_ids),
            "original_inode": original_inode, "archive_inode": archive.stat().st_ino,
            "active_inode": active.stat().st_ino, "writer_inode_after": after["inode"],
            "writer_pid": ready["pid"], "same_pid": ready["pid"] == after["pid"] == final["pid"],
            "writer_alive_after_rotation": alive_after_rotation, "reopen_count": final["reopens"],
            "rotation_ms": round(rotation_ms, 3), "after_rotation_records": final["count"] - after["count"],
        }
        details.update({"summary": row, "after_rotation": after, "final_writer_state": final,
                        "missing_ids": missing, "duplicate_ids": duplicate_ids, "unexpected_ids": unexpected_ids,
                        "archive_sha256": archive_hash, "active_sha256": active_hash})
        (folder / "evidence.json").write_text(json.dumps(details, indent=2) + "\n")
        return row, details
    finally:
        if process.is_alive():
            process.terminate()
            process.join(5)
        connection.close()
        for path in (active, archive):
            if path.exists():
                path.unlink()


# Validate the environment, run both methods and save all observations in one run.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--initial-size-mib", type=int, default=8)
    parser.add_argument("--interval-seconds", type=positive_number, default=0.0005)
    parser.add_argument("--logrotate", default=None, help="Executable override. Default: discovered logrotate.")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("This experiment requires Linux.")
    if args.repeats < 1 or args.initial_size_mib < 1:
        parser.error("Repeats and initial size must be positive integers.")
    logrotate = args.logrotate or shutil.which("logrotate") or "/usr/sbin/logrotate"
    if not Path(logrotate).is_file() or not os.access(logrotate, os.X_OK):
        parser.error("Provide an executable logrotate path.")
    if shutil.which("findmnt") is None:
        parser.error("The findmnt command is required.")
    root = args.output_root.expanduser().resolve()
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        parser.error("Cannot create the output directory: " + str(error))
    if shutil.disk_usage(root).free < (args.initial_size_mib * 2 + 64) * 1048576:
        parser.error("Insufficient free space for two log copies and 64 MiB reserve.")
    run = Path(tempfile.mkdtemp(prefix="rotation_", dir=str(root)))
    environment = {
        "status": "incomplete", "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "kernel": platform.release(), "python": sys.version, "os_release": Path("/etc/os-release").read_text(),
        "filesystem": subprocess.check_output(["findmnt", "-n", "-o", "FSTYPE", "-T", str(run)], text=True).strip(),
        "logrotate_version": subprocess.check_output([logrotate, "--version"], text=True).strip(),
        "logrotate_executable": str(Path(logrotate).resolve()),
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "record_bytes": RECORD_BYTES, "repeats": args.repeats, "initial_size_mib": args.initial_size_mib,
        "interval_seconds": args.interval_seconds, "output_directory": str(run),
        "controlled_initial_records": 100, "controlled_gap_records": 10, "controlled_posttruncate_records": 10,
    }
    rows, evidence = [], []
    try:
        for repeat in range(1, args.repeats + 1):
            for strategy in ("rename_reopen", "copytruncate"):
                row, detail = run_trial(run, strategy, repeat, args, logrotate)
                rows.append(row)
                evidence.append(detail)
                print(json.dumps(row), flush=True)
        row, detail = run_trial(run, "controlled_copytruncate", 1, args, logrotate)
        rows.append(row)
        evidence.append(detail)
        print(json.dumps(row), flush=True)
        environment["status"] = "completed"
    finally:
        (run / "environment.json").write_text(json.dumps(environment, indent=2) + "\n")
        (run / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
        if rows:
            with (run / "measurements.csv").open("w", newline="") as handle:
                output = csv.DictWriter(handle, fieldnames=list(rows[0]))
                output.writeheader()
                output.writerows(rows)
    print("RESULTS_DIRECTORY=" + str(run), flush=True)


if __name__ == "__main__":
    main()
