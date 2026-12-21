"""Verify the documented Qwen installation and replay its native Stop hook."""

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import urllib.request

CLI = "https://registry.npmjs.org/@qwen-code/qwen-code/-/qwen-code-0.23.2.tgz"
SHA512 = "OthkaYnzRauVopk9yhgbQUfbsQo/B45fB76yHo863gRiv2cp8NmDOs1+79KxPb0zoi/G3fC6OvUHVgqdCCcFJQ=="


def verify(stable: Path, home: Path) -> None:
    guide = Path(__file__).resolve().parents[1] / "integrations/qwen-code/README.md"
    manifest = json.loads((stable / "qwen-extension.json").read_text())
    version = manifest["version"]
    assert manifest["name"] == "hermeneutic" and re.fullmatch(r"\d+\.\d+\.\d+", version)
    source = "https://github.com/hermes-labs-ai/hermeneutic"
    args = ["extensions", "install", source, "--ref", f"v{version}", "--consent"]
    assert "qwen " + " ".join(args) in guide.read_text().splitlines()

    with urllib.request.urlopen(CLI, timeout=30) as response:
        archive = response.read()
    assert hashlib.sha512(archive).digest() == base64.b64decode(SHA512)
    subprocess.run(["tar", "-xzf", "-"], cwd=home, input=archive, check=True)
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "NO_COLOR": "1", "CI": "true"}

    def qwen(command):
        return subprocess.run(
            ["node", str(home / "package/cli-entry.js"), *command],
            cwd=home, env=env, check=True, text=True, timeout=90, stdout=subprocess.PIPE,
        ).stdout

    print(qwen(args))
    listing = qwen(["extensions", "list"])
    print(listing)
    assert f"hermeneutic ({version})" in listing and "Origin: QwenCode" in listing
    root = home / ".qwen/extensions/hermeneutic"
    files = [Path("qwen-extension.json"), Path(manifest["hooks"]),
             Path("integrations/qwen-code/hermeneutic_stop.py")]
    files += [p.relative_to(stable) for p in (stable / "src/hermeneutic").rglob("*.py")]
    for path in files:
        assert (root / path).read_bytes() == (stable / path).read_bytes(), path

    config = json.loads((root / manifest["hooks"]).read_text())
    hook = config["hooks"]["Stop"][0]["hooks"][0]
    command = hook["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(root))
    script = root / "integrations/qwen-code/hermeneutic_stop.py"
    assert hook["type"] == "command" and shlex.split(command) == ["python3", str(script)]
    env["HERMENEUTIC_QWEN_STATE_DIR"] = str(home / "markers")

    def stop(text):
        payload = {"hook_event_name": "Stop", "session_id": "qa", "stop_hook_active": True,
                   "timestamp": "2026-12-13T00:00:00Z", "last_assistant_message": text}
        result = subprocess.run(
            [sys.executable, "-I", "-S", str(script)], cwd=home, env=env,
            input=json.dumps(payload), capture_output=True, check=True, text=True, timeout=5,
        )
        return json.loads(result.stdout)

    assert stop("Draft ready for review.") == {"continue": True}
    claim = "Done — shipped 14 files, all tests pass."
    assert stop(claim)["decision"] == "block"
    retry = stop(claim)
    assert retry["continue"] and "bounded retry" in retry["systemMessage"]
    assert stop(claim)["decision"] == "block"
    assert stop("Draft ready for review.") == {"continue": True}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Qwen profile ") as tmp:
        verify(Path(sys.argv[1]).resolve(), Path(tmp))
