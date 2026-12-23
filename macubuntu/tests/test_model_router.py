"""
Regression tests for Update 18: Automatic Model Router.

Tests cover:
  - RAM detection
  - Model tier selection based on RAM
  - Edge0 vs Ollama availability
  - User preference override
  - Disk space requirements
  - Fallback to cloud
"""

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "macubuntu" / "features" / "celina"))

from celina_pkg import model_router  # noqa: E402


def test_detect_total_ram_gb():
    """detect_total_ram_gb should return a positive float."""
    ram = model_router.detect_total_ram_gb()
    assert isinstance(ram, float)
    assert ram > 0


def test_detect_free_disk_gb():
    """detect_free_disk_gb should return a non-negative float."""
    disk = model_router.detect_free_disk_gb("/")
    assert isinstance(disk, float)
    assert disk >= 0


def test_edge0_available_when_binary_present():
    """edge0_available should be True when binary exists."""
    with patch.object(model_router.shutil, "which", return_value="/usr/bin/edge0-infer"):
        assert model_router.edge0_available() is True


def test_edge0_available_when_binary_missing():
    """edge0_available should be False when binary is missing."""
    with patch.object(model_router.shutil, "which", return_value=None):
        assert model_router.edge0_available() is False


def test_ollama_available_when_binary_present():
    """ollama_available should be True when binary exists."""
    with patch.object(model_router.shutil, "which", return_value="/usr/bin/ollama"):
        assert model_router.ollama_available() is True


def test_model_tiers_structure():
    """MODEL_TIERS should have the expected structure."""
    assert "qwen3:1.7b_q4km" in model_router.MODEL_TIERS
    assert "edge0-8b" in model_router.MODEL_TIERS
    assert "edge0-35b-compressed" in model_router.MODEL_TIERS
    assert "edge0-35b-standard" in model_router.MODEL_TIERS

    for tier_id, tier in model_router.MODEL_TIERS.items():
        assert "name" in tier
        assert "provider" in tier
        assert "active_ram_gb" in tier
        assert "disk_gb" in tier
        assert "description" in tier
        assert "best_for" in tier


def test_selection_low_ram_with_edge0():
    """8 GB RAM with edge0 should select Edge0-8B."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=8.0), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=True), \
         patch.object(model_router, "ollama_available", return_value=True):
        sel = model_router.select_best_model()
        assert sel.model_id == "edge0-8b"
        assert sel.provider == "edge0"
        assert sel.active_ram_gb == 1.0


def test_selection_low_ram_without_edge0():
    """8 GB RAM without edge0 should select qwen3:1.7b via Ollama."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=8.0), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=False), \
         patch.object(model_router, "ollama_available", return_value=True):
        sel = model_router.select_best_model()
        assert sel.model_id == "qwen3:1.7b_q4km"
        assert sel.provider == "ollama"
        assert sel.active_ram_gb == 1.4


def test_selection_high_ram_with_edge0():
    """16 GB RAM with edge0 and disk should select Edge0-35B compressed."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=16.0), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=True), \
         patch.object(model_router, "ollama_available", return_value=True):
        sel = model_router.select_best_model()
        assert sel.model_id == "edge0-35b-compressed"
        assert sel.provider == "edge0"
        assert sel.active_ram_gb == 1.8


def test_selection_very_high_ram():
    """24 GB RAM should select Edge0-35B standard."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=24.0), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=True), \
         patch.object(model_router, "ollama_available", return_value=True):
        sel = model_router.select_best_model()
        assert sel.model_id == "edge0-35b-standard"
        assert sel.active_ram_gb == 2.9


def test_selection_boundary_just_above_8gb():
    """8.1 GB leaves the 8 GB branch (boundary is inclusive at 8.0)."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=8.1), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=True), \
         patch.object(model_router, "ollama_available", return_value=True):
        sel = model_router.select_best_model()
        assert sel.model_id == "edge0-35b-compressed"


def test_selection_boundary_just_above_16gb():
    """16.1 GB leaves the 16 GB branch (boundary is inclusive at 16.0)."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=16.1), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=True), \
         patch.object(model_router, "ollama_available", return_value=True):
        sel = model_router.select_best_model()
        assert sel.model_id == "edge0-35b-standard"


def test_detect_total_ram_unknown_defaults_to_8gb(monkeypatch):
    """Unknown measurements must land on the lightest tier, never the largest."""
    import builtins
    import sys

    # Force the optional psutil import to fail even if it is installed.
    monkeypatch.setitem(sys.modules, "psutil", None)
    real_open = builtins.open

    def guarded_open(path, *a, **k):
        if str(path) == "/proc/meminfo":
            raise OSError("meminfo blocked")
        return real_open(path, *a, **k)

    monkeypatch.setattr(builtins, "open", guarded_open)
    assert model_router.detect_total_ram_gb() == 8.0


def test_selection_refuses_local_models_without_headroom():
    """A RAM band is a label; actual cgroup-aware headroom gates local admission."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=16.0), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=True), \
         patch.object(model_router, "ollama_available", return_value=True), \
         patch.object(model_router, "effective_available_mb", return_value=512):
        sel = model_router.select_best_model()
        assert sel.provider == "cloud"
        assert "insufficient memory headroom" in sel.reason


def test_selection_keeps_local_model_with_headroom():
    with patch.object(model_router, "detect_total_ram_gb", return_value=16.0), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=True), \
         patch.object(model_router, "ollama_available", return_value=True), \
         patch.object(model_router, "effective_available_mb", return_value=4096):
        sel = model_router.select_best_model()
        assert sel.model_id == "edge0-35b-compressed"


def test_selection_no_local_runtime():
    """No Edge0 or Ollama should fall back to cloud."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=8.0), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=False), \
         patch.object(model_router, "ollama_available", return_value=False):
        sel = model_router.select_best_model()
        assert sel.provider == "cloud"
        assert sel.active_ram_gb == 0.0


def test_user_preference_override():
    """User-specified preferred model should be respected."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=8.0), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=True), \
         patch.object(model_router, "ollama_available", return_value=True):
        sel = model_router.select_best_model(preferred_model="qwen3:1.7b_q4km")
        assert sel.model_id == "qwen3:1.7b_q4km"
        assert sel.reason == "User-specified preferred model"


def test_get_model_selection_summary():
    """get_model_selection_summary should return a complete dict."""
    with patch.object(model_router, "detect_total_ram_gb", return_value=8.0), \
         patch.object(model_router, "detect_free_disk_gb", return_value=50.0), \
         patch.object(model_router, "edge0_available", return_value=True), \
         patch.object(model_router, "ollama_available", return_value=True):
        summary = model_router.get_model_selection_summary()
        assert "selected_model" in summary
        assert "provider" in summary
        assert "active_ram_gb" in summary
        assert "system_ram_gb" in summary
        assert "reason" in summary
        assert "best_for" in summary
        assert "all_tiers" in summary


def test_get_ram_tier_constrained():
    """Below 12 GiB is the 8-tier."""
    from celina_pkg import model_selector
    assert model_selector.get_ram_tier(8192) == "CONSTRAINED"   # 8 GiB
    assert model_selector.get_ram_tier(12287) == "CONSTRAINED"  # 1 MiB below 12 GiB
    assert model_selector.get_ram_tier(0) == "CONSTRAINED"      # unknown memory
    assert model_selector.get_ram_tier(-1) == "CONSTRAINED"     # invalid memory
    assert model_selector.get_ram_tier("not-a-number") == "CONSTRAINED"


def test_get_ram_tier_balanced():
    """12 GiB to below 24 GiB is the 16-tier (14-15 GiB included)."""
    from celina_pkg import model_selector
    assert model_selector.get_ram_tier(12288) == "BALANCED"  # exact 12 GiB boundary
    assert model_selector.get_ram_tier(14336) == "BALANCED"  # 14 GiB
    assert model_selector.get_ram_tier(15360) == "BALANCED"  # 15 GiB
    assert model_selector.get_ram_tier(16384) == "BALANCED"  # 16 GiB
    assert model_selector.get_ram_tier(24575) == "BALANCED"  # 1 MiB below 24 GiB


def test_get_ram_tier_headroom():
    """24 GiB and above is the 32-tier."""
    from celina_pkg import model_selector
    assert model_selector.get_ram_tier(24576) == "HEADROOM"  # exact 24 GiB boundary
    assert model_selector.get_ram_tier(32768) == "HEADROOM"  # 32 GiB


def test_ram_tier_uses_total_hardware_not_available_memory(monkeypatch):
    """8/16/32 is a hardware class from MemTotal, never MemAvailable."""
    from celina_pkg import model_selector

    monkeypatch.setattr(model_selector, "detect_total_ram_gb", lambda: 16.0)
    monkeypatch.setattr("celina_pkg.config.detect_available_ram_mb", lambda: 64)
    assert model_selector.get_ram_tier() == "BALANCED"

    # A small machine stays 8-tier even if a measurement claims huge availability.
    monkeypatch.setattr(model_selector, "detect_total_ram_gb", lambda: 4.0)
    monkeypatch.setattr("celina_pkg.config.detect_available_ram_mb", lambda: 100_000)
    assert model_selector.get_ram_tier() == "CONSTRAINED"


def test_ram_tier_label_is_not_a_resource_check():
    """The capacity label must not be confused with actually available memory.

    Under a 512 MiB address-space cap the classifier still reports the
    physical-capacity tier; callers must check available memory separately.
    """
    import resource
    import subprocess
    import sys

    def _cap():
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)

    code = "from celina_pkg import model_selector; print(model_selector.get_ram_tier(16384))"
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, preexec_fn=_cap
    )
    assert out.stdout.strip() == "BALANCED", out.stderr


def test_tier_num_ctx():
    """tier_num_ctx returns correct values per tier."""
    from celina_pkg import model_selector
    assert model_selector.tier_num_ctx("CONSTRAINED") == 2048
    assert model_selector.tier_num_ctx("BALANCED") == 4096
    assert model_selector.tier_num_ctx("HEADROOM") == 16384


def test_tier_whisper_idle_offload():
    """tier_whisper_idle_offload_sec returns correct values per tier."""
    from celina_pkg import model_selector
    assert model_selector.tier_whisper_idle_offload_sec("CONSTRAINED") == 90
    assert model_selector.tier_whisper_idle_offload_sec("BALANCED") == 180
    assert model_selector.tier_whisper_idle_offload_sec("HEADROOM") == 300


def test_tier_cache_hot_max_items():
    """tier_cache_hot_max_items returns correct values per tier."""
    from celina_pkg import model_selector
    assert model_selector.tier_cache_hot_max_items("CONSTRAINED") == 32
    assert model_selector.tier_cache_hot_max_items("BALANCED") == 128
    assert model_selector.tier_cache_hot_max_items("HEADROOM") == 512


def test_tier_max_concurrent_mcp():
    """tier_max_concurrent_mcp returns correct values per tier."""
    from celina_pkg import model_selector
    assert model_selector.tier_max_concurrent_mcp("CONSTRAINED") == 1
    assert model_selector.tier_max_concurrent_mcp("BALANCED") == 2
    assert model_selector.tier_max_concurrent_mcp("HEADROOM") == 4


def test_forbidden_ui_targets_refusal(monkeypatch):
    """InputBroker.check_allowed refuses Celina's own UI and system auth dialogs (T2)."""
    from celina_pkg import automation

    monkeypatch.setattr(automation.os, "getuid", lambda: 1000)
    monkeypatch.setattr(automation.os, "geteuid", lambda: 1000)
    broker = automation.InputBroker()

    # Celina's own Dynamic Island should be refused
    allowed, reason = broker.check_allowed(
        active_window_info={"app": "celina-search", "title": "Celina Dynamic Island"}
    )
    assert not allowed
    assert "self-approval" in reason.lower() or "protected" in reason.lower()

    # Polkit dialog should be refused
    allowed, reason = broker.check_allowed(
        active_window_info={"app": "polkit-gnome-authentication-agent-1", "title": "Authentication"}
    )
    assert not allowed
    assert "self-approval" in reason.lower() or "protected" in reason.lower()

    # xdg-desktop-portal should be refused
    allowed, reason = broker.check_allowed(
        active_window_info={"app": "xdg-desktop-portal-gnome", "title": "Portal"}
    )
    assert not allowed
    assert "self-approval" in reason.lower() or "protected" in reason.lower()

    # Normal app (Firefox) should NOT be refused by T2
    allowed, reason = broker.check_allowed(
        active_window_info={"app": "firefox", "title": "Example Website"}
    )
    # May still be denied for other reasons (stop requested, rate limit), but NOT T2
    if not allowed:
        assert "self-approval" not in reason.lower()
        assert "protected" not in reason.lower()


def test_atspi_direct_action_forbidden_targets():
    """_try_atspi_direct_action refuses Celina's own UI and system auth dialogs (T2)."""
    from celina_pkg import automation

    # These should be refused at the FORBIDDEN_UI_TARGETS level, before AT-SPI
    result, msg = automation._try_atspi_direct_action("Celina Dynamic Island Approve")
    assert not result
    assert "self-approval" in msg.lower() or "protected" in msg.lower()

    result, msg = automation._try_atspi_direct_action("Polkit Authentication")
    assert not result
    assert "self-approval" in msg.lower() or "protected" in msg.lower()


if __name__ == "__main__":
    test_detect_total_ram_gb()
    test_detect_free_disk_gb()
    test_edge0_available_when_binary_present()
    test_edge0_available_when_binary_missing()
    test_ollama_available_when_binary_present()
    test_model_tiers_structure()
    test_selection_low_ram_with_edge0()
    test_selection_low_ram_without_edge0()
    test_selection_high_ram_with_edge0()
    test_selection_very_high_ram()
    test_selection_no_local_runtime()
    test_user_preference_override()
    test_get_model_selection_summary()
    test_get_ram_tier_constrained()
    test_get_ram_tier_balanced()
    test_get_ram_tier_headroom()
    test_tier_num_ctx()
    test_tier_whisper_idle_offload()
    test_tier_cache_hot_max_items()
    test_tier_max_concurrent_mcp()
    test_forbidden_ui_targets_refusal()
    test_atspi_direct_action_forbidden_targets()
    print("All model_router tests passed!")
