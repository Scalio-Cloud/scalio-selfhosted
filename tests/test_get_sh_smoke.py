"""End-to-end smoke checks for get.sh and signed index verification (Wave 2B)."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import selfhosted_index  # noqa: E402

GET_SH = ROOT / "get.sh"
SCRIPT = GET_SH.read_text(encoding="utf-8")


def test_get_sh_bash_syntax_valid() -> None:
    res = subprocess.run(["/bin/bash", "-n", str(GET_SH)], capture_output=True, text=True)  # noqa: S603
    assert res.returncode == 0, res.stderr


def test_get_sh_channel_selection_and_rejection() -> None:
    block = re.search(
        r'SETUP_VERSION="[^"]+"\n.*?^ROOT=', SCRIPT, re.S | re.M
    )
    assert block is not None
    snippet = block.group(0).rsplit("ROOT=", 1)[0] + '\nprintf "%s|%s\\n" "$SETUP_IMAGE" "$CADDY_IMAGE"\n'

    for ch, expected in [
        ("public", "scalio-setup:"),
        ("dev", "scalio-setup-dev:latest"),
        ("rc", "scalio-setup-dev:rc"),
    ]:
        res = subprocess.run(  # noqa: S603
            ["/bin/bash", "-c", snippet],
            env={"SCALIO_CHANNEL": ch, "PATH": "/usr/bin:/bin"},
            capture_output=True,
            text=True,
            check=True,
        )
        assert expected in res.stdout

    bad = subprocess.run(  # noqa: S603
        ["/bin/bash", "-c", snippet],
        env={"SCALIO_CHANNEL": "invalid", "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    assert bad.returncode != 0
    assert "SCALIO_CHANNEL" in bad.stderr


def test_index_sign_verify_and_tamper_rejection(tmp_path: Path) -> None:
    key = Ed25519PrivateKey.generate()
    pub_b64 = selfhosted_index.public_key_b64(key)
    payload = {"format": selfhosted_index.FORMAT, "apps": {"citadel": []}}

    selfhosted_index.write_signed(tmp_path, payload, key)
    verified = selfhosted_index.verify(tmp_path, pub_b64)
    assert "citadel" in verified["apps"]

    # Tampered index fails verification
    (tmp_path / "index.json").write_bytes(b'{"format": 1, "apps": {"tampered": []}}')
    with pytest.raises(ValueError, match="signature does not match"):
        selfhosted_index.verify(tmp_path, pub_b64)
