"""Exercise the registered stable AfterAgent script independently of the preview CLI."""

import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def verify(stable: Path) -> None:
    guide = Path(__file__).resolve().parents[1] / "integrations/gemini-cli/README.md"
    manifest = json.loads((stable / "gemini-extension.json").read_text())
    version = manifest["version"]
    assert manifest["name"] == "hermeneutic" and re.fullmatch(r"\d+\.\d+\.\d+", version)
    commands = [line for line in guide.read_text().splitlines() if line.startswith("gemini extensions install ")]
    assert commands == [f"gemini extensions install https://github.com/hermes-labs-ai/hermeneutic --ref v{version}"]
    assert f'version = "{version}"' in (stable / "pyproject.toml").read_text()

    config = json.loads((stable / "hooks/hooks.json").read_text())
    hook = config["hooks"]["AfterAgent"][0]["hooks"][0]
    assert hook["type"] == "command"
    with TemporaryDirectory(prefix="Gemini extension ") as tmp:
        root = Path(tmp)
        for folder in ("src", "integrations/gemini-cli"):
            shutil.copytree(stable / folder, root / folder)
        command = hook["command"].replace("${extensionPath}", str(root)).replace("${/}", "/")
        script = root / "integrations/gemini-cli/hermeneutic_after_agent.py"
        assert shlex.split(command) == ["python3", str(script)]

        def run(response: str, retry: bool = False) -> dict:
            result = subprocess.run(
                [sys.executable, "-I", "-S", str(script)],
                input=json.dumps({"prompt_response": response, "stop_hook_active": retry}),
                cwd=root, text=True, capture_output=True, timeout=5, check=True,
            )
            return json.loads(result.stdout)

        assert run("Draft ready for review.") == {"decision": "allow"}
        claim = "Done — shipped 14 files, all tests pass."
        assert run(claim)["decision"] == "deny"
        retry = run(claim, retry=True)
        assert retry["decision"] == "allow" and "bounded retry" in retry["systemMessage"]


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
