"""Read JMeter CSV results, calculate API-only metrics, and enforce a quality gate."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
API_LABELS = ("API::Login", "API::Products", "API::Search", "API::Cart", "API::Order", "API::Logout")
METRICS = ("average_ms", "p95_ms", "error_pct")

def percentile(values, fraction):
    """Linear interpolation between sorted observations (including endpoints)."""
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    left = math.floor(index)
    right = math.ceil(index)
    return ordered[left] + (ordered[right] - ordered[left]) * (index - left)

def read_samples(path):
    samples = []
    ignored = 0
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"timeStamp", "elapsed", "label", "success", "threadName"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("JTL needs timestamp, elapsed, label, success and threadName columns")
        for line, row in enumerate(reader, 2):
            if None in row or any(row.get(key) is None for key in required):
                raise ValueError(f"Malformed JTL row {line}")
            if row["label"].startswith("TXN::"):
                ignored += 1
                continue
            if row["label"] not in API_LABELS:
                raise ValueError(f"Unexpected sample label in row {line}: {row['label']}")
            try:
                start, elapsed = int(row["timeStamp"]), int(row["elapsed"])
                success = row["success"].lower()
                if start <= 0 or elapsed < 0 or success not in ("true", "false") or not row["threadName"]:
                    raise ValueError
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Invalid sample data at row {line}") from exc
            samples.append((start, elapsed, success == "true", row["label"], row["threadName"]))
    if not samples:
        raise ValueError("No API samples found. The test may not have executed.")
    return samples, ignored

def calculate_metrics(samples):
    durations = [sample[1] for sample in samples]
    total = len(samples)
    passed = sum(sample[2] for sample in samples)
    # JTL timeStamp is the request start, elapsed is its full response time.
    span_ms = max(s[0] + s[1] for s in samples) - min(s[0] for s in samples)
    return {
        "total_requests": total, "successful_requests": passed, "failed_requests": total - passed,
        "average_ms": mean(durations), "min_ms": min(durations), "max_ms": max(durations),
        "p90_ms": percentile(durations, .90), "p95_ms": percentile(durations, .95),
        "p99_ms": percentile(durations, .99), "throughput_rps": total / max(span_ms / 1000, .001),
        "success_pct": passed / total * 100, "error_pct": (total - passed) / total * 100,
        "observed_seconds": span_ms / 1000,
    }

def read_thresholds(path):
    thresholds = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(thresholds, dict):
        raise ValueError("Thresholds must be a JSON object")
    for key in METRICS:
        value = thresholds.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"Threshold {key} must be a finite positive number")
    if thresholds["error_pct"] > 100:
        raise ValueError("error_pct must be no greater than 100")
    return {key: thresholds[key] for key in METRICS}

def validate(jtl, threshold_path, expected_users=None, expected_loops=None, expected_duration=None):
    samples, ignored = read_samples(jtl)
    thresholds = read_thresholds(threshold_path)
    metrics = calculate_metrics(samples)
    counts = Counter(sample[3] for sample in samples)
    threads = {sample[4] for sample in samples}
    problems = []
    if expected_users is not None and len(threads) != expected_users:
        problems.append(f"Expected {expected_users} distinct threads; saw {len(threads)}")
    if expected_loops is not None:
        if expected_users is None or expected_loops < 1:
            raise ValueError("Fixed-loop check requires positive expected users and loops")
        expected = expected_users * expected_loops
        for label in API_LABELS:
            if counts[label] != expected:
                problems.append(f"{label}: expected {expected}, saw {counts[label]}")
        per_thread = Counter((sample[4], sample[3]) for sample in samples)
        if any(per_thread[thread, label] != expected_loops for thread in threads for label in API_LABELS):
            problems.append("At least one thread did not execute every expected API iteration")
    if expected_duration is not None:
        # Allow small scheduling/startup gaps; timed runs can end mid-journey.
        if metrics["observed_seconds"] < max(expected_duration - 3, expected_duration * .80):
            problems.append(f"Timed run ended early ({metrics['observed_seconds']:.2f}s observed; expected ~{expected_duration}s)")
        if counts["API::Logout"] == 0:
            problems.append("Timed run contains no completed shopping journey")
        if len({s[4] for s in samples if s[3] == "API::Logout"}) != len(threads):
            problems.append("At least one active thread completed no shopping journey")
    checks = [
        {"metric": key, "actual": metrics[key], "threshold": thresholds[key],
         "operator": "<", "status": "PASS" if metrics[key] < thresholds[key] else "FAIL"}
        for key in METRICS
    ]
    status = "PASS" if not problems and all(c["status"] == "PASS" for c in checks) else "FAIL"
    return {"status": status, "metrics": metrics, "checks": checks,
            "completeness_issues": problems, "request_counts": dict(counts),
            "distinct_threads": len(threads), "transaction_samples_excluded": ignored,
            "completeness_mode": "fixed loops" if expected_loops is not None else "timed" if expected_duration is not None else "not checked (standalone)"}

def format_summary(summary):
    lines = ["PerfPipeline performance quality gate", "=" * 40]
    if "error" in summary:
        lines.append("Invalid result: " + summary["error"])
    else:
        lines.append(f"{'Metric':24} {'Actual':>12} {'Required':>13} {'Status':>7}")
        for check in summary["checks"]:
            lines.append(f"{check['metric']:24} {check['actual']:12.2f} {'< ' + str(check['threshold']):>13} {check['status']:>7}")
        lines.append("\nAPI metrics (excluding TXN samples):")
        lines.extend(f"  {key}: {value:.4f}" if isinstance(value, float) else f"  {key}: {value}"
                     for key, value in summary["metrics"].items())
        lines.append(f"  Transaction samples excluded: {summary['transaction_samples_excluded']}")
        lines.append(f"  Completeness: {summary['completeness_mode']}")
        lines.extend("  INCOMPLETE: " + problem for problem in summary["completeness_issues"])
    lines.extend("  EXECUTION: " + problem for problem in summary.get("execution_issues", []))
    lines.append("\nOverall: " + summary["status"])
    return "\n".join(lines) + "\n"

def evaluate_and_write(jtl, thresholds, output, expected_users=None, expected_loops=None,
                       expected_duration=None, execution_issues=None):
    try:
        summary = validate(jtl, thresholds, expected_users, expected_loops, expected_duration)
    except (OSError, ValueError, csv.Error) as exc:
        summary = {"status": "INVALID", "error": str(exc)}
    if execution_issues:
        summary["execution_issues"] = execution_issues
        if summary["status"] == "PASS":
            summary["status"] = "FAIL"
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    message = format_summary(summary)
    (output / "summary.txt").write_text(message, encoding="utf-8")
    print(message)
    return {"PASS": 0, "FAIL": 1, "INVALID": 2}[summary["status"]]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jtl", type=Path)
    parser.add_argument("--thresholds", type=Path, default=ROOT / "config/thresholds.json")
    parser.add_argument("--output", type=Path, default=ROOT / "reports/validation")
    parser.add_argument("--expected-users", type=int)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--expected-loops", type=int)
    group.add_argument("--expected-duration", type=int)
    args = parser.parse_args()
    return evaluate_and_write(args.jtl, args.thresholds, args.output, args.expected_users,
                              args.expected_loops, args.expected_duration)

if __name__ == "__main__":
    raise SystemExit(main())
