# review-crew

English · [Français](README.fr.md)

A team of Claude agents reviews a Python project, read-only, and returns a report ranked by severity. It can review a whole project, only the changes of a branch, or every pull request through a GitHub Action.

It is a learning project built on the [Claude Agent SDK for Python](https://github.com/anthropics/claude-agent-sdk-python), not a product. What makes it more than a demo is that every claim below is measured, including the unflattering ones. The choices, the failures and the costs are told in [docs/lessons.md](docs/lessons.md).

![A review of the billing project](docs/demo.gif)

## How it works

```mermaid
flowchart LR
    CLI["review-crew"] --> LEAD["Lead agent"]
    LEAD --> SEC["security_reviewer"]
    LEAD --> TST["test_reviewer"]
    LEAD --> QUA["quality_reviewer"]
    SEC & TST & QUA -->|findings| LEAD
    LEAD -->|"report (JSON schema)"| VER["verifier"]
    VER -->|verdicts| PY["Python drops the rejected findings"]
    PY --> OUT["Terminal, JSON file or PR comment"]
```

- **Three specialised subagents.** Each one has a single topic, its own tools and its own context: security (secrets, SQL injection, auth, access control), tests (runs the suite, finds untested code) and quality (error handling, boundary conditions, dead code). The lead does not read code. It merges their findings into a `Report` validated by Pydantic.
- **Every finding carries proof.** `evidence` holds the lines of code that show the problem, copied verbatim, and `confidence` is `high`, `medium` or `low`.
- **A verifier rereads the code of each finding** and rejects those it cannot confirm. The filtering is done by Python code, not by trusting the lead. When unsure, the verifier keeps the finding, and if it gives no usable answer the report is kept unchanged.
- **Two custom tools** are served by an in-process MCP server: `scan_secrets` and `run_tests` (plus `get_diff` in diff mode).
- **Every agent runs on `haiku`** by default. A typical review costs one to three cents.

## Safeguards

The agents read untrusted code, so they are boxed in at several layers that must agree:

- **Read-only.** `Bash`, `Write`, `Edit` and `NotebookEdit` are disallowed. The user's and the reviewed project's Claude settings are ignored (`setting_sources=[]`), since the latter could run hooks.
- **No secrets, no escape.** A `PreToolUse` hook refuses any path outside the reviewed folder or through `.env*` and `.venv*`. The hook only sees the requested path, so `Read(...)` deny rules also hide these files from a folder-wide `Grep`. A paid run showed that without these rules, `Grep` returned the keys of `.env`.
- **Tests only with consent.** `run_tests` goes through a `can_use_tool` callback: interactive mode asks for `y`, `--ci` refuses unless `--allow-tests`. Tests run with a reduced environment and a timeout.
- **No early answer.** Another hook refuses background subagents. In CI, the lead once launched them in the background and returned an empty report, with a green check.
- **The branch under review cannot change the rules.** In diff mode, `.review-crew.toml` is read from the base branch, so a pull request cannot hide its own files.
- **Budgets and an audit log.** Turns and dollars are capped. Every tool call is logged to `audit.jsonl`, without the content of the responses.

## Quick start

Python 3.13+ and [uv](https://docs.astral.sh/uv/) are needed.

```bash
uv sync
export ANTHROPIC_API_KEY=...
uv run review-crew path/to/project                  # full review, then follow-up questions
uv run review-crew path/to/project --ci --diff main # only the changes of this branch, no prompt
```

| Option | Effect |
|---|---|
| `--diff BASE` | review only the changes since `BASE`, including uncommitted ones |
| `--ci` | never prompt; exit code 1 on a blocking finding, 2 on an error or a missing report |
| `--fail-on high` | lowest blocking severity with `--ci` |
| `--allow-tests` | run the project's tests without asking (only for code you trust) |
| `--markdown file.md` | also write the report as a GitHub comment |
| `--no-verify` | skip the verifier |
| `--resume SESSION_ID` | reopen a previous session to ask more questions |

A `.review-crew.toml` at the root of the reviewed project can set `budget_usd`, `test_timeout_s`, `ignore`, `verify`, the model of each agent and `[test_env]`.

### On GitHub

```yaml
on: pull_request

permissions:
  contents: read
  pull-requests: write

concurrency:
  group: review-crew-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  review:
    # Pull requests from forks have no access to the key
    if: github.event.pull_request.head.repo.full_name == github.repository
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          fetch-depth: 0
          persist-credentials: false
      # Pin a commit you have read: the API key goes through this action
      - uses: amad-khaly-diallo/review_crew@<commit-sha>
        with:
          anthropic-api-key: ${{ secrets.ANTHROPIC_API_KEY }}
```

The action comments on the pull request and updates the same comment at each push. It only runs on `pull_request`, never on `pull_request_target`, which would hand the key to the code of any fork.

## Evaluation

`evals/cases/` holds three small versioned projects with 18 planted bugs. Each security or quality bug has a proof: a test that passes only while the bug exists.

| Project | Role | Bugs |
|---|---|---|
| `reservation` | tuning: prompts may be adjusted by looking at it | 8 |
| `billing` | holdout: never used to tune a prompt | 10 |
| `inventory` | no planted bug, to count false alarms | 0 |

```bash
uv run python evals/run.py --check    # every planted bug is real (free)
uv run python evals/run.py            # what would run and its maximum cost (free)
uv run python evals/run.py --yes      # run the reviews (paid)
uv run python evals/run.py --summary  # results table (free)
```

A bug counts as found when a finding names its file, its category and one of its keywords. A finding that matches no planted bug is counted as "unlisted". It is not necessarily wrong, so `inventory` is the closest measure of false alarms.

### Results: the verifier

Three reviews per project. Each review is scored before and after the verifier, so both columns compare the same findings. `billing` was run last, and nothing was tuned afterwards.

| Project | Bugs found, before → after | Unlisted findings, before → after | Mean cost, before → after | Mean time, before → after |
|---|---|---|---|---|
| `billing` (holdout) | 9.0/10 → 9.0/10 | 7.0 → 5.3 | $0.01 → $0.02 | 44 s → 62 s |
| `reservation` (tuning) | 7.7/8 → 7.7/8 | 17.3 → 15.0 | $0.02 → $0.03 | 66 s → 97 s |
| `inventory` (no bug) | - | 8.3 → 4.0 | $0.01 → $0.01 | 32 s → 47 s |

- The verifier lost no planted bug.
- All 27 rejected findings were read by hand. They were style preferences, missing tests that actually existed, or false statements about the code. Two or three rejections are debatable.
- It is not consistent: the same finding can be kept in one review and rejected in another. It mostly removes low-severity noise.
- The bugs that were missed (an SQL injection once out of three, a hardcoded signing key twice, a shared mutable default once) were already missed by the team, before the verifier.

## Known limitations

- The planted bugs are small and classic. A real project is harder, and three reviews per project say little about variance.
- The comparison with a single agent (`solo`) and with a stronger model (`team-sonnet-quality`) is wired in `evals/run.py` but not measured yet.
- `run_tests` expects `.venv/bin/python` in the reviewed folder (Linux or macOS).
- `scan_secrets` only reads `.py` files and only catches simple assignments.
- The verifier has its own budget, so a review can cost up to twice `budget_usd`.
- Costs are the ones reported by the SDK.

## Development

```bash
uv run pytest       # offline and free, no API call
uv run ruff check
```

CI runs ruff, pytest and `evals/run.py --check` on every pull request.

## License

[MIT](LICENSE)
