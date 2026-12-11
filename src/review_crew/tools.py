import re
from pathlib import Path
import json
from claude_agent_sdk import create_sdk_mcp_server, tool

SANDBOX = Path(__file__).parents[2] / "sandbox"

SECRET_PATTERN = re.compile(
    r"""^\s*[\w.]*(password|secret|api_key|token)\w*(\s*:\s*[^=]+)?\s*=\s*["'][^"']+["']""",
    re.IGNORECASE,
)

def scan_secrets(root: Path) -> list[dict]:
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