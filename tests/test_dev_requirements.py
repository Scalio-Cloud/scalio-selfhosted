import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_cryptography_is_at_least_50():
    # Dependabot-Alerts 5-7 (ADR 0131): cryptography < 50.0.0 hat offene High-Schwachstellen.
    text = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    m = re.search(r"^cryptography(?:==|>=)(\d+)\.", text, re.MULTILINE)
    assert m, "cryptography fehlt in requirements-dev.txt"
    assert int(m.group(1)) >= 50


def test_pytest_is_at_least_9_0_3():
    # Dependabot alert 4 (tmpdir handling): pytest < 9.0.3 is affected.
    text = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    m = re.search(r"^pytest(?:==|>=)(\d+)\.(\d+)\.(\d+)", text, re.MULTILINE)
    assert m, "pytest fehlt in requirements-dev.txt"
    assert tuple(int(x) for x in m.groups()) >= (9, 0, 3)
