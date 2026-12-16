"""install_llama_cpp.sh must build the pinned llama.cpp release.

Stub-executable tests only: git/cmake/sudo/llama-server are fakes on
PATH in a temp dir — nothing is cloned, built, installed or run for
real. The pin values are asserted against the script, never invented
here beyond echoing what the (stubbed) upstream reports.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

MACUBUNTU = Path(__file__).resolve().parent.parent
SCRIPT = MACUBUNTU / "ops" / "bin" / "install_llama_cpp.sh"
PIN_COMMIT = "2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737"
PIN_TAG = "b13024"


def test_script_pins_tag_and_commit_with_provenance():
    txt = SCRIPT.read_text(encoding="utf-8")
    assert f'LLAMA_CPP_TAG="{PIN_TAG}"' in txt
    assert f'LLAMA_CPP_COMMIT="{PIN_COMMIT}"' in txt
    assert "github.com/ggml-org/llama.cpp" in txt
    assert '--branch "$LLAMA_CPP_TAG"' in txt or '--branch "$LLAMA_CPP_TAG"' in txt
    assert "rev-parse HEAD" in txt
    assert "--version" in txt
    # No floating clone of master / default branch remains.
    assert "git clone --depth 1 https://github.com/ggml-org/llama.cpp.git" not in txt


def _write_stub(path: Path, body: str) -> None:
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(0o755)


def _git_stub_body(head_sha: str) -> str:
    # clone creates the dir (recording the branch), -C rev-parse
    # reports the sha the test says upstream has.
    return f"""
if [[ "$1" == "clone" ]]; then
  dest="${{@: -1}}"
  mkdir -p "$dest"
  echo "cloned $*" > "$dest/.clone-args"
  exit 0
fi
if [[ "$1" == "-C" && "$3" == "rev-parse" ]]; then
  echo "{head_sha}"
  exit 0
fi
echo "unexpected git call: $*" >&2; exit 9
"""


def _cmake_stub_body(version_out: str) -> str:
    # cmake --install materialises a fake llama-server reporting
    # the version string the test chooses.
    return f"""
prefix=""
prev=""
for a in "$@"; do
  if [[ "$prev" == "--prefix" ]]; then prefix="$a"; fi
  prev="$a"
done
if [[ "$*" == *"--install"* ]]; then
  mkdir -p "$prefix/bin"
  cat > "$prefix/bin/llama-server" <<'EOS'
#!/usr/bin/env bash
echo "{version_out}"
EOS
  chmod +x "$prefix/bin/llama-server"
fi
exit 0
"""


def _run_script(tmp_path: Path, *, head_sha: str, version_out: str):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    prefix = tmp_path / "prefix"
    build_root = tmp_path / "buildtmp"
    build_root.mkdir()
    _write_stub(bin_dir / "git", _git_stub_body(head_sha))
    _write_stub(bin_dir / "cmake", _cmake_stub_body(version_out))
    _write_stub(bin_dir / "sudo", 'exec "$@"\n')
    # Force the source path: no pre-existing llama-server, no apt path.
    _write_stub(bin_dir / "apt-get", "exit 1\n")
    _write_stub(bin_dir / "apt-cache", "exit 1\n")
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["TMPDIR"] = str(build_root)
    return subprocess.run(
        ["bash", str(SCRIPT), "--prefix", str(prefix)],
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
    ), prefix


def test_pinned_build_passes_commit_and_version_checks(tmp_path):
    # Real b13024 source build output (verified on an Ubuntu 26.04 VM):
    # "version: 1.1.1-dev (build 1, commit 2ed8d09)" — a 7-character short
    # commit and a build number that is NOT the tag digit sequence (13024).
    r, prefix = _run_script(
        tmp_path,
        head_sha=PIN_COMMIT,
        version_out="version: 1.1.1-dev (build 1, commit 2ed8d09)\nbuilt with GNU 15.2.0 for Linux x86_64",
    )
    assert r.returncode == 0, r.stderr
    assert "Verified llama-server version matches pin" in r.stdout


def test_moved_tag_or_wrong_commit_fails_before_build(tmp_path):
    r, _prefix = _run_script(
        tmp_path,
        head_sha="0" * 40,
        version_out="version: 13024 (2ed8d097)",
    )
    assert r.returncode == 1
    assert "expected pinned" in r.stderr


def test_binary_version_mismatch_fails_after_install(tmp_path):
    r, _prefix = _run_script(
        tmp_path,
        head_sha=PIN_COMMIT,
        version_out="version: 9999 (deadbeef)",
    )
    assert r.returncode == 1
    assert "does not match the pin" in r.stderr


def test_apt_path_rejects_unpinned_distro_package(tmp_path):
    """An apt llama.cpp whose version does not match the pin must NOT be
    accepted (Ubuntu ships 8681, which bypassed the source-build pin)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    prefix = tmp_path / "prefix"
    _write_stub(bin_dir / "sudo", 'exec "$@"\n')
    # apt-get install drops an UNPINNED llama-server onto PATH, then exits 0.
    _write_stub(
        bin_dir / "apt-get",
        f'if [[ "$1" == "install" ]]; then printf "#!/bin/sh\\necho \'version: 8681 (Debian)\'\\n" > "{bin_dir}/llama-server"; chmod +x "{bin_dir}/llama-server"; fi\nexit 0\n',
    )
    _write_stub(bin_dir / "apt-cache", "exit 0\n")
    # git stub: fail fast so no real source clone is attempted in the test.
    _write_stub(bin_dir / "git", "exit 1\n")
    _write_stub(bin_dir / "cmake", "exit 1\n")
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:/usr/bin:/bin"
    env["TMPDIR"] = str(tmp_path)
    r = subprocess.run(
        ["bash", str(SCRIPT), "--prefix", str(prefix)],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert "Installed pinned llama-server via apt-get" not in r.stdout
    assert "does not match pin" in r.stderr
    assert r.returncode != 0


def test_existing_unpinned_binary_is_not_accepted_as_installed(tmp_path):
    """A pre-existing llama-server of the wrong version must not shortcut."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    prefix = tmp_path / "prefix"
    _write_stub(bin_dir / "llama-server", "echo 'version: 8681 (Debian)'\n")
    _write_stub(bin_dir / "sudo", 'exec "$@"\n')
    _write_stub(bin_dir / "apt-get", "exit 1\n")
    _write_stub(bin_dir / "apt-cache", "exit 1\n")
    _write_stub(bin_dir / "git", "exit 1\n")
    _write_stub(bin_dir / "cmake", "exit 1\n")
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:/usr/bin:/bin"
    env["TMPDIR"] = str(tmp_path)
    r = subprocess.run(
        ["bash", str(SCRIPT), "--prefix", str(prefix)],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert "already installed" not in r.stdout
    assert r.returncode != 0


def test_transient_apt_failure_falls_through_to_pinned_source_build(tmp_path):
    """A transient apt failure (e.g. dpkg lock held by unattended-upgrades)
    must not abort the install; the pinned source build is authoritative."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    prefix = tmp_path / "prefix"
    build_root = tmp_path / "buildtmp"
    build_root.mkdir()
    _write_stub(bin_dir / "git", _git_stub_body(PIN_COMMIT))
    _write_stub(bin_dir / "cmake", _cmake_stub_body(
        "version: 1.1.1-dev (build 1, commit 2ed8d09)"
    ))
    _write_stub(bin_dir / "sudo", 'exec "$@"\n')
    # apt-cache says the package exists (path is taken), but apt-get fails
    # like `E: Could not get lock /var/lib/dpkg/lock-frontend`.
    _write_stub(bin_dir / "apt-cache", "exit 0\n")
    _write_stub(
        bin_dir / "apt-get",
        "echo \"E: Could not get lock /var/lib/dpkg/lock-frontend\" >&2\nexit 100\n",
    )
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["TMPDIR"] = str(build_root)
    r = subprocess.run(
        ["bash", str(SCRIPT), "--prefix", str(prefix)],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert "transient failure" in r.stderr
    assert "Verified llama-server version matches pin" in r.stdout
    assert r.returncode == 0, r.stderr
