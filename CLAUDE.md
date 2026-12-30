# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A learning project built on the Claude Agent SDK for Python: a lead agent and three subagents review a Python project read-only and return a severity-ranked report. `README.fr.md` is the detailed reference, including known limitations; `README.md` is a shorter English version, and `docs/lessons.md` records failures, choices and costs. Keep all three in sync when behaviour or measured results change. Code, comments and agent prompts are mostly in English; report text (`summary`, `problem`, `fix`) is generated in French.

## Commands

```bash
uv sync                                                 # Python >= 3.13; needs ANTHROPIC_API_KEY in the environment
uv run review-crew sandbox                              # full review, then a follow-up question loop
uv run review-crew sandbox --resume "$(cat reports/last-session.txt)"   # follow-up questions only
uv run review-crew . --ci --diff main                   # review this branch without prompts (paid)
uv run python evals/score.py reports/report-<stamp>.json                # score a report against the planted bugs
```

A review makes paid API calls (capped at $0.60) and is interactive: it asks for `y` on stdin before running tests, then loops on questions until an empty line. `score.py` is offline and free.

```bash
uv run pytest                                           # this repo's own tests: offline, free
uv run pytest tests/test_hooks.py -k symlink            # a single test
uv run ruff check                                       # CI runs ruff and pytest; `ruff format` is not enforced
```

The tests in `sandbox/tests` belong to the reviewed project and run in its own `.venv`, with the env vars that `run_tests` sets:

```bash
cd sandbox && JWT_SECRET_KEY=test-secret DATABASE_URL=sqlite:///./test.db .venv/bin/python -m pytest -q tests/test_booking.py
```

They use an in-memory SQLite database unless `TEST_DATABASE_URL` is set. Beware when setting it: the `clean_database` fixture deletes every row before each test.

## Architecture

`options.py:team_options` wires everything into one `ClaudeAgentOptions`; `main.py` runs the interactive review and `evals/run.py` reuses the same options without a human. The reviewed folder (`target`) is the agents' `cwd` and is passed to factories that close over it (`make_review_server`, `make_block_sensitive_reads`). `reports/` and `audit.jsonl`, in contrast, are resolved from `__file__` to this repo's root.

Tool access is controlled in several places that must agree. To add or change a tool, check each one:

1. The tool itself, registered in `make_review_server` (`tools.py`) and exposed as `mcp__review__<name>`.
2. The `tools` list of each subagent in `AGENTS` (`sub_agents.py`), plus its prompt.
3. `allowed_tools` / `disallowed_tools` in `options.py`. Tools in `allowed_tools` run without asking.
4. `ask_before_running` (`permissions.py`), the `can_use_tool` callback for anything not pre-approved. It denies unknown tools by default. `run_tests` is deliberately left out of `allowed_tools` so that it reaches this human prompt; `StructuredOutput` must stay allowed here or no report is returned.
5. Hooks (`hooks.py`): `PreToolUse` on `Read|Grep|Glob` blocks `.env*`, `.venv*`, ignored paths and paths outside the target. It only sees the requested path, so the `Read(...)` rules in `disallowed_tools` are what hides these files from a folder-wide Grep (checked with a real run: do not remove them); `PreToolUse` on `Agent` refuses `run_in_background`, otherwise the lead may return an empty report before the subagents finish (seen in CI); `PostToolUse` logs every call to `audit.jsonl`.

After the team, `verify.py` runs a separate read-only verifier (`verifier_options`, `VERIFIER_PROMPT`) on the report; Python code drops the findings it rejects (`apply_verdicts`), and it fails open. On by default (`verify` in the config, `--no-verify`). Its budget is separate, so a review can cost up to twice `budget_usd`. `Finding.evidence` and `Finding.confidence` have defaults only so that old reports still load; the JSON schema marks them required.

The `Report` Pydantic model (`report.py`) is the shared contract: its JSON schema is the lead's `output_format`, `main.py` validates and saves it, and `evals/score.py` parses it. The severity values are repeated in `SEVERITY_ORDER` (`main.py`) and in the subagent prompts; the category values are repeated in the `expected.json` files.

`--diff BASE` (`changes.py`) adds the `get_diff` MCP tool, changes the question sent to the lead, and drops findings about untouched files. Without it, prompts and tools must stay identical to what the evals measured. In this mode `.review-crew.toml` (`config.py`) is read from BASE, never from the branch under review.

`--ci` never prompts: `run_tests` is refused unless `--allow-tests`. Exit codes: 0 ok, 1 blocking finding, 2 error or no report. `action.yml` wraps this for GitHub.

## Evaluation

`sandbox/` is a gitignored FastAPI reservation API with deliberately planted bugs, listed in `evals/expected.json`. Do not fix them: they are the eval's ground truth. A bug counts as found when one finding matches its file suffix, category and at least one keyword (`score.py:matches`). In another category, the finding must match the bug's stricter `elsewhere` regex, and the bug is reported as misfiled. Reports up to 2026-12-15 score 4/5 because `slot-boundary` (`<=` in `is_slot_taken`, `sandbox/data.py`) was only planted afterwards.

`evals/cases/<name>/` holds the versioned cases measured by `evals/run.py`: `project/` (what the agents see, copied to a temp folder), `expected.json` and `proofs/`. `--check`, `--summary` and a run without options are free; `--yes` makes paid API calls, so ask first.

- Each bug needs a `snippet` found exactly once in its file, and a `test_<id>` in `proofs/test_bugs.py` that passes only while the bug exists (`untested` words instead for the `tests` category). Keep hints about the bugs out of `project/`.
- `billing` is the holdout: never tune prompts by looking at it.
- Results in `evals/results/` are reused, not recomputed. Clear them after changing a prompt, a model or a case.
- `SOLO_PROMPT` is built from the subagent prompts, so the solo/team comparison stays fair when they change.
