"""Experimental pinned-generation launcher; not installed or wired to units.

This is only a launch primitive: it does not provide a trusted bootstrap,
coordinate services or writers, protect mutable releases, or make upgrading or
downgrading data safe. Do not use it as a production launcher.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Sequence

from . import release_switch

# Exact targets of the existing Celina installer wrappers. This does not prove
# that every service in the project uses a wrapper or can safely use this API.
_WRAPPER_MODULES = frozenset(
    {
        "celina_pkg",
        "celina_pkg.autonomy.engine",
        "celina_pkg.dbus_service",
        "celina_pkg.everyday_trainer",
        "celina_pkg.island_ui",
        "celina_pkg.keychain_login",
        "celina_pkg.kg_promoter",
        "celina_pkg.learning.self_improve",
        "celina_pkg.mcp_server",
        "celina_pkg.memory",
        "celina_pkg.memory_mcp_server",
        "celina_pkg.neural.npu_worker",
        "celina_pkg.os_events",
        "celina_pkg.proactive.daemon",
        "celina_pkg.router",
        "celina_pkg.spotlight_index",
        "celina_pkg.tools.web_watch",
        "celina_pkg.turbo_mode",
        "celina_pkg.voice",
    }
)


def launch(root: Path, module: str, args: Sequence[str]) -> None:
    """Replace this process with a target from one resolved app/venv pair.

    The caller must provide a stable, independent bootstrap to invoke this
    function, and retain every generation while a process might use it. A
    pointer update after resolution does not change the paths passed to exec.
    Environment filtering and ``-P`` limit ordinary Python path surprises but
    do not make the environment or selected interpreter trustworthy. On
    success this function does not return; exec errors propagate.
    """
    if module not in _WRAPPER_MODULES:
        raise ValueError(f"Unsupported wrapper module: {module!r}")
    if isinstance(args, (str, bytes)) or any(not isinstance(arg, str) for arg in args):
        raise ValueError("Arguments must be a sequence of strings")
    release = release_switch.resolve_active(root)
    if release is None:
        raise release_switch.ReleaseLayoutError("No active release")
    python = str(release.venv / "bin/python")
    if os.pathsep in str(release.app):
        raise ValueError("Release app path contains the PYTHONPATH separator")
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONUSERBASE", None)
    env["PYTHONPATH"] = str(release.app)
    env["PYTHONNOUSERSITE"] = "1"
    os.execve(python, [python, "-P", "-m", module, *args], env)
