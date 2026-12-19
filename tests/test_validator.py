import csv
import json
import tempfile
import unittest
from pathlib import Path
from scripts.validate_results import API_LABELS, evaluate_and_write, percentile, validate

THRESHOLDS = Path(__file__).resolve().parents[1] / "config/thresholds.json"

class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.jtl = self.dir / "input.jtl"

    def write_samples(self, elapsed=100, failed=False, incomplete=False):
        with self.jtl.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["timeStamp", "elapsed", "label", "success", "threadName"])
            for i, label in enumerate(API_LABELS[:-1] if incomplete else API_LABELS):
                writer.writerow([1000 + i * 200, elapsed, label, "false" if failed and i == 0 else "true", "user-1"])
            writer.writerow([1000, 9999, "TXN::Shopping journey", "true", "user-1"])

    def test_passing_and_transaction_excluded(self):
        self.write_samples()
        summary = validate(self.jtl, THRESHOLDS, 1, 1)
        self.assertEqual(summary["status"], "PASS")
        self.assertEqual(summary["metrics"]["total_requests"], 6)
        self.assertEqual(summary["metrics"]["average_ms"], 100)
        self.assertEqual(summary["transaction_samples_excluded"], 1)
        self.assertAlmostEqual(summary["metrics"]["throughput_rps"], 6 / 1.1)

    def test_threshold_equal_fails(self):
        self.write_samples(elapsed=500)
        self.assertEqual(validate(self.jtl, THRESHOLDS)["status"], "FAIL")

    def test_failed_request(self):
        self.write_samples(failed=True)
        self.assertEqual(validate(self.jtl, THRESHOLDS)["status"], "FAIL")

    def test_incomplete(self):
        self.write_samples(incomplete=True)
        summary = validate(self.jtl, THRESHOLDS, 1, 1)
        self.assertEqual(summary["status"], "FAIL")
        self.assertTrue(summary["completeness_issues"])

    def test_timed_run_ends_early(self):
        self.write_samples()
        self.assertEqual(validate(self.jtl, THRESHOLDS, 1, expected_duration=30)["status"], "FAIL")

    def test_missing_file(self):
        code = evaluate_and_write(self.jtl, THRESHOLDS, self.dir)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads((self.dir / "summary.json").read_text())["status"], "INVALID")

    def test_empty_file(self):
        self.jtl.write_text("")
        with self.assertRaises(ValueError):
            validate(self.jtl, THRESHOLDS)

    def test_malformed_sample(self):
        self.jtl.write_text("timeStamp,elapsed,label,success,threadName\n1000,abc,API::Login,true,user-1\n")
        with self.assertRaises(ValueError):
            validate(self.jtl, THRESHOLDS)

    def test_bad_threshold(self):
        self.write_samples()
        bad = self.dir / "bad.json"
        bad.write_text('{"average_ms": -1}')
        with self.assertRaises(ValueError):
            validate(self.jtl, bad)

    def test_outputs_and_failure_code(self):
        self.write_samples(elapsed=1001)
        self.assertEqual(evaluate_and_write(self.jtl, THRESHOLDS, self.dir), 1)
        self.assertTrue((self.dir / "summary.txt").exists())

    def test_percentile(self):
        self.assertEqual(percentile([5], .95), 5)
        self.assertAlmostEqual(percentile([10, 20, 30], .95), 29)

    def test_infrastructure_failure(self):
        self.write_samples()
        code = evaluate_and_write(self.jtl, THRESHOLDS, self.dir, 1, 1, execution_issues=["Report failed"])
        self.assertEqual(code, 1)

if __name__ == "__main__":
    unittest.main()
