"""Gear 0 FFI boundary behavior: embedded NUL, Unicode, oversized input, fallbacks.

The native library speaks NUL-terminated C strings, so any Python ``str``
containing ``\\x00`` must be routed to the pure-Python implementation rather
than silently truncated at the boundary. These tests pass with or without a
built ``celina_gear0_ffi.so``.
"""

from __future__ import annotations

import base64
import hashlib

from celina_pkg import gear0_utils as g


def _disable_ffi(monkeypatch) -> None:
    monkeypatch.setattr(g, "_GEAR0_FFI_AVAILABLE", False)
    monkeypatch.setattr(g, "_GEAR0_FFI_LIB", None)
    monkeypatch.setattr(g, "_load_gear0_ffi", lambda: False)


class _OldLib:
    """Simulates a shared library that predates the distance export."""

    def __getattr__(self, name):  # noqa: ANN001 - test stub
        raise AttributeError(name)


def test_embedded_nul_uses_fallback_for_hash_and_base64() -> None:
    s = "a\x00b"
    assert g.gear0_sha256(s) == hashlib.sha256(s.encode()).hexdigest()
    assert g.gear0_md5(s) == hashlib.md5(s.encode(), usedforsecurity=False).hexdigest()
    assert g.gear0_base64_encode(s) == base64.b64encode(s.encode()).decode()


def test_embedded_nul_uses_fallback_for_distance() -> None:
    assert g.gear0_damerau_levenshtein("a\x00", "a") == 1


def test_unicode_distance_matches_reference() -> None:
    assert g.gear0_damerau_levenshtein("h\u00e9llo", "hello") == 1
    assert g.gear0_damerau_levenshtein("\u65e5\u672c\u8a9e", "\u65e5\u672c\u8a9e\u3067\u3059") == 2


def test_oversized_distance_uses_fallback() -> None:
    a = "a" * 3000
    b = "a" * 2999 + "b"
    assert g.gear0_damerau_levenshtein(a, b) == 1


def test_missing_library_falls_back(monkeypatch) -> None:
    _disable_ffi(monkeypatch)
    assert g.gear0_sha256("hello") == hashlib.sha256(b"hello").hexdigest()
    assert g.gear0_damerau_levenshtein("kitten", "sitting") == 3


def test_older_library_without_distance_export_falls_back(monkeypatch) -> None:
    monkeypatch.setattr(g, "_GEAR0_FFI_AVAILABLE", True)
    monkeypatch.setattr(g, "_GEAR0_FFI_LIB", _OldLib())
    assert g.gear0_damerau_levenshtein("kitten", "sitting") == 3


def test_nul_never_reaches_the_native_boundary(monkeypatch) -> None:
    calls: list[tuple[str, tuple]] = []

    class _RecordingLib:
        def __getattr__(self, name):  # noqa: ANN001 - test stub
            def fn(*args):
                calls.append((name, args))
                return b"x"

            return fn

    monkeypatch.setattr(g, "_GEAR0_FFI_AVAILABLE", True)
    monkeypatch.setattr(g, "_GEAR0_FFI_LIB", _RecordingLib())
    assert g._ffi_call("gear0_sha256", "a\x00b") is None
    assert g._ffi_call_dl("a\x00", "a") is None
    assert calls == []
