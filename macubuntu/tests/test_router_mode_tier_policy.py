"""Router mode/tier policy and per-turn state.

`mode` used to be accepted and never consulted, so `--cloud` without a tier
walked the local tiers first, and a conflicting pair was silently ignored.
These tests pin the enforced policy:

  * cloud mode is only valid with tier 3 (opt-in cloud);
  * local mode is invalid with tier 3;
  * auto mode keeps the local-first walk;
  * each turn starts with no Gear 0.5 response.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pytest

CELINA_ROOT = Path(__file__).resolve().parents[1] / "features" / "celina"
if str(CELINA_ROOT) not in sys.path:
    sys.path.insert(0, str(CELINA_ROOT))

from celina_pkg import router as R  # noqa: E402


@pytest.fixture
def quiet(monkeypatch):
    """A router whose reflex/L1/route steps do not answer on their own."""
    r = R.CelinaRouter()
    monkeypatch.setattr(r, "_tier0_dispatch", lambda *a, **kw: (None, None))
    monkeypatch.setattr(R._gear0, "cache_lookup", lambda *a, **kw: None)
    monkeypatch.setattr(R, "_deterministic_intent", lambda _q: None)
    return r


def test_cloud_mode_requires_tier_3(quiet):
    reply, src = quiet.ask("explain quantum tunneling in detail", mode="cloud", tier=1)
    assert src == "error"
    assert "tier 3" in reply.lower()


def test_local_mode_rejects_tier_3(quiet):
    reply, src = quiet.ask("explain quantum tunneling in detail", mode="local", tier=3)
    assert src == "error"
    assert "local mode" in reply.lower()


def test_cloud_mode_with_tier_3_reaches_cloud(quiet, monkeypatch):
    monkeypatch.setattr(
        quiet, "_tier3_cloud", lambda *a, **kw: ("cloud answer", None, "tier3_cloud")
    )
    reply, src = quiet.ask("explain quantum tunneling in detail", mode="cloud", tier=3)
    assert (reply, src) == ("cloud answer", "tier3_cloud")


def test_local_mode_never_reaches_the_cloud_tier(quiet, monkeypatch):
    cloud_calls: list[str] = []
    monkeypatch.setattr(
        quiet,
        "_tier3_cloud",
        lambda *a, **kw: cloud_calls.append("cloud") or ("cloud answer", None, "tier3_cloud"),
    )
    for name in ("_tier1_local_fast", "_tier2_local_heavy"):
        monkeypatch.setattr(quiet, name, lambda *a, **kw: (None, None, None), raising=False)
    reply, src = quiet.ask("explain quantum tunneling in detail", mode="local")
    assert cloud_calls == []
    assert src == "no_match"


def test_unknown_mode_falls_back_to_auto(quiet, monkeypatch):
    monkeypatch.setattr(
        quiet, "_tier1_local_fast", lambda *a, **kw: ("local answer", None, "tier1")
    )
    reply, src = quiet.ask("explain quantum tunneling in detail", mode="not-a-mode", tier=1)
    assert (reply, src) == ("local answer", "tier1")


def test_each_turn_starts_without_a_gear05_response(quiet):
    quiet._last_gear05_response = object()
    reply, src = quiet.ask("explain quantum tunneling in detail", tier=0)
    assert src == "tier0_reflex_only"
    assert quiet._last_gear05_response is None


def test_tier_arg_accepts_half_and_integer_tiers():
    assert R._tier_arg("0.5") == 0.5
    assert R._tier_arg("0") == 0
    assert R._tier_arg("3") == 3
    with pytest.raises(argparse.ArgumentTypeError):
        R._tier_arg("0.25")
    with pytest.raises(argparse.ArgumentTypeError):
        R._tier_arg("nope")
