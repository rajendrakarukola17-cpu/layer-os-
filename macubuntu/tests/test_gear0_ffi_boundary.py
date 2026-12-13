"""Gear 0 FFI boundary behavior: embedded NUL, Unicode, oversized input, fallbacks.

The native library speaks NUL-terminated C strings, so any Python ``str``
containing ``\\x00`` must be routed to the pure-Python implementation rather
than silently truncated at the boundary. These tests pass with or without a
built ``celina_gear0_ffi.so``.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib

import pytest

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


@pytest.fixture
def native_lib():
    if not g._load_gear0_ffi():
        pytest.skip("native celina_gear0_ffi.so not built in this tree")
    return g._GEAR0_FFI_LIB


class _FakeLib:
    """Minimal stand-in exposing one result function and a recording free."""

    def __init__(self, result_fn, free_fn) -> None:
        self._result_fn = result_fn
        self._free_fn = free_fn

    def __getattr__(self, name):  # noqa: ANN001 - test stub
        if name == "gear0_sha256":
            return self._result_fn
        if name == "gear0_ffi_free":
            return self._free_fn
        raise AttributeError(name)


def test_real_native_path_returns_digest(native_lib) -> None:
    expected = hashlib.sha256(b"hello").hexdigest()
    assert g._ffi_call("gear0_sha256", "hello") == expected
    assert g.gear0_sha256("hello") == expected


def test_real_native_path_frees_exactly_once_per_call(native_lib, monkeypatch) -> None:
    freed: list[int] = []
    real_free = native_lib.gear0_ffi_free

    def counting_free(ptr):
        freed.append(int(ptr))
        real_free(ptr)

    monkeypatch.setattr(native_lib, "gear0_ffi_free", counting_free)
    for _ in range(3):
        before = len(freed)
        assert g._ffi_call("gear0_sha256", "hello") == hashlib.sha256(b"hello").hexdigest()
        assert len(freed) == before + 1  # exactly one free per returned allocation


def test_decode_error_frees_exactly_once(monkeypatch) -> None:
    freed: list[int] = []
    buf = ctypes.create_string_buffer(b"\xff\xfe")  # not valid UTF-8
    addr = ctypes.addressof(buf)

    def bad_result(_data):
        return addr

    monkeypatch.setattr(g, "_GEAR0_FFI_AVAILABLE", True)
    monkeypatch.setattr(g, "_GEAR0_FFI_LIB", _FakeLib(bad_result, freed.append))
    assert g._ffi_call("gear0_sha256", "x") is None
    assert freed == [addr]


def test_null_result_is_never_freed(monkeypatch) -> None:
    freed: list[int] = []

    def null_result(_data):
        return None

    monkeypatch.setattr(g, "_GEAR0_FFI_AVAILABLE", True)
    monkeypatch.setattr(g, "_GEAR0_FFI_LIB", _FakeLib(null_result, freed.append))
    assert g._ffi_call("gear0_sha256", "x") is None
    assert freed == []


def test_older_library_without_hash_symbol_falls_back(monkeypatch) -> None:
    class _Empty:
        def __getattr__(self, name):  # noqa: ANN001 - test stub
            raise AttributeError(name)

    monkeypatch.setattr(g, "_GEAR0_FFI_AVAILABLE", True)
    monkeypatch.setattr(g, "_GEAR0_FFI_LIB", _Empty())
    assert g._ffi_call("gear0_sha256", "hello") is None
    assert g.gear0_sha256("hello") == hashlib.sha256(b"hello").hexdigest()


def test_repeated_fallback_calls_are_stable(monkeypatch) -> None:
    _disable_ffi(monkeypatch)
    for _ in range(100):
        assert g.gear0_sha256("hello") == hashlib.sha256(b"hello").hexdigest()
        assert g.gear0_damerau_levenshtein("kitten", "sitting") == 3

