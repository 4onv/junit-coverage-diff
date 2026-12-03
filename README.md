# JUnit Coverage Diff

**A green test run can lose coverage while keeping the same test count.** Compare two sets of JUnit XML reports and catch baseline test cases that disappear or become skipped.

## Try it

Download [junit_coverage_diff.py](https://github.com/4onv/junit-coverage-diff/releases/latest/download/junit_coverage_diff.py) and run it with Python 3.11 or later. It uses only the standard library.

```sh
python junit_coverage_diff.py demo
```

```text
Synthetic JUnit comparison
Test case records: 3 -> 3
FAIL | 2 fewer non-skipped records for baseline tests
  MISSING ["Synthetic checkout", "apply coupon"]: 1 passed -> absent
  REDUCED ["Synthetic checkout", "confirm order"]: 1 passed -> 1 skipped
  ADDED ["Synthetic checkout", "preview receipt"]: absent -> 1 passed
```

## Compare reports

Generate JUnit XML on the base and candidate revisions with the same runner, projects, filters, and test configuration. Supply all reports for the lane under review.

```sh
python junit_coverage_diff.py diff --before base/shard-1.xml base/shard-2.xml --after candidate/shard-1.xml candidate/shard-2.xml --json
```

The command walks the case records, and ignores aggregate suite counters, timings, and logs. It groups cases by `(classname, name)`, with the nearest named suite as a fallback for a missing classname. Repeated records count separately within the same identity. Additions with a different identity do not offset a loss.

The gate exits **0** if every baseline identity keeps at least as many non-skipped records, **1** if any identity loses them, and **2** for unreadable or unsupported input. Failures and errors count as present, non-skipped records, so keep the runner's own pass/fail gate. The synthetic `demo` exits 0 after showing an illustrative loss.

## Scope

This compares what the reports say. It does not measure line coverage, prove a test body ran, infer renames, detect flaky tests, or verify that every expected shard was uploaded. A renamed case appears as a removal and an addition. If the reporter reuses case identities across projects, compare each project separately. A skipped case in the baseline does not create a requirement to run it later.

Inputs are UTF-8 JUnit-style XML with `testsuite` or `testsuites` roots. The parser accepts namespaced and nested suites and recognizes `failure`, `error`, and `skipped` elements. It rejects DTDs and reports over 16 MiB, and accepts up to 64 reports and 100,000 case records per side. Reports expose test names and group names. Review them before sharing.

Run `python -m unittest discover -s tests -v` for the unit suite. `python tests/check_node_reports.py` also checks two genuine JUnit reports produced by Node.js 24 or newer from synthetic tests. [December 2 research](docs/research-2026-12-02.md)
