"""Disposable fixture demonstrates one known gap, not an admission solution."""
import os
from pathlib import Path
import stat
import subprocess
import sys

import pytest


@pytest.mark.parametrize("dry_run,expected_mode", [("0", 0o600), ("1", 0o644)])
def test_config_import_before_writer_gate_refusal(tmp_path, dry_run, expected_mode):
    """The normal-mode gap remains; DRY_RUN=1 skips this chmod."""
    from celina_pkg import writer_gate

    home = tmp_path / "home"
    root = home / ".local" / "share" / "celina"
    config_dir = home / ".config" / "celina"
    runtime = home / "runtime"
    root.mkdir(parents=True)
    config_dir.mkdir(parents=True)
    runtime.mkdir()
    env_file = config_dir / "env"
    env_file.write_text("fixture only\n", encoding="utf-8")
    env_file.chmod(0o644)
    env = dict(os.environ)
    env.update({
        "HOME": str(home), "TARGET_HOME": str(home), "XDG_RUNTIME_DIR": str(runtime),
        "DRY_RUN": dry_run, "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "features" / "celina"),
    })
    env.pop("SUDO_USER", None)
    script = """
from celina_pkg import config, writer_gate
try:
    with writer_gate.writer_lease(config.BASE_DIR):
        raise AssertionError('fixture gate unexpectedly available')
except writer_gate.WriterGateBusy:
    print('writer gate refused')
"""
    with writer_gate.maintenance_lease(root):
        result = subprocess.run([sys.executable, "-c", script], env=env, text=True,
                                capture_output=True, timeout=15, check=True)
    assert "writer gate refused" in result.stdout
    assert stat.S_IMODE(env_file.stat().st_mode) == expected_mode
    assert env_file.read_text(encoding="utf-8") == "fixture only\n"
