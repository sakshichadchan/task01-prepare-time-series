"""Run the validation cases and record expected vs observed results.

Each case runs prepare_series.py exactly as a user would, then reads the files
it produced. "pass" is written only when observed equals expected.

Run from the project folder:
    py src/run_validation.py
"""

import csv
import shutil
import subprocess
import sys
from pathlib import Path

from prepare_series import DEFAULT_INPUT, PROJECT, prepare, read_rows

SCRIPT = PROJECT / "src" / "prepare_series.py"
SYNTHETIC = PROJECT / "data" / "synthetic"
VALIDATION = PROJECT / "validation"
EVIDENCE = VALIDATION / "evidence"
# Same columns as the supplied validation-template.csv
RESULT_FIELDS = ["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"]


def run_script(input_path, case):
    """Run the pipeline on one file; save its console output as evidence."""
    folder = EVIDENCE / case
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--input", str(input_path), "--output", str(folder)],
        capture_output=True, text=True)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "console.txt").write_text(
        f"input: {input_path.name}\nexit code: {done.returncode}\n\n"
        f"{done.stdout}{done.stderr}", encoding="utf-8")
    return done, folder


def load(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def outputs(folder):
    return [load(folder / f"{name}.csv")
            for name in ("clean_series", "gap_report", "rejected_rows")]


def t01_normal():
    _, folder = run_script(DEFAULT_INPUT, "T01")
    clean, gaps, rejected = outputs(folder)
    keys = [(r["sku"], r["date"]) for r in clean]
    original = load(DEFAULT_INPUT)
    fields = ["date", "sku", "units", "promotion"]
    same = (sorted([r[f] for f in fields] for r in clean)
            == sorted([r[f] for f in fields] for r in original))
    return (f"{len(clean)} clean rows; sorted={keys == sorted(keys)}; "
            f"original values unchanged={same}; gaps={len(gaps)}; rejected={len(rejected)}")


def t02_missing_values():
    _, folder = run_script(SYNTHETIC / "SYNTHETIC_missing_values.csv", "T02")
    clean, _, rejected = outputs(folder)
    units = [r["date"] for r in clean if r["units"] == "" and r["units_missing"] == "1"]
    promo = [r["date"] for r in clean if r["promotion"] == "" and r["promotion_missing"] == "1"]
    return (f"blank units kept and flagged: {', '.join(units)}; "
            f"blank promotion kept and flagged: {', '.join(promo)}; "
            f"rejected: {', '.join(r['reason'] for r in rejected)}")


def t03_constraints():
    _, folder = run_script(SYNTHETIC / "SYNTHETIC_constraint_violation.csv", "T03")
    clean, _, rejected = outputs(folder)
    reasons = "; ".join(f"row {r['source_row']}: {r['reason']}" for r in rejected)
    return f"{len(clean)} clean rows; rejected {len(rejected)} -> {reasons}"


def t04_empty_file():
    empty = SYNTHETIC / "SYNTHETIC_empty.csv"
    empty.write_text("")  # recreated because some upload tools skip empty files
    done, folder = run_script(empty, "T04")
    written = (folder / "clean_series.csv").exists()
    return f"exit code {done.returncode}; {done.stderr.strip()}; clean series written={written}"


def t05_gaps():
    _, folder = run_script(SYNTHETIC / "SYNTHETIC_gaps_unsorted.csv", "T05")
    clean, gaps, _ = outputs(folder)
    keys = [(r["sku"], r["date"]) for r in clean]
    found = "; ".join(f"{g['sku']} {g['missing_date']} detected on {g['detected_on']}"
                      for g in gaps)
    return f"sorted={keys == sorted(keys)}; {len(gaps)} missing days -> {found}"


def t06_no_future():
    """Hide the future at every date and check that past results do not change."""
    lines, differences, checks = [], 0, 0
    for path in (DEFAULT_INPUT, SYNTHETIC / "SYNTHETIC_gaps_unsorted.csv"):
        rows = read_rows(path)
        full_clean, full_gaps, _ = prepare(rows)
        for cutoff in sorted({r["date"] for r in rows}):
            clean, gaps, _ = prepare([r for r in rows if r["date"] <= cutoff])
            same = (clean == [r for r in full_clean if r["date"] <= cutoff]
                    and gaps == [g for g in full_gaps if g["detected_on"] <= cutoff])
            checks += 1
            differences += not same
            lines.append(f"{path.name} | data up to {cutoff} | "
                         f"{len(clean)} rows, {len(gaps)} gaps | "
                         f"{'same as full run' if same else 'DIFFERENT'}")
    folder = EVIDENCE / "T06"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cutoff_checks.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f"{checks} cutoff dates checked; {differences} differences"


# Expected results were worked out by hand from the input files.
CASES = [
    ("T01", "Normal input", t01_normal,
     "160 clean rows; sorted=True; original values unchanged=True; gaps=0; rejected=0",
     "T01/clean_series.csv"),
    ("T02", "Missing or empty input", t02_missing_values,
     "blank units kept and flagged: 2026-01-02; "
     "blank promotion kept and flagged: 2026-01-03; "
     "rejected: date is missing, sku is missing",
     "T02/clean_series.csv"),
    ("T03", "Constraint violation", t03_constraints,
     "2 clean rows; rejected 4 -> row 3: units must be a whole number of 0 or more; "
     "row 4: promotion must be 0 or 1; row 5: date is not a valid YYYY-MM-DD date; "
     "row 7: duplicate date for this sku (first record kept)",
     "T03/rejected_rows.csv"),
    ("T04", "Completely empty file", t04_empty_file,
     "exit code 1; INPUT ERROR: Input file is empty: no header row found; "
     "clean series written=False",
     "T04/console.txt"),
    ("T05", "Unsorted input with known gaps", t05_gaps,
     "sorted=True; 3 missing days -> SKU-A 2026-01-03 detected on 2026-01-05; "
     "SKU-A 2026-01-04 detected on 2026-01-05; SKU-B 2026-01-02 detected on 2026-01-03",
     "T05/gap_report.csv"),
    ("T06", "No future values used", t06_no_future,
     "59 cutoff dates checked; 0 differences",
     "T06/cutoff_checks.txt"),
]


def main():
    if EVIDENCE.exists():
        shutil.rmtree(EVIDENCE)  # only generated evidence lives here
    EVIDENCE.mkdir(parents=True)
    results, log = [], ["VALIDATION LOG (test files are synthetic)", ""]
    for test_id, name, check, expected, evidence in CASES:
        try:
            observed = check()
        except Exception as error:  # a crash is a failed test, not a hidden one
            observed = f"test crashed: {type(error).__name__}: {error}"
        status = "pass" if observed == expected else "fail"
        results.append(dict(zip(RESULT_FIELDS, (
            test_id, name, expected, observed, status, f"validation/evidence/{evidence}"))))
        log += [f"{test_id} {name}: {status.upper()}", f"  expected: {expected}",
                f"  observed: {observed}", f"  evidence: validation/evidence/{evidence}", ""]
    passed = sum(r["pass_fail"] == "pass" for r in results)
    log.append(f"{passed} of {len(results)} cases passed")

    with (VALIDATION / "validation_results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(results)
    text = "\n".join(log) + "\n"
    (VALIDATION / "validation_log.txt").write_text(text, encoding="utf-8")
    print(text)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
