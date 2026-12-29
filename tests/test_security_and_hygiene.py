"""Regression tests for first-boot secret handling, MongoDB/AVX removal, and public-repo hygiene."""

from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GET_SH = ROOT / "get.sh"
INDEX_HTML = ROOT / "index.html"
FIRSTBOOT = ROOT / "image" / "scalio-firstboot.sh"
UPDATE_SH = ROOT / "image" / "scalio-update.sh"

_LEAK_PATTERNS = (
    ("internal-docs", re.compile(r"scalio-" + r"docs")),
    ("backlog-id", re.compile(r"\bBL-\d+\b")),
    ("adr-ref", re.compile(r"\bADR\s+\d+\b")),
    ("selfhost-ref", re.compile(r"\bselfhost/H\d+\b")),
)
_SHARP_S = "\u00df"
_EXCLUDED_DIRS = {".git", ".venv", ".pytest_cache", ".ruff_cache", "__pycache__"}
# Kept in sync with the shared manifest validator copy; cleaned separately during validator sync.
_EXCLUDED_FILES = {Path("tools/selfhosted_manifest.py")}


def _repo_text_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in _EXCLUDED_DIRS for part in rel.parts):
            continue
        if rel in _EXCLUDED_FILES or rel.suffix in {".sig", ".png", ".jpg"}:
            continue
        files.append(path)
    return sorted(files)


def test_get_sh_and_index_have_no_mongo_or_avx_requirements() -> None:
    for path in (GET_SH, INDEX_HTML):
        text = path.read_text(encoding="utf-8")
        assert "check_avx" not in text, f"{path.name} still defines check_avx"
        assert "avx" not in text.lower(), f"{path.name} still references AVX"
        assert "mongo" not in text.lower(), f"{path.name} still references MongoDB"


def test_get_sh_respects_hide_code_flag() -> None:
    text = GET_SH.read_text(encoding="utf-8")
    snippet = text[text.index('if [ "${SCALIO_HIDE_CODE:-}" = 1 ]; then') :]
    snippet = snippet[: snippet.index("\nfi\n") + 4]
    code = "SECRET-TEST-CODE-987654"
    env_base = {"CODE": code, "CODE_CMD": "sudo scalio-code", "PATH": "/usr/bin:/bin"}

    hidden = subprocess.run(  # noqa: S603
        ["/bin/bash", "-c", snippet],
        env={**env_base, "SCALIO_HIDE_CODE": "1"},
        capture_output=True,
        text=True,
        check=True,
    )
    assert code not in hidden.stdout
    assert "sudo scalio-code" in hidden.stdout

    shown = subprocess.run(  # noqa: S603
        ["/bin/bash", "-c", snippet],
        env=env_base,
        capture_output=True,
        text=True,
        check=True,
    )
    assert code in shown.stdout


def test_update_sh_forwards_hide_code_flag() -> None:
    text = UPDATE_SH.read_text(encoding="utf-8")
    assert 'SCALIO_HIDE_CODE="${SCALIO_HIDE_CODE:-}"' in text


def _run_firstboot(tmp_path: Path, update_body: str) -> tuple[subprocess.CompletedProcess[str], Path, Path]:
    log_file = tmp_path / "var" / "log" / "scalio-firstboot.log"
    issue_dir = tmp_path / "etc" / "issue.d"
    issue_file = issue_dir / "scalio.issue"
    log_file.parent.mkdir(parents=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    update_stub = bin_dir / "scalio-update"
    update_stub.write_text(update_body, encoding="utf-8")
    update_stub.chmod(0o755)

    for name, body in (
        ("systemctl", "#!/usr/bin/env bash\nexit 0\n"),
        ("hostname", "#!/usr/bin/env bash\necho 192.0.2.10\n"),
        ("sleep", "#!/usr/bin/env bash\nexit 0\n"),
    ):
        stub = bin_dir / name
        stub.write_text(body, encoding="utf-8")
        stub.chmod(0o755)

    script = FIRSTBOOT.read_text(encoding="utf-8")
    patched = (
        script.replace("/var/log/scalio-firstboot.log", str(log_file))
        .replace("install -d /etc/issue.d", f"install -d {issue_dir}")
        .replace("/etc/issue.d/scalio.issue", str(issue_file))
        .replace("/usr/local/sbin/scalio-update", str(update_stub))
        .replace("/home/*/.ssh/authorized_keys", str(tmp_path / "no-ssh" / "*" / "authorized_keys"))
    )
    run_script = tmp_path / "firstboot.sh"
    run_script.write_text(patched, encoding="utf-8")
    run_script.chmod(0o755)

    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", **{k: v for k, v in os.environ.items() if k == "LANG"}}
    res = subprocess.run(["/bin/bash", str(run_script)], env=env, capture_output=True, text=True)  # noqa: S603
    return res, log_file, issue_file


def test_firstboot_never_persists_setup_code_in_issue_or_log(tmp_path: Path) -> None:
    setup_code = "ONE-TIME-CODE-429876"
    marker = tmp_path / "hide_code_seen"
    # Simulate an older cached get.sh that ignores SCALIO_HIDE_CODE and prints the code anyway.
    res, log_file, issue_file = _run_firstboot(
        tmp_path,
        "#!/usr/bin/env bash\n"
        f'printf "%s" "${{SCALIO_HIDE_CODE:-}}" > "{marker}"\n'
        'echo "Scalio Installer läuft."\n'
        f'echo "  Einmal-Code:         {setup_code}"\n',
    )
    assert res.returncode == 0, res.stderr

    assert marker.read_text(encoding="utf-8") == "1"
    issue_text = issue_file.read_text(encoding="utf-8")
    log_text = log_file.read_text(encoding="utf-8")

    assert setup_code not in issue_text
    assert setup_code not in log_text
    assert "[redacted]" in log_text
    assert "Scalio Installer läuft." in issue_text
    assert "Im Browser öffnen:  https://192.0.2.10" in issue_text
    assert "sudo scalio-code" in issue_text
    assert "sudo scalio-update" in issue_text

    assert stat.S_IMODE(log_file.stat().st_mode) == 0o600
    assert stat.S_IMODE(issue_file.stat().st_mode) == 0o644


def test_firstboot_propagates_update_failure_without_leaking_code(tmp_path: Path) -> None:
    setup_code = "FAIL-CODE-112233"
    res, log_file, issue_file = _run_firstboot(
        tmp_path,
        "#!/usr/bin/env bash\n"
        f'echo "  Einmal-Code:         {setup_code}"\n'
        "exit 42\n",
    )
    assert res.returncode == 1
    assert "fehlgeschlagen" in issue_file.read_text(encoding="utf-8")
    assert setup_code not in issue_file.read_text(encoding="utf-8")
    assert setup_code not in log_file.read_text(encoding="utf-8")
    assert stat.S_IMODE(log_file.stat().st_mode) == 0o600


def test_no_internal_references_or_sharp_s_in_public_repo() -> None:
    hits: list[str] = []
    for path in _repo_text_files():
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        for label, pattern in _LEAK_PATTERNS:
            for m in pattern.finditer(text):
                hits.append(f"{rel}: {label} ({m.group(0)!r})")
        if _SHARP_S in text:
            hits.append(f"{rel}: contains sharp-s")
    assert hits == [], "internal leaks or sharp-s found:\n" + "\n".join(hits)
