"""Disposable reviewer for synthetic test stores only."""
import subprocess
from pathlib import Path

import pytest

from hermeneutic import review_request


@pytest.fixture
def sign_review(tmp_path):
    key = tmp_path / "synthetic"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)

    def sign(memory, lesson_id, reinstate=False):
        policy = Path(f"{memory}.reviewers")
        if not policy.exists():
            policy.write_text("reviewer " + key.with_suffix(".pub").read_text())
        request = review_request(lesson_id, memory=memory, reinstate=reinstate)
        proof = subprocess.run(["ssh-keygen", "-Y", "sign", "-n", "hermeneutic", "-f", key],
                               input=request, capture_output=True, check=True)
        signature = tmp_path / f"{lesson_id}.sig"
        signature.write_bytes(proof.stdout)
        return signature

    return sign
