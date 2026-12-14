"""scalio-update runs a downloaded get.sh only with a valid get.sh.sig (BL-1081), and get.sh pins its images."""
import base64
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import selfhosted_index as si  # noqa: E402

UPDATE = (ROOT / "image" / "scalio-update.sh").read_text(encoding="utf-8")
GET_SH = (ROOT / "get.sh").read_text(encoding="utf-8")


def embedded_key() -> str:
    return re.search(r'^PUBLIC_KEY="([A-Za-z0-9+/=]{44})"$', UPDATE, re.M).group(1)


def run_verify(tmp_path: Path, public_b64: str, data: bytes, sig: str) -> int:
    f, s = tmp_path / "get.sh", tmp_path / "get.sh.sig"
    f.write_bytes(data)
    s.write_text(sig, encoding="utf-8")
    func = re.search(r"^verify_sig\(\) \{.*?^\}\n", UPDATE, re.S | re.M).group(0)
    prog = f'PUBLIC_KEY="{public_b64}"\n{func}verify_sig "$1" "$2"\n'
    cmd = ["/bin/bash", "-c", prog, "x", str(f), str(s)]
    return subprocess.run(cmd, env={"PATH": "/usr/bin:/bin"}, capture_output=True, check=False).returncode  # noqa: S603


def test_update_key_is_the_index_key():
    index = json.loads((ROOT / "index" / "index.json").read_text(encoding="utf-8"))
    assert si.key_id(embedded_key()) == index["key"]


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl missing")
def test_verify_sig_accepts_only_the_right_signature(tmp_path):
    key = Ed25519PrivateKey.generate()
    pub = si.public_key_b64(key)
    data = b"#!/usr/bin/env bash\necho hallo\n"
    good = base64.b64encode(key.sign(data)).decode() + "\n"
    assert run_verify(tmp_path, pub, data, good) == 0
    assert run_verify(tmp_path, pub, data + b"rm -rf /\n", good) != 0
    other = base64.b64encode(Ed25519PrivateKey.generate().sign(data)).decode()
    assert run_verify(tmp_path, pub, data, other) != 0
    assert run_verify(tmp_path, pub, data, "kein base64 !!") != 0
    assert run_verify(tmp_path, pub, data, "") != 0


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl missing")
def test_sign_file_matches_the_shell_check(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    f = tmp_path / "get.sh"
    f.write_bytes(b"#!/usr/bin/env bash\n")
    seed = base64.b64encode(key.private_bytes_raw()).decode()
    monkeypatch.setenv("SELFHOSTED_SIGNING_KEY", seed)
    assert si.main(["sign-file", str(f)]) == 0
    sig = (tmp_path / "get.sh.sig").read_text(encoding="utf-8")
    assert si.main(["verify-file", str(f), "--public-key", si.public_key_b64(key)]) == 0
    assert run_verify(tmp_path, si.public_key_b64(key), f.read_bytes(), sig) == 0
    f.write_bytes(b"#!/usr/bin/env bash\necho anders\n")
    assert si.main(["verify-file", str(f), "--public-key", si.public_key_b64(key)]) == 1


def test_update_fetches_the_signature_and_never_runs_an_unchecked_download():
    assert '"$URL.sig"' in UPDATE
    install = UPDATE.index('install -m 0755 "$NEW"')
    assert UPDATE.rfind('verify_sig "$NEW" "$SIG"', 0, install) != -1


def test_public_channel_is_pinned():
    version = re.search(r'^SETUP_VERSION="(\d+\.\d+\.\d+)"$', GET_SH, re.M)
    assert version, "SETUP_VERSION must be a final version like 1.0.0"
    public = re.search(r"^  public\) (.*)$", GET_SH, re.M).group(1)
    assert ":latest" not in public and "${SETUP_VERSION}" in public
    assert re.search(r'^FALLBACK_CADDY="caddy:\d+\.\d+\.\d+"$', GET_SH, re.M)
    assert 'CADDY_IMAGE="caddy:2"' not in GET_SH


def test_public_channel_digest_is_optional_but_strictly_formatted():
    """Version + digest (BL-1081 B): the digests are empty until «Publish Release» sets them, then sha256:<64 hex>."""
    for name in ("SETUP_DIGEST", "CADDY_DIGEST"):
        m = re.search(rf'^{name}="([^"]*)"$', GET_SH, re.M)
        assert m, f"{name} missing in get.sh"
        assert m.group(1) == "" or re.fullmatch(r"sha256:[0-9a-f]{64}", m.group(1)), f"{name} is not a sha256 digest"
    public = re.search(r"^  public\) (.*)$", GET_SH, re.M).group(1)
    assert "${SETUP_VERSION}${SETUP_DIGEST:+@${SETUP_DIGEST}}" in public
    assert "${SETUP_VERSION}${CADDY_DIGEST:+@${CADDY_DIGEST}}" in public


def test_public_channel_image_reference_with_and_without_digest():
    """Run the public case of get.sh for real: tag only without digest, tag@digest with digest."""
    version = re.search(r'^SETUP_VERSION="(\d+\.\d+\.\d+)"$', GET_SH, re.M).group(1)
    head = GET_SH.split('SETUP_IMAGE="${SCALIO_SETUP_IMAGE:-$DEFAULT_IMAGE}"')[0]
    head = head.split("set -euo pipefail\n", 1)[1]
    digest = "sha256:" + "ab" * 32

    def refs(setup_digest: str) -> str:
        prog = f'{head}\nSETUP_DIGEST="{setup_digest}"\nCHANNEL=public\n'
        prog += re.search(r"^case \"\$CHANNEL\" in\n.*?^esac\n", head, re.S | re.M).group(0)
        prog += 'echo "$DEFAULT_IMAGE"\n'
        out = subprocess.run(["/bin/bash", "-c", prog], capture_output=True, text=True, check=True)  # noqa: S603
        return out.stdout.strip()

    assert refs("").endswith(f":{version}")
    assert refs(digest).endswith(f":{version}@{digest}")
