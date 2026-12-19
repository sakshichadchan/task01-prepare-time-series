"""Task 01 - Prepare time series.

Sorts the practice data by SKU and date, and detects missing days using only
the current row and earlier rows of the same SKU (never future rows).

Run from the project folder:
    py src/prepare_series.py
Optional:
    py src/prepare_series.py --input some.csv --output some_folder
"""

import argparse
import csv
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = PROJECT / "data" / "original" / "practice-data.csv"
DEFAULT_OUTPUT = PROJECT / "output"
WORKING_COPY = PROJECT / "data" / "working" / "practice-data-working-copy.csv"

INPUT_FIELDS = ["date", "sku", "units", "promotion"]
CLEAN_FIELDS = INPUT_FIELDS + [
    "previous_date",
    "days_since_previous",
    "missing_days_before",
    "gap_flag",
    "units_missing",
    "promotion_missing",
]
GAP_FIELDS = ["sku", "missing_date", "detected_on", "previous_date", "cause"]
REJECTED_FIELDS = ["source_row"] + INPUT_FIELDS + ["reason"]


class InputError(Exception):
    """The input file cannot be processed at all."""


def read_rows(path):
    """Read the CSV as text and remember each record's row number in the file."""
    path = Path(path)
    if not path.is_file():
        raise InputError(f"Input file not found: {path.name}")
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise InputError("Input file is empty: no header row found")
        missing = [f for f in INPUT_FIELDS if f not in reader.fieldnames]
        if missing:
            raise InputError(f"Missing required column(s): {', '.join(missing)}")
        rows = []
        for record in reader:
            row = {f: (record[f] or "").strip() for f in INPUT_FIELDS}
            row["source_row"] = reader.line_num
            rows.append(row)
    if not rows:
        raise InputError("Input file has a header but no data rows")
    return rows


def parse_date(text):
    """Return a date for strict YYYY-MM-DD text, otherwise None."""
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == text else None


def find_problem(row):
    """Return why a row breaks a documented constraint, or None if it is valid.

    Blank units or promotion are NOT rejected: they are kept blank and flagged.
    """
    if not row["date"]:
        return "date is missing"
    if parse_date(row["date"]) is None:
        return "date is not a valid YYYY-MM-DD date"
    if not row["sku"]:
        return "sku is missing"
    if row["units"] and not (row["units"].isascii() and row["units"].isdigit()):
        return "units must be a whole number of 0 or more"
    if row["promotion"] not in ("", "0", "1"):
        return "promotion must be 0 or 1"
    return None


def validate(rows):
    """Split rows into accepted and rejected. Nothing is dropped silently."""
    accepted, rejected, seen = [], [], set()
    for row in rows:
        problem = find_problem(row)
        key = (row["sku"], row["date"])
        if problem is None and key in seen:
            problem = "duplicate date for this sku (first record kept)"
        if problem:
            rejected.append({**row, "reason": problem})
        else:
            seen.add(key)
            accepted.append(row)
    return accepted, rejected


def detect_gaps(sorted_rows, rejected=()):
    """Walk forward through sorted rows and flag missing days.

    The only memory is `previous`: the last date already seen for each SKU.
    A gap is therefore reported on the first record AFTER it, and no row is
    ever changed by a later row.
    """
    rejected_keys = {(r["sku"], r["date"]) for r in rejected}
    previous, clean, gaps = {}, [], []
    for row in sorted_rows:
        sku, today = row["sku"], parse_date(row["date"])
        before = previous.get(sku)
        days = (today - before).days if before else None
        missing_days = days - 1 if before else 0
        clean.append({
            **{f: row[f] for f in INPUT_FIELDS},
            "previous_date": before.isoformat() if before else "",
            "days_since_previous": days if before else "",
            "missing_days_before": missing_days,
            "gap_flag": int(missing_days > 0),
            "units_missing": int(row["units"] == ""),
            "promotion_missing": int(row["promotion"] == ""),
        })
        for offset in range(1, missing_days + 1):
            missing = (before + timedelta(days=offset)).isoformat()
            gaps.append({
                "sku": sku,
                "missing_date": missing,
                "detected_on": row["date"],
                "previous_date": before.isoformat(),
                "cause": ("record rejected" if (sku, missing) in rejected_keys
                          else "no record in input"),
            })
        previous[sku] = today
    return clean, gaps


def prepare(rows):
    """Full pipeline in memory: validate -> sort -> detect gaps."""
    accepted, rejected = validate(rows)
    # ISO dates sort correctly as text.
    accepted.sort(key=lambda r: (r["sku"], r["date"]))
    clean, gaps = detect_gaps(accepted, rejected)
    return clean, gaps, rejected


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build_summary(input_name, total, clean, gaps, rejected):
    lines = [
        "TIME SERIES PREPARATION SUMMARY (synthetic practice data)",
        f"Input file: {input_name}",
        f"Input rows: {total}",
        f"Clean rows: {len(clean)}",
        f"Rejected rows: {len(rejected)}",
        f"Missing days detected: {len(gaps)}",
        f"Blank units kept and flagged: {sum(r['units_missing'] for r in clean)}",
        f"Blank promotion kept and flagged: {sum(r['promotion_missing'] for r in clean)}",
        "",
        "Coverage by SKU:",
    ]
    by_sku = {}
    for row in clean:
        by_sku.setdefault(row["sku"], []).append(row)
    last_overall = max((r["date"] for r in clean), default="")
    notes = []
    for sku, rows in by_sku.items():
        first, last = rows[0]["date"], rows[-1]["date"]
        missing = sum(r["missing_days_before"] for r in rows)
        lines.append(f"  {sku}: {len(rows)} rows, {first} to {last}, "
                     f"{missing} missing day(s) inside the series")
        if last < last_overall:
            notes.append(f"  {sku} ends on {last}, before the last date in the "
                         f"file ({last_overall}).")
    if notes:
        lines += ["", "Series that end early (information only, not counted as gaps,",
                  "because no later record of that SKU exists to confirm a gap):"] + notes
    return "\n".join(lines) + "\n"


def run(input_path, output_dir):
    """Read the input, write all output files, and return the summary text."""
    rows = read_rows(input_path)
    clean, gaps, rejected = prepare(rows)
    summary = build_summary(Path(input_path).name, len(rows), clean, gaps, rejected)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "clean_series.csv", CLEAN_FIELDS, clean)
    write_csv(output_dir / "gap_report.csv", GAP_FIELDS, gaps)
    write_csv(output_dir / "rejected_rows.csv", REJECTED_FIELDS, rejected)
    (output_dir / "summary.txt").write_text(summary, encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sort series by SKU and detect gaps.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    try:
        source = args.input
        if source.resolve() == DEFAULT_INPUT and source.is_file():
            # Work on a separate copy so the original is never touched.
            WORKING_COPY.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, WORKING_COPY)
            source = WORKING_COPY
        print(run(source, args.output))
    except InputError as error:
        print(f"INPUT ERROR: {error}", file=sys.stderr)
        return 1
    print(f"Files written to: {args.output.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
