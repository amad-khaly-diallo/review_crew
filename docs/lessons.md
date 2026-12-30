# Choices, failures and costs

This page tells what went wrong while building review-crew, what was decided and why, and what it all cost. The failures are the most useful part: most of them were only found by running the tool for real.

## Failures

**The score was wrong for weeks.** Early reports scored 4/5 on the sandbox. One of the five bugs (`slot-boundary`, a `<` that should be `<=`) had in fact never been planted, so 4/5 was really 4/4. Since then, every planted bug has an automated proof: a test that passes only while the bug exists, checked in CI by `evals/run.py --check`.

**The test project could not run its own tests.** The sandbox had missing imports, and its test database pointed at `localhost:5432`, which on my machine was the Postgres of another project. Its `clean_database` fixture deletes every row. It now uses in-memory SQLite unless told otherwise.

**The scoring rule was changed after reading the holdout.** The first rule counted three well-described `billing` bugs as missed because they were filed under another category. I changed the rule (a stricter regex for "found in another category", and a separate "misfiled" column) after reading those reports. That is a leak from the holdout into the method. It is disclosed here and in the README rather than hidden.

**`Grep` could read `.env`.** The `PreToolUse` hook checks the path a tool asks for. A `Grep` on the whole folder asks for `.`, so the hook let it through and the results contained the keys of `.env`. A paid test confirmed the leak, then confirmed the fix: `Read(...)` deny rules, which also apply to folder-wide searches.

**The tool found a real hole in itself.** Run on its own branch, review-crew pointed out that a pull request could edit `.review-crew.toml` to add its own files to `ignore` and hide them from the review. The configuration is now read from the base branch. The same review also claimed that the `Read(...)` rules do not cover `Grep`, which the paid test above disproves. A reviewer that is right on one finding and wrong on the next is exactly why the verifier exists.

**A green check on an empty review.** On the first real pull request of another project, the second run returned "review not finished, the subagents are still running" with zero findings, and the GitHub check passed. The lead had started its three subagents in the background and answered without waiting. A hook now refuses background subagents. One clean run after the fix does not prove the bug is gone, since the lead does not choose the background every time, but the hook makes that path impossible.

**I misdescribed my own tool.** I expected that first pull request, which only added a workflow and a TOML file, to cost nothing because "the tool only reviews Python". It reviewed both files and cost one cent. It also found that a comment I had written in that TOML file was wrong.

**A test made real API calls.** When the verifier was turned on by default, one CLI test went through the real verifier. The test failed, and `audit.jsonl` showed three small real calls, one per run of the suite. An autouse fixture now makes any real verifier call fail the test suite.

**`run_tests` blocked the event loop.** It ran `pytest` synchronously inside an async tool, which froze the whole agent loop for the duration of the tests. It now runs in a thread.

## Choices

**`haiku` everywhere.** A review costs one to three cents, so it can run on every push and in the evals. A stronger model for one agent is a configuration away (`[models]` in `.review-crew.toml`), and is set up for measurement as `team-sonnet-quality`.

**Read-only, enforced in several places.** Tool lists, deny rules, a `PreToolUse` hook and a permission callback each cover what another misses. The CLAUDE.md of the repository lists the five places that must agree when a tool changes.

**The verifier filters in Python, not in the prompt.** The lead could have been asked to drop unproven findings itself. Instead, a separate agent returns one verdict per finding, and `apply_verdicts` removes the rejected ones. That is testable offline, and it does not depend on the lead following instructions. It fails open: no verdict means the finding is kept, and no usable answer means the report is kept.

**Measure the same review before and after.** `team-verified` saves the report of the team and the report after the verifier. Comparing two separate sets of runs would mix the effect of the verifier with the variance between reviews.

**A holdout that is never used for tuning.** `billing` is only run after the prompts are fixed. The exception is the scoring rule above.

**GitHub Action: `pull_request` only, pinned commits.** `pull_request_target` would give the API key to the code of any fork. The example workflow pins both actions to a commit and cancels a running review when a new push arrives. Pinning was itself a finding of review-crew on its first real pull request.

## Costs

All costs are the ones reported by the SDK.

| What | Cost |
|---|---|
| One review of a small project, team only | $0.01 to $0.03 |
| The verifier, per review | under $0.01 |
| One review in CI of a two-file pull request | $0.01 |
| All saved eval runs (12 reviews) | $0.22 |
| The run recorded for the demo GIF (team and verifier) | $0.024 |
| Everything spent on the work described here (evals, leak test, self-review, CI runs, demo) | about $0.33 |

The budget cap is $0.60 per pass, and the verifier has its own. The caps were never reached in these runs.

## Not done yet

- Comparing the team with a single agent (`solo`) and with a stronger quality reviewer (`team-sonnet-quality`). Both are wired in `evals/run.py`.
- Larger and messier test projects. The planted bugs are small and classic.
