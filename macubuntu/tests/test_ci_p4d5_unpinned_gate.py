"""P4-D5 regression: the unpinned-reference gate must pass on this tree.

The gate lives in `.github/workflows/ci.yml` ("P4 D5: Zero unpinned remote
references"). On main @ 1654679 it failed with every install already pinned:
the pip pattern `pip install [a-zA-Z0-9_-]+($| )` matched the flag itself
(`-` and `--require-hashes` both match `[a-zA-Z0-9_-]+`), so a
`pip install --require-hashes -r <lock>` line could never pass. The gate was
rewritten to check requirement *tokens*. These tests execute the workflow's
own script body — extracted from ci.yml, not copied — so the check and its
guard cannot drift apart.

Each probe writes one line into a disposable copy of the tree and asserts the
gate's verdict. Pass/fail is decided by the gate's exit code, exactly as CI
decides it.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

MACUBUNTU = Path(__file__).resolve().parents[1]
REPO_ROOT = MACUBUNTU.parent
CI_YML = REPO_ROOT / ".github" / "workflows" / "ci.yml"

# The gate scans these paths, relative to macubuntu/.
SCANNED = "install.sh uninstall.sh stages features/celina/install.sh tools"


def _gate_script() -> str:
    """Return the `run:` body of the P4-D5 step, verbatim."""
    text = CI_YML.read_text(encoding="utf-8")
    start = text.index('- name: "P4 D5:')
    run_at = text.index("run: |", start)
    body_lines: list[str] = []
    for line in text[run_at:].splitlines()[1:]:
        # The step body is indented ten spaces; anything shallower ends it.
        if line.strip() and not line.startswith(" " * 10):
            break
        body_lines.append(line[10:] if line.strip() else "")
    script = "\n".join(body_lines)
    assert "UNPINNED=0" in script and "PASS: zero unpinned" in script, script[:200]
    return script


@pytest.fixture(scope="module")
def gate_script() -> str:
    return _gate_script()


def _run_gate(script: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=180,
    )


@pytest.fixture()
def sandbox(tmp_path: Path) -> Path:
    """A disposable copy of only what the gate scans (plus the script's cwd)."""
    dest = tmp_path / "macubuntu"
    dest.mkdir()
    for entry in SCANNED.split():
        src = MACUBUNTU / entry
        if src.is_dir():
            shutil.copytree(src, dest / entry)
        elif src.exists():
            dest.joinpath(entry).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / entry)
    return dest


def test_gate_passes_on_the_real_tree(gate_script):
    """The committed tree must satisfy its own gate — this is the CI assertion."""
    result = _run_gate(gate_script, MACUBUNTU)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS: zero unpinned remote references" in result.stdout


@pytest.mark.parametrize(
    ("entry", "line", "reason"),
    [
        ("features/celina/install.sh", "pip install requests", "bare package name"),
        ("features/celina/install.sh", "pip install --upgrade pip", "unpinned pip self-upgrade"),
        ("tools/os-hardening-setup.sh", "uvx somepkg", "bare uvx"),
        ("tools/os-hardening-setup.sh", "npx -y foo@latest", "npx @latest"),
        ("tools/os-hardening-setup.sh", "ollama pull llama3", "unpinned ollama pull"),
    ],
)
def test_gate_still_rejects_unpinned_references(gate_script, sandbox, entry, line, reason):
    """A genuinely unpinned reference must still fail the gate."""
    target = sandbox / entry
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(f"\n{line}\n")
    result = _run_gate(gate_script, sandbox)
    assert result.returncode != 0, f"{reason} was not rejected:\n{result.stdout}"
    assert "FAIL:" in result.stdout


@pytest.mark.parametrize(
    ("entry", "line", "reason"),
    [
        ("features/celina/install.sh", "pip install requests==2.31.0", "explicitly pinned"),
        ("features/celina/install.sh", "pip install --require-hashes -r reqs.lock", "hash-verified"),
        ("tools/os-hardening-setup.sh", "pip install -r reqs.lock", "lockfile-driven"),
        ("tools/os-hardening-setup.sh", "uvx somepkg==1.2.3", "pinned uvx"),
    ],
)
def test_gate_accepts_pinned_forms(gate_script, sandbox, entry, line, reason):
    """Pinned forms must pass; the old pattern failed these (the 1654679 bug)."""
    target = sandbox / entry
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(f"\n{line}\n")
    result = _run_gate(gate_script, sandbox)
    assert result.returncode == 0, f"{reason} was wrongly rejected:\n{result.stdout}"


def test_installer_no_longer_self_upgrades_pip():
    """`pip install --upgrade pip` is unpinned and must not return."""
    installer = MACUBUNTU / "features" / "celina" / "install.sh"
    unpinned = [
        line
        for line in installer.read_text(encoding="utf-8").splitlines()
        # Ignore comments: the fix explains itself by naming the command.
        if not line.lstrip().startswith("#") and re.search(r"pip install --upgrade pip", line)
    ]
    assert unpinned == [], unpinned
