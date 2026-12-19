"""One portable entry point: start Flask, run JMeter, report, validate, clean up."""
import argparse
import json
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from generate_plans import SCENARIOS
from validate_results import evaluate_and_write

ROOT = Path(__file__).resolve().parents[1]
SAVE_ARGS = [
    "-Jjmeter.save.saveservice.output_format=csv",
    "-Jjmeter.save.saveservice.print_field_names=true",
    "-Jjmeter.save.saveservice.timestamp_format=ms",
    "-Jjmeter.save.saveservice.time=true",
    "-Jjmeter.save.saveservice.label=true",
    "-Jjmeter.save.saveservice.successful=true",
    "-Jjmeter.save.saveservice.thread_name=true",
    "-Jsampleresult.timestamp.start=true",
]

def wait_for_health(process, port):
    for _ in range(50):
        if process.poll() is not None:
            raise RuntimeError("Flask exited; see application.log")
        try:
            with urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
                if json.load(response).get("status") == "ok":
                    return
        except (OSError, ValueError):
            time.sleep(.2)
    raise RuntimeError("Flask health check failed; see application.log")

def run(args):
    default_users, default_ramp, default_loops, default_duration = SCENARIOS[args.scenario]
    users = default_users if args.users is None else args.users
    rampup = default_ramp if args.rampup is None else args.rampup
    timed = default_duration is not None
    loops = default_loops if args.loops is None else args.loops
    duration = default_duration if args.duration is None else args.duration
    if not 1 <= users <= 500 or not 0 <= rampup <= 3600 or not 0 <= args.think_ms <= 10000:
        raise ValueError("Use 1–500 users, 0–3600s ramp-up and 0–10000ms think time")
    if not 1024 <= args.port <= 65535:
        raise ValueError("Port must be 1024–65535")
    if timed and (loops != -1 or not rampup + 5 <= duration <= 3600):
        raise ValueError("Timed tests require loops=-1 and duration at least ramp-up + 5s (max 3600s)")
    if not timed and (not 1 <= loops <= 100 or args.duration is not None):
        raise ValueError("Fixed-loop tests require 1–100 loops and no duration")
    output = (args.output or ROOT / "reports" / datetime.now(timezone.utc).strftime("run-%Y%m%d-%H%M%S-%f")).resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output directory is not empty: {output}. Choose a new folder.")
    output.mkdir(parents=True, exist_ok=True)
    config = {"scenario": args.scenario, "users": users, "rampup": rampup,
              "loops": loops, "duration": duration, "think_ms": args.think_ms, "port": args.port}
    (output / "run-config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    print(f"Run configuration: {config}\nReports: {output}", flush=True)
    issues = []
    process = None
    jtl = output / "results.jtl"
    try:
        jmeter = shutil.which(args.jmeter)
        if not jmeter:
            raise RuntimeError("JMeter not found on PATH. Install JMeter or use --jmeter <path>.")
        # Prevent accidentally testing a pre-existing application on this port.
        with socket.socket() as sock:
            sock.settimeout(0.5)
            if sock.connect_ex(("127.0.0.1", args.port)) == 0:
                raise RuntimeError(f"Port {args.port} already has a listener; choose --port")
        with (output / "application.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable, str(ROOT / "application/app.py"), "--port", str(args.port)],
                                       stdout=log, stderr=subprocess.STDOUT, cwd=ROOT)
            wait_for_health(process, args.port)
            cmd = [jmeter, "-n", "-t", str(ROOT / "jmeter" / f"{args.scenario}-test.jmx"),
                   "-l", str(jtl), "-j", str(output / "jmeter.log"),
                   "-Jhost=127.0.0.1", f"-Jport={args.port}", f"-Jusers={users}",
                   f"-Jrampup={rampup}", f"-Jloops={loops}", f"-Jthink_ms={args.think_ms}",
                   f"-Jusers_csv={ROOT / 'test-data/users.csv'}",
                   f"-Jproducts_csv={ROOT / 'test-data/products.csv'}", *SAVE_ARGS]
            if timed:
                cmd.append(f"-Jduration={duration}")
            result = subprocess.run(cmd, cwd=ROOT, check=False)
            if result.returncode:
                issues.append(f"JMeter exited {result.returncode}")
            if process.poll() is not None:
                issues.append("Flask exited during the test")
            if jtl.exists() and jtl.stat().st_size:
                # Separate dashboard command so a failed quality gate still has a report.
                report = subprocess.run([jmeter, "-g", str(jtl), "-o", str(output / "html"),
                                         "-j", str(output / "dashboard.log"), *SAVE_ARGS],
                                        cwd=ROOT, check=False)
                if report.returncode or not (output / "html/index.html").exists():
                    issues.append("JMeter HTML report generation failed")
            else:
                issues.append("JMeter did not write a result file")
    except (OSError, RuntimeError) as exc:
        issues.append(str(exc))
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    return evaluate_and_write(jtl, args.thresholds, output, expected_users=users,
                              expected_loops=None if timed else loops,
                              expected_duration=duration if timed else None, execution_issues=issues)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=SCENARIOS, default="baseline")
    parser.add_argument("--users", type=int)
    parser.add_argument("--rampup", type=int)
    parser.add_argument("--loops", type=int)
    parser.add_argument("--duration", type=int)
    parser.add_argument("--think-ms", type=int, default=100)
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--jmeter", default="jmeter")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--thresholds", type=Path, default=ROOT / "config/thresholds.json")
    args = parser.parse_args()
    try:
        return run(args)
    except ValueError as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    raise SystemExit(main())
