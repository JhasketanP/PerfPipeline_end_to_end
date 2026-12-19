# PerfPipeline — Automated Performance Testing with JMeter and CI/CD
[README.md](https://github.com/user-attachments/files/36596270/README.md)

A lightweight, end-to-end performance testing framework for a simulated e-commerce REST API. Built to demonstrate the core skills of an early-career performance test engineer: realistic API journeys, token correlation, CSV parameterisation, non-GUI JMeter execution, performance reporting and automated quality gates.

## Problem statement

Manual performance execution and report review slow down release feedback. A release may pass functional tests while introducing slower APIs or higher error rates. PerfPipeline runs a repeatable performance check in CI and fails the job when its configured acceptance criteria are missed.

## Architecture

```mermaid
flowchart LR
    Repo[GitHub repository] --> CI[GitHub Actions or Azure DevOps]
    CI --> App[Start Flask and check health]
    CI --> JM[Run JMeter CLI]
    JM <-->|REST APIs| App
    JM --> JTL[CSV JTL results]
    JTL --> HTML[JMeter HTML dashboard]
    JTL --> PY[Python quality gate]
    PY --> Gate{Thresholds satisfied?}
    Gate -->|Yes| OK[Pipeline passes]
    Gate -->|No| BAD[Pipeline fails]
    HTML --> Artifacts[Published artifacts]
    PY --> Artifacts
    JTL --> Artifacts
```

## Key features

- Seven local REST endpoints with session-scoped carts and dynamic bearer tokens.
- Five configurable JMeter plans; no custom plugins required.
- 500 synthetic users and six product records, recycled safely for repeated iterations.
- HTTP defaults, CSV data, JSON extraction, assertions, transaction controller, scoped headers and think time.
- Automated JTL parsing, p90/p95/p99, throughput, error rate and strict quality gates.
- Cross-platform run scripts, application health check, cleanup and HTML report generation.
- GitHub Actions and Azure DevOps, with smoke defaults and heavier scenarios available manually.
- Python unit tests and interview preparation documentation.

## Stack

Apache JMeter 5.6.3 (pinned), Java 17 recommended, Python 3.12, Flask 3.1.2, REST, CSV, JSON, GitHub Actions, Azure DevOps, YAML. No database or paid cloud services are needed.

## Repository structure

```text
PerfPipeline/
├── .github/workflows/performance-test.yml
├── application/
│   ├── app.py
│   ├── data.py
│   └── requirements.txt
├── jmeter/                     # baseline, load, stress, spike, endurance .jmx
├── test-data/                  # users.csv, products.csv
├── scripts/
│   ├── generate_plans.py
│   ├── install_jmeter.sh
│   ├── run_tests.py
│   ├── run_tests.bat
│   ├── run_tests.sh
│   └── validate_results.py
├── config/thresholds.json
├── tests/                      # API and validator unit tests
├── docs/                       # architecture, strategy, execution, troubleshooting, interview, resume, validation
├── reports/.gitkeep            # generated results stay out of Git
├── azure-pipelines.yml
├── requirements.txt
├── .gitignore
├── LICENSE
└── README.md
```

## Quick start

Install [Python](https://www.python.org/downloads/), Java 17 (e.g. [Temurin](https://adoptium.net/temurin/releases/)) and [Apache JMeter 5.6.3](https://archive.apache.org/dist/jmeter/binaries/). Extract JMeter and add its `bin` directory to your PATH. Open a terminal inside the repository.

### Windows (Command Prompt)

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
java -version
jmeter -v
python -m unittest discover -s tests -v
scripts\run_tests.bat --scenario baseline
```

If you have no PATH entry, use `python scripts/run_tests.py --scenario baseline --jmeter "C:\tools\apache-jmeter-5.6.3\bin\jmeter.bat"`.

### Linux/macOS (terminal)

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
java -version
jmeter -v
python -m unittest discover -s tests -v
bash scripts/run_tests.sh --scenario baseline
```

The runner starts Flask on loopback, checks `/health`, generates JTL and HTML reports, validates thresholds and stops the application. A new timestamped report directory is created for each run. If port 5000 is in use, pass `--port 5001`.

## Test scenarios

| Scenario | Users | Ramp-up | Iterations | Duration | Purpose |
|---|---:|---:|---:|---:|---|
| Baseline | 1 | 1 s | 1 | — | Functional and response-time reference |
| Load | 50 | 30 s | 5 | — | Expected workload example (1,500 API requests if complete) |
| Stress | 200 | 120 s | Unlimited | 180 s | Ramp gradually toward a high load |
| Spike | 100 | 1 s | 3 | — | Abrupt ramp from idle; observe burst response |
| Endurance | 20 | 10 s | Unlimited | 1,800 s | Check sustained performance over 30 minutes |

The fixed-loop scenarios specify total virtual users, not a guaranteed simultaneous peak. Early threads may finish during ramp-up. Timed scenarios keep looping until the scheduler stops them. The stress scenario is a high-load probe, not proof of a breaking point. Use gradual experiments to find capacity.

Laptop-friendly examples (run from repository root):

```sh
python scripts/run_tests.py --scenario load --users 5 --rampup 3 --loops 2
python scripts/run_tests.py --scenario stress --users 10 --rampup 5 --duration 20
python scripts/run_tests.py --scenario spike --users 10 --rampup 1 --loops 2
python scripts/run_tests.py --scenario endurance --users 5 --rampup 3 --duration 60
```

The runner restricts load to the included loopback application. Heavy runs are opt-in. Start small and monitor CPU/memory, especially on a laptop.

## Shopping journey

| Step | Endpoint | Validation |
|---|---|---|
| Login | POST /api/login | 200 + valid token pattern, extract `$.token` |
| Browse | GET /api/products | 200 + non-empty product list |
| Search | GET /api/search?q=... | 200 + expected product ID |
| Cart | POST /api/cart | 200 + added status |
| Order | POST /api/order | 201 + placed status |
| Logout | POST /api/logout | 200 + logged_out status |

Authentication uses `Authorization: Bearer ${auth_token}` in the protected controller. No cookies are required. Each login creates a separate session cart, and logout invalidates the token. A failing assertion stops that thread, so invalid authentication does not cascade through dependent requests.

## JMeter GUI (for debugging)

1. Start Flask separately: `python application/app.py`.
2. In Command Prompt or terminal run `jmeter`, then File → Open → `jmeter/baseline-test.jmx`.
3. Expand the Thread Group. Inspect CSV Data Set Config, HTTP defaults, the transaction controller, JSON Extractor under Login and scoped Authorization header.
4. Defaults use paths relative to the JMX file (the sibling `test-data` directory). If necessary replace the CSV filenames with absolute paths.
5. Add a View Results Tree listener temporarily, run one virtual user, inspect response status and body. The synthetic token should change per login.
6. Stop Flask with Ctrl+C. Remove heavy listeners before running real load.

## JMeter CLI (manual)

Start Flask in one terminal. In a second terminal, from the repository root, use a **new** output directory; JMeter report output cannot already contain files.

Linux:
```sh
mkdir -p reports/manual-1
jmeter -n -t jmeter/load-test.jmx -l reports/manual-1/results.jtl -e -o reports/manual-1/html -Jhost=127.0.0.1 -Jport=5000 -Jusers=5 -Jrampup=3 -Jloops=2 -Jusers_csv="$PWD/test-data/users.csv" -Jproducts_csv="$PWD/test-data/products.csv"
python scripts/validate_results.py reports/manual-1/results.jtl --expected-users 5 --expected-loops 2 --output reports/manual-1
```

Windows Command Prompt:
```bat
mkdir reports\manual-1
jmeter -n -t jmeter\load-test.jmx -l reports\manual-1\results.jtl -e -o reports\manual-1\html -Jhost=127.0.0.1 -Jport=5000 -Jusers=5 -Jrampup=3 -Jloops=2 "-Jusers_csv=%CD%\test-data\users.csv" "-Jproducts_csv=%CD%\test-data\products.csv"
python scripts\validate_results.py reports\manual-1\results.jtl --expected-users 5 --expected-loops 2 --output reports\manual-1
```

For timed plans use `-Jloops=-1 -Jduration=30` and `--expected-duration 30` in the validator. Property documentation and additional commands: [execution guide](docs/execution-guide.md). Only target this local demo or a separately authorized test environment.

## Performance metrics and acceptance criteria

| Metric | Meaning | Demo threshold |
|---|---|---|
| Average response time | Mean request completion time | Strictly below 500 ms |
| Min/max | Fastest/slowest request | Informational |
| p90/p95/p99 | Response-time percentiles via linear interpolation | p95 strictly below 1,000 ms |
| Throughput | API requests per second across observed request window | Informational |
| Error rate | Failed API samples / all API samples × 100 | Strictly below 1% |
| Success rate | Successful API samples / all API samples × 100 | Informational |

Response time includes network/server time; latency in JMeter is time to first response byte. A 95th percentile of 300 ms means roughly 95% of samples completed in 300 ms or less. Metrics are computed over API samplers only; the separate journey-level `TXN::` samples are excluded to avoid double counting. JMeter's dashboard can report transaction timings separately and may use a different percentile algorithm or throughput time window.

Edit `config/thresholds.json` to change the demo thresholds. These are not universal SLAs; real criteria must be agreed based on business needs and test environment. Equal to a limit is a failure. The runner also checks expected thread/request counts for fixed-loop tests and approximate duration plus observed thread coverage for timed tests. Standalone validation without expected counts cannot prove run completeness.

## Reports

Each run creates:
- `results.jtl` — CSV raw results
- `html/index.html` — JMeter standard dashboard; keep the full html folder together
- `summary.json` and `summary.txt` — API-only metrics and gate decision
- `run-config.json` — workload parameters
- Application/JMeter/dashboard logs

Open the dashboard in a browser. Inspect response-time distribution, throughput/error graphs and statistics. The Python summary is the CI quality gate. Exit codes: 0 pass, 1 thresholds/completeness/execution fail, 2 invalid or missing input. Reports are generated before gate validation and saved even if the gate fails, whenever data exists.

See [validation notes](docs/validation.md) for actual local smoke evidence and limitations.

## GitHub Actions

1. Create a new public or private GitHub repository named `PerfPipeline`.
2. Push the *contents* of this directory, including the hidden `.github` folder.
3. Open Actions; select **Performance quality gate**. Pushes and pull requests run a small smoke test.
4. To select a larger workload, click **Run workflow**, choose a scenario and set users, ramp-up, loops or duration.
5. Download the `performance-reports` artifact from the completed workflow, even if the quality gate failed. Extract it and open `html/index.html`.

## Azure DevOps

1. In Azure DevOps create a project, then Pipelines → New pipeline → GitHub.
2. Authorize your repository; choose **Existing Azure Pipelines YAML file**.
3. Select `/azure-pipelines.yml`, save and run.
4. Manual runs offer scenario, users, ramp-up, loops and duration parameters.
5. Inspect the performance step and download the `performance-reports` artifact. Microsoft-hosted parallel job availability and permissions depend on your Azure account.

Both CI definitions install Java/JMeter/Python, execute unit tests, run the same portable runner and always attempt artifact publication. No secret credentials are needed for the demo.

## Troubleshooting

- **JMeter not found:** add JMeter's bin to PATH or specify its executable with `--jmeter`.
- **Connection refused:** check app logs and port; let runner launch the app, or start Flask for manual tests.
- **401:** verify CSV credentials, JSON extraction and the protected Authorization scope.
- **CSV file not found:** pass absolute file paths as shown above.
- **Dashboard won't generate:** use a fresh output folder and default JMeter CSV save fields.
- **Quality gate failed:** inspect summary, assertion failures and sample counts. Do not relax limits just to make a build green.

More: [test strategy](docs/test-strategy.md) · [architecture](docs/architecture.md) · [troubleshooting](docs/troubleshooting.md) · [interview guide](docs/interview-guide.md) · [resume description](docs/resume-content.md).

## Future improvements

- Compare comparable load-run results to a committed historical baseline.
- Add per-endpoint thresholds and more realistic workload distribution.
- Monitor CPU/memory on a separate test server; use production-like deployment with approval.
- Add a CI schedule for controlled short regression runs.

## Author

**Jhasaketan Prusty** — Performance Testing / System Engineering  
GitHub: add your profile URL · LinkedIn: add your profile URL

MIT License. Synthetic data only; the app is intentionally a local testing demo, not a production e-commerce backend.

# PerfPipeline_end_to_end
Automated API performance testing framework using Apache JMeter, Python, Flask, GitHub Actions and Azure DevOps with configurable performance quality gates and HTML reporting.
