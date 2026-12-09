"""Tier B experimental sandbox isolation guard (text-level, no execution).

The Apple-protocol research script must stay unreachable from every
normal-install path: installer scripts, stages, ops registry/installer,
Makefile, systemd units, packaging (explicitly deleted), and the
runtime launcher allowlist. The only sanctioned automated reference is
the CI workflow's explicit ``--dry-run`` invocation. The script's own
self-guards (non-root, dry-run, keyring check, loopback-only binding)
are also pinned so they cannot silently rot.
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
ROOT = REPO_ROOT.parent
SCRIPT = "experimental-deep-stack.sh"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def test_install_paths_never_reference_tierb_script():
    installers = [
        REPO_ROOT / "install.sh",
        REPO_ROOT / "features" / "celina" / "install.sh",
        REPO_ROOT / "ops" / "bin" / "install_features.sh",
    ]
    installers += sorted((REPO_ROOT / "stages").glob("*.sh"))
    makefile = ROOT / "Makefile"
    if makefile.is_file():
        installers.append(makefile)
    for path in installers:
        assert SCRIPT not in _read(path), f"Tier B referenced by install path: {path}"


def test_tierb_not_in_ops_registry_or_units():
    registry = REPO_ROOT / "ops" / "features.registry.json"
    assert SCRIPT not in _read(registry)
    for unit in sorted((REPO_ROOT / "system" / "systemd").rglob("*")):
        if unit.is_file() and unit.suffix in (".service", ".timer", ".socket"):
            assert SCRIPT not in _read(unit), f"Tier B referenced by unit: {unit}"


def test_workflow_references_are_dry_run_only():
    workflows = ROOT / ".github" / "workflows"
    if not workflows.is_dir():
        return
    for workflow in sorted(workflows.glob("*.yml")) + sorted(workflows.glob("*.yaml")):
        for line in _read(workflow).splitlines():
            if SCRIPT in line:
                assert "--dry-run" in line, f"non-dry-run Tier B reference in {workflow.name}: {line}"


def test_packaging_explicitly_excludes_tierb_script():
    build_deb = _read(REPO_ROOT / "tools" / "build-deb.sh")
    assert any(SCRIPT in line and "-delete" in line for line in build_deb.splitlines())


def test_launcher_allowlist_has_no_tierb_modules():
    launcher = _read(REPO_ROOT / "features" / "celina" / "runtime_launcher.py").lower()
    assert SCRIPT not in launcher
    assert not re.search(r"\b(owl|opendrop|findmy)\b", launcher)


def test_tierb_script_self_guards_present():
    script = _read(REPO_ROOT / "tools" / SCRIPT)
    assert 'EUID -eq 0' in script  # root refusal
    assert "check_no_primary_apple_id_tokens" in script  # keyring guardrail
    assert "--dry-run" in script
    assert "127.0.0.1:6969:6969" in script  # loopback-only Anisette binding
