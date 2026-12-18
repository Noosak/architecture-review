#!/usr/bin/env python3
"""Cross-platform atomic TSV decision log appender for `show-me-your-work`.

Usage:
    python log.py <logfile> <phase> <decision> <why> <evidence> <result>
"""

from __future__ import annotations

import datetime as dt
import os
import sys
import time
from pathlib import Path

FORMULA_PREFIXES = ("=", "+", "-", "@", "|")
HEADER_LINE = "ts\tphase\tdecision\twhy\tevidence\tresult\n"


def clean_cell(value: str) -> str:
    """Normalize tabs/newlines to spaces and neutralize spreadsheet formula prefixes."""
    cleaned = value.replace("\t", " ").replace("\n", " ").replace("\r", " ")
    if cleaned.lstrip().startswith(FORMULA_PREFIXES):
        return "'" + cleaned
    return cleaned


def _acquire_file_lock(fd: int) -> None:
    if os.name == "nt":
        import msvcrt

        deadline = time.monotonic() + 30.0
        while True:
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.005)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX)


def _release_file_lock(fd: int) -> None:
    if os.name == "nt":
        import msvcrt

        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_UN)


def append_row(logfile: Path, phase: str, decision: str, why: str, evidence: str, result: str) -> None:
    """Append one locked, atomic UTF-8 LF row (writing header when empty)."""
    logfile.parent.mkdir(parents=True, exist_ok=True)
    fields = [clean_cell(arg) for arg in (phase, decision, why, evidence, result)]
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    row = "\t".join([ts, *fields]) + "\n"

    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = os.open(str(logfile), flags, 0o644)
    try:
        _acquire_file_lock(fd)
        try:
            size = os.lseek(fd, 0, os.SEEK_END)
            payload = (HEADER_LINE + row) if size == 0 else row
            data = payload.encode("utf-8")
            written = 0
            while written < len(data):
                n = os.write(fd, data[written:])
                if n <= 0:
                    raise OSError("short write appending decision log row")
                written += n
        finally:
            _release_file_lock(fd)
    finally:
        os.close(fd)


def main() -> int:
    if len(sys.argv) != 7:
        print(
            "usage: log.py <logfile> <phase> <decision> <why> <evidence> <result>",
            file=sys.stderr,
        )
        return 1

    append_row(
        Path(sys.argv[1]),
        sys.argv[2],
        sys.argv[3],
        sys.argv[4],
        sys.argv[5],
        sys.argv[6],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
