import re
import os
import subprocess
from typing import Any
from pathlib import Path
import json
from claude_agent_sdk import create_sdk_mcp_server, tool

SANDBOX = Path(__file__).resolve().parents[2] / "sandbox"
# SANDBOX_DIR = Path(__file__).resolve().parents[2] / "sandbox"

SECRET_PATTERN = re.compile(
    r"""^\s*[\w.]*(password|secret|api_key|token)\w*(\s*:\s*[^=]+)?\s*=\s*["'][^"']+["']""",
    re.IGNORECASE,
)

@tool(
    "run_tests",
    "Run the pytest suite of the sandbox project and return its output. "
    "Use it to check which tests pass or fail. Takes no arguments.",
    {},
)
async def run_tests(args: dict[str, Any]) -> dict[str, Any]:
    command = [
        str(SANDBOX / ".venv" / "bin" / "python"),
        "-m", "pytest", "-q", "--disable-warnings", "--tb=short",
    ]
    try:
        result = subprocess.run(
            command,
            cwd=SANDBOX,
            env={
                "PATH": os.environ["PATH"],
                "JWT_SECRET_KEY": "test-secret",
                "DATABASE_URL": "sqlite:///./test.db",  # your working value
            },
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return {
            "content": [{"type": "text", "text": "pytest timed out after 30 s"}],
            "is_error": True,
        }
    except OSError as error:
        return {
            "content": [{"type": "text", "text": f"could not start pytest: {error}"}],
            "is_error": True,
        }

    output = result.stdout + result.stderr
    tail = "\n".join(output.splitlines()[-40:])
    text = f"pytest exit code: {result.returncode}\n{tail}"

    # 0 = all passed, 1 = some tests failed: both are normal results.
    # Any other code means pytest itself could not do its job.
    if result.returncode not in (0, 1):
        return {"content": [{"type": "text", "text": text}], "is_error": True}
    return {"content": [{"type": "text", "text": text}]}


def find_secrets(root: Path) -> list[dict]:
    findings = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            if SECRET_PATTERN.search(line):
                findings.append(
                    {
                        "file": str(path.relative_to(root)),
                        "line": number,
                        "text": line.strip(),
                    }
                )
    return findings


@tool(
    "scan_secrets",
    "Scan the project for hard-coded secrets (password, secret, api_key, token assigned to a string literal).",
    {},
)
async def scan_secrets_tool(args):
    finding = find_secrets(SANDBOX)
    text = json.dumps(finding, indent=2) if finding else "No hard-coded secrets found."
    return {
        "content": [
            {
                "type": "text",
                "text": text
            }
        ]
    }

review_server = create_sdk_mcp_server(name="review", tools=[scan_secrets_tool, run_tests])