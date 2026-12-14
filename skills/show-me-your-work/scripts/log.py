#!/usr/bin/env python3
"""Cross-platform TSV decision log appender for `show-me-your-work`.

Usage:
    python log.py <logfile> <phase> <decision> <why> <evidence> <result>
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

FORMULA_PREFIXES = ("=", "+", "-", "@")


def clean_cell(value: str) -> str:
    cleaned = value.replace("\t", " ").replace("\n", " ").replace("\r", " ")
    if cleaned.startswith(FORMULA_PREFIXES):
        return "'" + cleaned
    return cleaned


def main() -> int:
    if len(sys.argv) != 7:
        print(
            "usage: log.py <logfile> <phase> <decision> <why> <evidence> <result>",
            file=sys.stderr,
        )
        return 1

    logfile = Path(sys.argv[1])
    fields = [clean_cell(arg) for arg in sys.argv[2:7]]
    logfile.parent.mkdir(parents=True, exist_ok=True)

    need_header = (not logfile.exists()) or logfile.stat().st_size == 0
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with logfile.open("a", encoding="utf-8", newline="\n") as fh:
        if need_header:
            fh.write("ts\tphase\tdecision\twhy\tevidence\tresult\n")
        fh.write("\t".join([ts, *fields]) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
