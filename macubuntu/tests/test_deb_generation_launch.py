"""Debian CLI wrappers use the packaged bootstrap; no system install is run."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULES = {
    "celina-dbus": "celina_pkg.dbus_service",
    "celina-autonomy": "celina_pkg.autonomy.engine",
    "celina-proactive": "celina_pkg.proactive.daemon",
    "celina-mcp-server": "celina_pkg.mcp_server",
    "celina-memory-mcp": "celina_pkg.memory_mcp_server",
}


@pytest.fixture(scope="module")
def extracted(tmp_path_factory):
    if not all(shutil.which(name) for name in ("dpkg-deb", "glib-compile-schemas", "sha256sum")):
        pytest.skip("Debian packaging tools missing")
    root = tmp_path_factory.mktemp("deb-generation")
    home, out, extracted = root / "home", root / "out", root / "extracted"
    home.mkdir()
    env = {**os.environ, "HOME": str(home), "TMPDIR": str(root)}
    result = subprocess.run(
        ["/bin/bash", str(ROOT / "tools/build-deb.sh"), "--out", str(out), "--version", "1.0"],
        env=env, capture_output=True, text=True, timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    deb = out / "macubuntu_1.0_all.deb"
    subprocess.run(["dpkg-deb", "-x", str(deb), str(extracted)], check=True, timeout=30)
    return extracted


def relocated_command(extracted, tmp_path, name, *, launcher=None):
    # A package cannot be installed into /usr during this test. Relocate only
    # the fixed bootstrap path; execute the otherwise unchanged package script.
    source = extracted / "usr/bin" / name
    text = source.read_text()
    original = "/usr/share/macubuntu/features/celina/runtime_launcher.py"
    assert text.count(original) == 1
    bootstrap = launcher or extracted / "usr/share/macubuntu/features/celina/runtime_launcher.py"
    target = tmp_path / name
    target.write_text(text.replace(original, str(bootstrap)))
    target.chmod(0o755)
    return target


def make_pair(root, *, managed):
    if managed:
        base = root / "releases/one"
        base.mkdir(parents=True)
        (root / "current").symlink_to("releases/one")
        (base / "READY.json").write_text(json.dumps({"format": "celina.release.v1", "id": "one"}))
    else:
        base = root
    app = base / "app"
    package = app / "celina_pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "__main__.py").write_text("pass\n")
    for module in MODULES.values():
        path = app.joinpath(*module.split("."))
        path.parent.mkdir(parents=True, exist_ok=True)
        for parent in (path.parent, path.parent.parent):
            if parent != app and parent.is_relative_to(package):
                (parent / "__init__.py").touch()
        path.with_suffix(".py").write_text(
            "import json,os,sys\n"
            f"print(json.dumps({{'module': {module!r}, 'args': sys.argv[1:], "
            "'path': os.environ['PYTHONPATH'], 'prefix': sys.prefix}))\n"
        )
    venv = base / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin/python").symlink_to(sys.executable)
    (venv / "pyvenv.cfg").write_text(f"home = {Path(sys.executable).resolve().parent}\n")
    return app, venv


@pytest.mark.parametrize("managed", [False, True])
@pytest.mark.parametrize("name,module", MODULES.items())
def test_packaged_command_executes_one_installed_pair(extracted, tmp_path, name, module, managed):
    home = tmp_path / "user home"
    root = home / ".local/share/celina"
    root.mkdir(parents=True)
    # A stale per-user bootstrap must not control the package CLI.
    (root / "runtime_launcher.py").write_text("raise RuntimeError('stale bootstrap')\n")
    app, venv = make_pair(root, managed=managed)
    env = {**os.environ, "HOME": str(home), "PYTHONPATH": str(tmp_path / "hostile")}
    result = subprocess.run([str(relocated_command(extracted, tmp_path, name)), "--fixture", "two words"],
                            env=env, cwd=tmp_path, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    data = json.loads(result.stdout)
    assert data["module"] == module
    assert data["args"] == ["--fixture", "two words"]
    assert data["path"] == str(app)
    assert Path(data["prefix"]).samefile(venv)


@pytest.mark.parametrize("name", MODULES)
def test_packaged_command_refuses_missing_bootstrap(extracted, tmp_path, name):
    home = tmp_path / "home"
    root = home / ".local/share/celina"
    root.mkdir(parents=True)
    make_pair(root, managed=False)
    result = subprocess.run([str(relocated_command(extracted, tmp_path, name, launcher=tmp_path / "missing-launcher.py")), "--fixture"],
                            env={**os.environ, "HOME": str(home)}, cwd=tmp_path,
                            capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert "launcher" in result.stderr.lower()


@pytest.mark.parametrize("home", ["", "/tmp", "relative/home"])
def test_packaged_command_rejects_unusable_home(extracted, tmp_path, home):
    result = subprocess.run([str(relocated_command(extracted, tmp_path, "celina-dbus"))],
                            env={**os.environ, "HOME": home}, cwd=tmp_path,
                            capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert "HOME" in result.stderr


def test_packaged_command_refuses_symlinked_bootstrap(extracted, tmp_path):
    home = tmp_path / "home"
    root = home / ".local/share/celina"
    root.mkdir(parents=True)
    make_pair(root, managed=False)
    link = tmp_path / "bootstrap-link.py"
    link.symlink_to(extracted / "usr/share/macubuntu/features/celina/runtime_launcher.py")
    command = relocated_command(extracted, tmp_path, "celina-dbus", launcher=link)
    result = subprocess.run([str(command)], env={**os.environ, "HOME": str(home)},
                            cwd=tmp_path, capture_output=True, text=True, timeout=10)
    assert result.returncode != 0 and "launcher" in result.stderr.lower()


def test_packaged_command_refuses_managed_and_legacy_coexistence(extracted, tmp_path):
    home = tmp_path / "home"
    root = home / ".local/share/celina"
    root.mkdir(parents=True)
    make_pair(root, managed=True)
    (root / "app").mkdir()
    command = relocated_command(extracted, tmp_path, "celina-dbus")
    result = subprocess.run([str(command)], env={**os.environ, "HOME": str(home)},
                            cwd=tmp_path, capture_output=True, text=True, timeout=10)
    assert result.returncode != 0 and "legacy" in result.stderr.lower()


def test_packaged_command_refuses_missing_user_pair_without_system_fallback(extracted, tmp_path):
    home = tmp_path / "home"
    root = home / ".local/share/celina"
    root.mkdir(parents=True)
    command = relocated_command(extracted, tmp_path, "celina-proactive")
    result = subprocess.run([str(command), "--fixture"], env={**os.environ, "HOME": str(home)},
                            cwd=tmp_path, capture_output=True, text=True, timeout=10)
    assert result.returncode != 0 and "refused" in result.stderr.lower()
    assert not list(root.iterdir())
