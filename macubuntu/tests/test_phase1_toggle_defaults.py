"""Toggle-defaults audit guard: matrix must document every traced default.

Extracts the canonical ``${VAR:-default}`` assignments from
``core/common.sh`` (init_defaults), profile toggle values from
``profiles/*.env``, and referenced-but-never-defaulted toggles across
install.sh/common.sh/stages. Fails when the feature matrix stops
naming a default, when an orchestration default changes unpinned, or
when a new toggle appears without a traced default. Text-only scan.
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
MATRIX = REPO_ROOT.parent / "docs" / "PRODUCTION_FEATURE_MATRIX.md"
TOGGLE_RE = re.compile(r"^(ENABLE|DISABLE|SKIP)_[A-Z0-9_]+$")
DEFAULT_RE = re.compile(r"\$\{([A-Z][A-Z0-9_]*):-([^}]*)\}")
REF_RE = re.compile(r"\b([A-Z][A-Z0-9_]{2,})\b")
ASSIGN_RE = re.compile(r"^\s*(?:export\s+)?([A-Z][A-Z0-9_]*)=(.*)$", re.M)

EXPECTED_PROFILE_TOGGLES = {
    "ENABLE_LADYBUG_GRAPH": {"8gb": "false", "16gb": "true", "32gb": "true"},
    "ENABLE_GLINER_SLOTS": {"8gb": "false", "16gb": "true", "32gb": "true"},
    "ENABLE_ASTRA_1FPS_BUFFER": {"8gb": "false", "16gb": "false", "32gb": "true"},
    "ENABLE_LIBKRUN_SANDBOX": {"8gb": "false", "16gb": "true", "32gb": "true"},
}
EXPECTED_UNDEFAULTED = {"DISABLE_PER_FRAME", "DISABLE_PER_FRAME_BLUR", "SKIP_PRELOAD"}
EXPECTED_ORCHESTRATION = {"PROFILE": "default-8gb", "CONTINUE_ON_ERROR": "true", "DRY_RUN": "0"}


def _defaults_from(text: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for name, value in DEFAULT_RE.findall(text):
        found.setdefault(name, set()).add(value.strip('"').strip("'"))
    return found


def test_common_defaults_documented_in_matrix():
    doc = MATRIX.read_text(encoding="utf-8")
    common = (REPO_ROOT / "core" / "common.sh").read_text(encoding="utf-8")
    defaults = {k: v for k, v in _defaults_from(common).items() if TOGGLE_RE.match(k)}
    assert len(defaults) >= 70, f"expected init_defaults scale, got {len(defaults)}"
    missing = []
    for name, values in sorted(defaults.items()):
        assert len(values) == 1, f"{name} has multiple common.sh defaults: {values}"
        needle = f"{name}={next(iter(values))}"
        if needle not in doc:
            missing.append(needle)
    assert not missing, f"toggle defaults missing from matrix: {missing}"


def test_orchestration_defaults_pinned():
    common = (REPO_ROOT / "core" / "common.sh").read_text(encoding="utf-8")
    defaults = _defaults_from(common)
    for name, expected in EXPECTED_ORCHESTRATION.items():
        assert defaults.get(name) == {expected}, f"{name} defaults changed: {defaults.get(name)}"


def test_profile_toggle_values_pinned_and_documented():
    doc = MATRIX.read_text(encoding="utf-8")
    for profile in ("8gb", "16gb", "32gb"):
        env_file = REPO_ROOT / "profiles" / f"{profile}.env"
        text = env_file.read_text(encoding="utf-8")
        for name, expected_by_profile in EXPECTED_PROFILE_TOGGLES.items():
            match = re.search(rf"^{name}=(.*)$", text, re.M)
            assert match, f"{name} missing from {profile}.env"
            assert match.group(1).strip() == expected_by_profile[profile], (
                f"{name} {profile} default changed: {match.group(1)!r}")
    for name in EXPECTED_PROFILE_TOGGLES:
        assert name in doc


def test_undefaulted_toggles_are_exactly_the_stage_internal_ones():
    files = [REPO_ROOT / "install.sh", REPO_ROOT / "core" / "common.sh"]
    files += sorted((REPO_ROOT / "stages").glob("*.sh"))
    defaults: set[str] = set()
    refs: set[str] = set()
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        defaults |= {n for n in _defaults_from(text) if TOGGLE_RE.match(n)}
        refs |= {n for n in REF_RE.findall(text) if TOGGLE_RE.match(n)}
    for env_file in sorted((REPO_ROOT / "profiles").glob("*.env")):
        for name, _value in ASSIGN_RE.findall(env_file.read_text(encoding="utf-8")):
            if TOGGLE_RE.match(name):
                defaults.add(name)
    undefaulted = (refs - defaults) - {"SKIP_LIST"}
    assert undefaulted == EXPECTED_UNDEFAULTED, (
        f"undefaulted toggles changed: {sorted(undefaulted)}")
