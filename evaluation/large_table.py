"""Clean ten million rows in a new process and record its memory and time.

One process writes a CSV of readings in random order: 500 wells, decimal commas, unreadable cells,
placeholders, rows printed twice and rows that contradict each other. A second, new process runs only
``clean(read_raw(csv), "readings", into=...)`` under ``/usr/bin/time``. The counts must equal those of
the generator, and the peak memory must stay under 2.0 GB: on macOS both the maximum resident size and
the peak footprint, since compressed memory lets one alone flatter.

    python evaluation/large_table.py [--rows 10000000] [--runs 3] [--folder DIR]

The files are removed at the end. Needs the tables extra, from a copy of this repository: ``pip install ".[tables]"``.
"""

import argparse
import hashlib
import json
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

LIMIT_BYTES = 2_000_000_000
WELLS = 500
CHILD = """
import json, sys
import polars
from wellkit import tables
raw = tables.read_raw(sys.argv[1], separator=";")
cleaned = tables.clean(raw, "readings", time_zone="America/Caracas", into=sys.argv[2])
print(json.dumps(dict(cleaned.counts, threads=polars.thread_pool_size(), polars=polars.__version__)))
"""


def generate(path, rows, seed=1):
    """Write the file and return the counts that cleaning it must give."""
    rng = random.Random(seed)
    group = rows // 200  # half a percent of the rows for each kind of disorder
    distinct = rows - 2 * group  # the rest are copies and contradictions of some of them
    chosen = rng.sample(range(distinct), 6 * group)
    repeated, contradicted, unreadable, missing, thousands, spaced = (
        chosen[n * group:(n + 1) * group] for n in range(6))
    kind = bytearray(distinct)
    for code, members in enumerate((unreadable, missing, thousands, spaced), 1):
        for index in members:
            kind[index] = code
    order = list(range(distinct)) + [distinct + n for n in range(2 * group)]
    rng.shuffle(order)
    start = datetime(2025, 1, 1)
    stamps = [str(start + timedelta(minutes=n)) for n in range(distinct // WELLS + 1)]
    originals = repeated + contradicted

    def line(index, changed=False):
        speed = 80 + (index * 7919 % 3200) / 10 + (1 if changed else 0)
        pressure = 100 + (index * 104729 % 9000) / 10
        speed_text = f"{speed:.1f}".replace(".", ",")
        pressure_text = f"{pressure:.1f}".replace(".", ",")
        code = 0 if changed else kind[index]
        if code == 1:
            speed_text = "200/210"
        elif code == 2:
            pressure_text = "s/d"
        elif code == 3:
            pressure_text = f"1.{int(pressure):03d},5"
        elif code == 4:
            speed_text = speed_text.replace(",", " ,")
        return f"Z-{index % WELLS:03d};{stamps[index // WELLS]};{speed_text};{pressure_text}\n"

    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write("Pozo;Fecha hora;RPM;PIP (psig)\n")
        for entry in order:
            if entry < distinct:
                handle.write(line(entry))
            else:
                at = entry - distinct
                handle.write(line(originals[at], changed=at >= group))
    return {
        "rows_read": rows, "set_aside": 4 * group, "accepted": rows - 4 * group,
        "reasons": {"conflicting_rows": 2 * group, "repeated_row": group, "speed_rpm:not_a_number": group},
        "rules": {"missing_marker": group, "thousands_separator": group, "spaces_in_number": group},
    }


def measure(csv, out):
    mac = platform.system() == "Darwin"
    started = time.perf_counter()
    done = subprocess.run(["/usr/bin/time", "-l" if mac else "-v", sys.executable, "-c", CHILD, str(csv), str(out)],
                          capture_output=True, text=True)
    seconds = time.perf_counter() - started
    if done.returncode:
        raise SystemExit(done.stderr)
    found = lambda pattern: int(re.search(pattern, done.stderr)[1])
    if mac:
        memory = {"max_resident_bytes": found(r"(\d+)\s+maximum resident set size"),
                  "peak_footprint_bytes": found(r"(\d+)\s+peak memory footprint")}
    else:
        memory = {"max_resident_bytes": 1024 * found(r"Maximum resident set size \(kbytes\): (\d+)")}
    return json.loads(done.stdout.splitlines()[-1]), memory, seconds


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rows", type=int, default=10_000_000)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--folder")
    options = parser.parse_args()
    folder = Path(tempfile.mkdtemp(dir=options.folder))
    try:
        csv = folder / "readings.csv"
        expected = generate(csv, options.rows)
        print(f"file: {options.rows} rows, {csv.stat().st_size / 1e6:.0f} MB; {platform.platform()}")
        worst, seconds, hashes, failed = {}, [], set(), []
        for run in range(options.runs):
            out = folder / f"out{run}"
            counts, memory, took = measure(csv, out)
            seconds.append(took)
            hashes.add(tuple(hashlib.sha256((out / f"{n}.parquet").read_bytes()).hexdigest()
                             for n in ("rows", "set_aside", "changes", "check")))
            worst = {key: max(value, worst.get(key, 0)) for key, value in memory.items()}
            shown = ", ".join(f"{key[:-6]} {value / 1e9:.3f} GB" for key, value in memory.items())
            print(f"run {run + 1}: {took:.1f} s, {shown}, {counts['threads']} threads, polars {counts['polars']}")
            for key, value in expected.items():
                got = counts[key]
                if key == "rules":
                    got = {name: got.get(name) for name in value}
                if got != value:
                    failed.append(f"run {run + 1}: {key} is {got}, the generator says {value}")
            shutil.rmtree(out)
        print(f"worst: {max(seconds):.1f} s, " + ", ".join(f"{k[:-6]} {v / 1e9:.3f} GB" for k, v in worst.items()))
        print(f"identical output files over {options.runs} runs: {len(hashes) == 1}")
        failed += [f"{key} {value} is not under {LIMIT_BYTES}" for key, value in worst.items() if value >= LIMIT_BYTES]
        if failed:
            raise SystemExit("\n".join(failed))
        print("counts equal the generator's and memory is under 2.0 GB")
    finally:
        shutil.rmtree(folder)


if __name__ == "__main__":
    main()
