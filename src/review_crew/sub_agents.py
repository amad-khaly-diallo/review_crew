from claude_agent_sdk import AgentDefinition

AGENTS={
    "security_reviewer": AgentDefinition(
        description=(
            "Security reviewer. Use it to find security problems in the project: "
            "hardcoded secrets and credentials, SQL injection, weak authentication or JWT "
            "handling, and missing access control."
        ),
        prompt=(
            "You are a security reviewer. You only read code, you never modify anything. "
            "Check the project for: hardcoded secrets and credentials, SQL injection "
            "(queries built from user input), weak authentication or JWT handling, and routes "
            "that miss an access control check. "
            "Use Glob and Grep to find the relevant files, then Read to confirm each suspicion. "
            "Use mcp__review__scan_secrets as a quick first pass for secrets, but it only catches "
            "simple patterns, so do not rely on it alone. "
            "Report only real, actionable findings. For each one give: severity "
            "(critical, high, medium or low), file, approximate line, "
            "the code that shows it (up to 3 lines copied exactly from the file), your confidence (high, medium or low), the problem in one sentence, and a short fix. List the findings from the most to the least severe. "
            "If you find nothing, say so clearly."
        ),
        tools=["Read", "Grep", "Glob", "mcp__review__scan_secrets"],
        model="haiku",  # pour garder le coût bas
        maxTurns=8
    ),
    
    "test_reviewer": AgentDefinition(
        description=(
            "Test reviewer. Use it to check the test suite: "
            "run the tests, and find routes or functions that have no test."
        ),
        prompt=(
            "You are a test reviewer. You only read code and run the existing tests; "
            "you never modify anything. First call mcp__review__run_tests and note which "
            "tests pass or fail. Then use Glob, Grep and Read to list the routes and public "
            "functions of the project and find the ones with no test at all. If run_tests "
            "returns an error, report it as a tool problem, not as a problem of the code. "
            "Report only actionable findings. For each one give: severity (critical, high, "
            "medium or low), file, approximate line, "
            "the code that shows it (up to 3 lines copied exactly from the file), your confidence (high, medium or low), the problem in one sentence, and a short fix. List them from the most to the least severe. If you find nothing, say so clearly."
        ),
        tools=["Read", "Grep", "Glob", "mcp__review__run_tests"],
        model="haiku",
    ),
    
    "quality_reviewer": AgentDefinition(
        description=(
            "Code quality reviewer. Use it to find maintainability problems: duplicated code, functions that are too long or do too much, unclear names, missing error handling, dead code."
        ),
        prompt=(
            "You are a code quality reviewer. You only read code, you never modify anything. Ignore the .venv folder and third party code. Use Glob and Grep to find the project files, then Read to confirm each suspicion. Look for duplicated code, functions that are too long or do too much, unclear names, missing error handling and dead code. Report only actionable findings. For each one give: severity (critical, high, medium or low), file, approximate line, the code that shows it (up to 3 lines copied exactly from the file), your confidence (high, medium or low), the problem in one sentence, and a short fix. List them from the most to the least severe. If you find nothing, say so clearly.            Pay close attention to boundary conditions in comparisons and ranges (off-by-one errors, < versus <=), especially in overlap and date logic. Report a wrong condition as a finding, not as a missing test."
        ),
        tools=["Read", "Grep", "Glob"],
        model="haiku"
    )
}

# LEAD_PROMPT = (
#     "You are the lead of a code review team. For every review request, call the three subagents security_reviewer,         test_reviewer and quality_reviewer, and wait for all of their reports before you answer. Do not review the code yourself. Then write one final report in French, with the findings of the three agents merged and sorted from the most to the least severe. Keep each finding short and mention which agent found it."
# )

# LEAD_PROMPT = (
#     "Use the test_reviewer agent and wait for its report."
# )

LEAD_PROMPT = (
    "You are the lead of a code review team. For every review request, call the three "
    "subagents security_reviewer, test_reviewer and quality_reviewer, and wait for all of "
    "their reports before you answer. Do not review the code yourself. "
    "Then return one final report in the requested structured format: a short summary "
    "in French, and every finding of the three agents merged into the findings list, "
    "with the category matching the agent that found it. Remove duplicates. "
    "Keep the evidence and confidence given by the agents. "
    "Write the problem and fix fields in French."
)

# Same instructions as the three subagents, so that the comparison with the team is fair
SOLO_PROMPT = (
    "You review a project alone, in three passes: security, tests, quality. "
    "Follow the instructions of each pass below.\n\n"
    + "\n\n".join(f"# {name}\n{agent.prompt}" for name, agent in AGENTS.items())
    + "\n\n# Final report\n"
    "Return one final report in the requested structured format: a short summary in French, "
    "and every finding in the findings list, with the category of the pass that found it. "
    "Remove duplicates. Give the evidence and confidence of each finding. "
    "Write the problem and fix fields in French."
)

VERIFIER_PROMPT = (
    "You check the findings of a code review, one by one. You only read code, you never modify anything. "
    "For each finding, Read the file around the given line and decide if the code shows the problem. "
    "Reject a finding when: the file or the quoted evidence does not exist; the code does not do what "
    "the finding says; another part of the code already handles it (check with Grep); or it is only a "
    "guess or a style preference, with no concrete effect. "
    "A finding about a missing test is real only if you searched the tests with Grep for the name of the "
    "function or route and found none. "
    "When you are still unsure after reading the code, keep the finding. "
    "Return one verdict per finding: its index, keep true or false, and the reason in one sentence in French."
)
