# Task 01: Prepare time series

ML Engineer Internship, Curriculum V2. This is a simulated demand forecasting project. **All data is synthetic practice data.**

## 1. Problem statement

A demand forecast needs a clean daily history for each product (SKU). If dates are out of order or days are missing, a model can learn the wrong pattern. If the preparation step looks at later dates, future information leaks into the past and the forecast looks better than it really is.

**The task:** sort dates by SKU and detect gaps without using future values. The output is a clean series. Building the forecast itself is not part of this task.

## 2. Requirements and where each is met

| Requirement | Where |
|---|---|
| Sort dates by SKU | `output/clean_series.csv`, tests T01 and T05 |
| Detect gaps without future values | `detect_gaps` in `src/prepare_series.py`, tests T05 and T06 |
| Clean series | `output/clean_series.csv` |
| Use `practice-data.csv`, keep the original, use a working copy | `data/original/`, `data/working/` |
| Do not silently replace missing values | Blanks stay blank and are flagged, test T02 |
| Normal, missing and constraint-violation tests | T01, T02, T03 in `validation/validation_results.csv` |
| Expected result, observed result and evidence | `validation/` |
| Assumptions, setup and limitations | Sections 3, 5 and 9 |
| Original-to-output workflow | Section 4 |

## 3. Setup and how to run

You need Python 3.8 or newer. It was tested with Python 3.12 on Windows 10. There are no packages to install.

**Easiest way on Windows:** double-click `RUN_PROJECT.bat`.

**Or from a terminal opened in this folder:**

```
py src/prepare_series.py
py src/run_validation.py
```

On Mac or Linux, use `python3` instead of `py`.

To try another file with the same four columns:

```
py src/prepare_series.py --input data/synthetic/SYNTHETIC_gaps_unsorted.csv --output output_demo
```

## 4. Workflow from original to output

1. **Original:** `data/original/practice-data.csv` is only read, never changed.
2. **Working copy:** it is copied to `data/working/`, and processing uses that copy.
3. **Validate:** every row is checked against the constraints in section 5. Invalid rows go to `rejected_rows.csv` with a reason.
4. **Sort:** valid rows are sorted by `sku`, then `date`.
5. **Detect gaps:** the script moves forward through each SKU, remembering only the last date it has seen. If the next date is more than one day later, the days between are recorded as missing.
6. **Save:** the results are written to `output/`.

**Why this uses no future values:** a gap is recorded on the first row *after* it. For example, with records on 2 January and 5 January, the missing days are reported on 5 January. The 2 January row does not change, because on that day nobody could know a gap was coming.

## 5. Input assumptions and constraints

| Field | Meaning | Rule |
|---|---|---|
| `date` | Day of the record | Required, a real date in `YYYY-MM-DD` format |
| `sku` | Synthetic product identifier, kept as text | Required |
| `units` | Units, a fictional practice value | Whole number, 0 or more. Blank is kept and flagged |
| `promotion` | Promotion, a fictional practice value | `0` or `1`. Blank is kept and flagged |

Assumptions made, because the data dictionary does not state them:

- Each SKU should have one record per calendar day, weekends included.
- `promotion` is a yes/no flag, where 1 means a promotion was running.
- A SKU can have only one record per date. If there are two, the first in the file is kept and the later one is rejected.
- A missing day means "unknown", not "zero sales". No rows or values are invented for it.
- A SKU's series starts at its first record, so earlier days are not counted as gaps.

## 6. Output files

| File | Contents |
|---|---|
| `output/clean_series.csv` | **The main deliverable:** the sorted, checked series |
| `output/gap_report.csv` | One row per missing day |
| `output/rejected_rows.csv` | Invalid rows and the reason for each |
| `output/summary.txt` | Row counts and date coverage |

`gap_report.csv` and `rejected_rows.csv` contain only a header for the supplied data, because it has no gaps and no invalid rows.

Columns added to the four original fields in `clean_series.csv`:

| Column | Meaning |
|---|---|
| `previous_date` | Previous record date for this SKU. Blank on its first row |
| `days_since_previous` | Days since that record. 1 means no gap |
| `missing_days_before` | Number of days missing just before this row |
| `gap_flag` | 1 if there is a gap just before this row |
| `units_missing`, `promotion_missing` | 1 if that value was blank in the input |

## 7. Results on the supplied data

| SKU | Rows | First date | Last date | Gaps inside the series |
|---|---|---|---|---|
| SKU-01 | 54 | 2026-01-01 | 2026-02-23 | 0 |
| SKU-02 | 53 | 2026-01-01 | 2026-02-22 | 0 |
| SKU-03 | 53 | 2026-01-01 | 2026-02-22 | 0 |

All 160 input rows are in the clean series, and none were rejected.

**Changes made:** the rows were reordered by SKU and date, and six helper columns were added. No original value was changed.

**Finding:** SKU-02 and SKU-03 have no record for 2026-02-23, the last date in the file. This is reported in `summary.txt` but not counted as a gap, because no later record of those SKUs confirms one. The file may simply have been cut off at that point.

## 8. Validation

| Test | What it checks | Result |
|---|---|---|
| T01 | Normal input: the supplied 160 rows | Pass |
| T02 | Missing values are kept and flagged; rows without a date or SKU are rejected | Pass |
| T03 | Constraint violations: negative units, bad promotion, impossible date, duplicate | Pass |
| T04 | A completely empty file stops with a clear error | Pass |
| T05 | Unsorted data with three known missing days | Pass |
| T06 | Future rows are hidden at each of 59 cutoff dates; past results never change | Pass |

T01 to T03 are the cases in the supplied template. T04 to T06 are extra. The supplied data has no gaps, so T05 uses a small synthetic file to prove that detection works.

- `validation/validation_results.csv`: the completed template, with expected, observed and evidence
- `validation/validation_log.txt`: a readable test log
- `validation/evidence/`: the files produced by each test
- `data/synthetic/`: the test inputs, created for this project and labelled `SYNTHETIC`

## 9. Limitations

- Only daily data is supported. Weekly data or planned closing days would be reported as gaps.
- Gaps are detected but not filled. Filling them is a modelling decision for a later step.
- A gap is only confirmed when the next record of that SKU arrives, so days missing at the very end are noted rather than counted.
- Unusually high or low units are not checked, because the brief gives no limits.
- The data covers less than two months, which is too short to show yearly patterns.

## 10. Submission checklist

- [x] Clean series is present
- [x] Input and output files open and are identifiable
- [x] README covers tools, steps, assumptions and limitations
- [x] Sorting and gap detection without future values are demonstrated
- [x] At least three validation cases with expected, observed and evidence
- [x] No passwords, keys, personal or confidential data
- [x] Test logs are readable and sample data is labelled synthetic
- [ ] Repository or shared link works (do this when submitting)
