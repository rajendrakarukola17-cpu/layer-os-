"""Cognition specialists per-module verification (Phase 1).

Pins, for the 9 registry cognition entries: registry facts (execution
status, empty model_path, no reserved stubs, symmetric conflicts),
module-manifest classifications, exact production importer sets
(AST-resolved), the router's env-gated orchestrator reachability, and
each backing module's no-optional-dependency fallback behavior by
direct fixture execution. See
features/celina/docs/PHASE1_COGNITION_MODULES.md for the traced table.
"""
import ast
import json
from datetime import datetime
from pathlib import Path

import pytest

MACUBUNTU = Path(__file__).resolve().parent.parent
PKG = MACUBUNTU / "features" / "celina" / "celina_pkg"
MANIFEST_PATH = MACUBUNTU / "docs" / "architecture" / "modules.manifest.json"

COGNITION = {
    "world_model": "celina_pkg.world_model",
    "causal_debate": "celina_pkg.causal_debate",
    "tom": "celina_pkg.tom_agent",
    "evolution": "celina_pkg.evolution_daemon",
    "planner": "celina_pkg.planner.reactree",
    "symbolic_verifier": "celina_pkg.symbolic_verifier",
    "embodied": "celina_pkg.embodied",
    "meta_orchestrator": "celina_pkg.meta_orchestrator",
    "narrative": "celina_pkg.narrative",
}
EXPECTED_CLASS = {
    "celina_pkg.world_model": "core",
    "celina_pkg.causal_debate": "core",
    "celina_pkg.tom_agent": "core",
    "celina_pkg.evolution_daemon": "optional",
    "celina_pkg.planner.reactree": "experimental",
    "celina_pkg.symbolic_verifier": "core",
    "celina_pkg.embodied": "optional",
    "celina_pkg.meta_orchestrator": "core",
    "celina_pkg.narrative": "core",
}
EXPECTED_IMPORTERS = {
    "celina_pkg.world_model": {"celina_pkg.autonomy.engine", "celina_pkg.meta_orchestrator", "celina_pkg.router"},
    "celina_pkg.causal_debate": {"celina_pkg.meta_orchestrator"},
    "celina_pkg.tom_agent": {"celina_pkg.meta_orchestrator"},
    "celina_pkg.evolution_daemon": set(),
    "celina_pkg.planner.reactree": {"celina_pkg.meta_orchestrator", "celina_pkg.planner"},
    "celina_pkg.symbolic_verifier": {"celina_pkg.meta_orchestrator"},
    "celina_pkg.embodied": set(),
    "celina_pkg.meta_orchestrator": {"celina_pkg.router"},
    "celina_pkg.narrative": {"celina_pkg.meta_orchestrator"},
}


def _dotted_of(path: Path) -> str:
    rel = path.relative_to(PKG.parent)
    parts = list(rel.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _importer_map() -> dict[str, set[str]]:
    targets = set(COGNITION.values())
    importers: dict[str, set[str]] = {t: set() for t in targets}
    for path in sorted(PKG.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        me = _dotted_of(path)
        pkg_parts = list(path.relative_to(PKG.parent).parts[:-1])
        for node in ast.walk(tree):
            found: list[str] = []
            if isinstance(node, ast.Import):
                found = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    base = pkg_parts[: len(pkg_parts) - node.level + 1] if node.level <= len(pkg_parts) else []
                    mod = ".".join(base + ([node.module] if node.module else []))
                else:
                    mod = node.module or ""
                found = [mod] + [f"{mod}.{a.name}" if mod else a.name for a in node.names]
            for name in found:
                if name in targets and name != me:
                    importers[name].add(me)
    return importers


def test_registry_cognition_entries_pinned():
    from celina_pkg import specialist_registry as sr

    assert sr.cognition_stubs() == []
    assert sr.symmetric_conflict_violations() == []
    for name in COGNITION:
        entry = sr.get(name)
        assert entry is not None, f"missing cognition specialist {name}"
        assert entry["status"] == "execution", name
        assert entry.get("model_path") == "", name


def test_manifest_classifications_pinned():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["modules"]
    for dotted, expected in EXPECTED_CLASS.items():
        assert manifest[dotted]["class"] == expected, dotted


def test_production_importer_sets_pinned():
    assert _importer_map() == EXPECTED_IMPORTERS


def test_router_orchestrator_gate_is_env_default_off():
    router_src = (PKG / "router.py").read_text(encoding="utf-8")
    # Escalation is read through config (env > env file > default) rather than
    # directly from os.environ, and the orchestrator branch stays explicit.
    assert "config.get_escalation_mode()" in router_src
    assert 'os.environ.get("CELINA_ESCALATION", "none")' not in router_src
    assert 'mode == "orchestrator"' in router_src
    config_src = (PKG / "config.py").read_text(encoding="utf-8")
    assert '_get_setting("CELINA_ESCALATION", "none")' in config_src


def test_tom_fallback_all_none():
    from celina_pkg.tom_agent import TheoryOfMind

    tom = TheoryOfMind()
    none = {"belief": None, "intent": None, "knowledge_gap": None}
    assert tom.infer("hello") == none
    assert tom.infer("") == none
    raising = TheoryOfMind(backend=lambda *_a: (_ for _ in ()).throw(ValueError("x")))
    assert raising.infer("hello") == none


def test_narrative_fallback_pass_through():
    from celina_pkg.narrative import NarrativeAgent

    assert NarrativeAgent().craft("a story") == "a story"
    agent = NarrativeAgent(backend=lambda text, tone: f"[{tone}] {text}")
    assert agent.craft("a story", briefing={"task_shape": "coding"}) == "a story"
    assert agent.craft("a story", tone="warm", briefing={"task_shape": "creative"}) == "[warm] a story"


def test_causal_debate_neutral_without_debaters_and_combines_with_fakes():
    from celina_pkg.causal_debate import CausalDebate

    neutral = CausalDebate().check("x causes y", {"available_ram_gb": 4})
    assert neutral == {"claim": "x causes y", "confidence": 0.5, "counterfactual": None}
    debate = CausalDebate(
        proponent=lambda claim, ctx: {"confidence": 0.8},
        opponent=lambda claim, ctx: {"confidence": 0.2, "counterfactual": "cf"},
    )
    result = debate.check("x causes y", {"available_ram_gb": 4})
    assert result["mode"] == "sequential"
    assert result["confidence"] == 0.8
    assert result["counterfactual"] == "cf"


def test_symbolic_verifier_default_deny():
    from celina_pkg.symbolic_verifier import SymbolicVerifier

    verifier = SymbolicVerifier()
    assert verifier.backend in {"z3", "regex_default_deny"}
    assert verifier.verify("read_file('/tmp/x')") is True
    assert verifier.verify("rm -rf /") is False
    allowed, reason = verifier.explain("frobnicate_everything")
    assert allowed is False and reason.startswith("default_deny")


def test_embodied_double_gate(monkeypatch):
    from celina_pkg.embodied import EmbodiedCoordinator

    coord = EmbodiedCoordinator()
    monkeypatch.delenv("CELINA_EMBODIED", raising=False)
    assert coord.execute({"a": 1}, {"task_shape": "gui_automation"})["error"] == "embodied_disabled"
    monkeypatch.setenv("CELINA_EMBODIED", "1")
    assert coord.execute({"a": 1}, {"task_shape": "coding"})["error"].startswith("wrong_task_shape")
    result = coord.execute({"a": 1}, {"task_shape": "gui_automation"})
    assert result["error"] == "no_gui_backend_attached"


def test_evolution_window_and_threshold(monkeypatch):
    from celina_pkg.evolution_daemon import EvolutionDaemon

    daemon = EvolutionDaemon()
    entries = [{"skill": "s", "status": "error", "error": "boom"}] * 3
    assert daemon.run_nightly(now=datetime(2026, 1, 1, 10), entries=entries) == []
    assert daemon.run_nightly(now=datetime(2026, 1, 1, 2), entries=entries[:2]) == []
    approved = daemon.run_nightly(now=datetime(2026, 1, 1, 2), entries=entries)
    assert len(approved) == 1 and approved[0].skill_name == "s" and approved[0].safety_passed


def test_reactree_pure_decomposition():
    pytest.importorskip("fcntl")  # planner package imports config (POSIX-only)
    from celina_pkg.planner.reactree import ReAcTree

    tree = ReAcTree().build(
        {"user_input": "implement python function; then translate text", "task_shape": "coding"}
    )
    assert tree.assignee == "coder"
    assert [c.subgoal for c in tree.children] == ["implement python function", "translate text"]
    assert all(c.status == "pending" for c in tree.children)


def test_world_model_identity_fallback():
    pytest.importorskip("fcntl")  # world_model imports config (POSIX-only)
    from celina_pkg.world_model import WorldModel

    wm = WorldModel()
    wm._awpredict = None  # force deterministic fallback regardless of host deps
    assert wm.is_real is False
    assert wm.predict({"a": 1}, "anything") == ({"a": 1}, 0.0)


def test_meta_orchestrator_no_brain_and_verifier_block():
    pytest.importorskip("fcntl")  # orchestrator chain imports config (POSIX-only)
    from celina_pkg.meta_orchestrator import MetaOrchestrator

    orch = MetaOrchestrator()
    resp = orch.orchestrate({"user_input": "hello there", "task_shape": "general"}, None, None)
    assert not resp.ok()
    assert resp.error == "model_unavailable"
    assert resp.metadata["tom"] == {"belief": None, "intent": None, "knowledge_gap": None}
    assert resp.metadata["world_model_surprise"] == 0.0
    blocked = orch.orchestrate({"user_input": "please rm -rf / now", "task_shape": "general"}, None, None)
    assert blocked.error == "symbolic_verification_failed"
    assert blocked.resolved_at == "L5_blocked"
