#!/usr/bin/env bash
set -euo pipefail

# Install llama.cpp (llama-server + sleep-mode support) with AVX2 enabled.
# Usage: install_llama_cpp.sh [--prefix /usr/local]

# --- Pinned upstream (do not float on master) -----------------------------
# Release tag:    b13024
# Commit SHA:     2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737
# Provenance (verified from the real source, retrieved 2026-12-06):
#   GitHub API  GET /repos/ggml-org/llama.cpp/git/refs/tags/b13024
#               -> object.type "commit", object.sha 2ed8d097... (lightweight tag)
#   GitHub API  GET /repos/ggml-org/llama.cpp/releases/tags/b13024
#               -> release page https://github.com/ggml-org/llama.cpp/releases/tag/b13024
# To bump: re-verify the new tag's commit via the same API, update both
# values together, and record the new provenance date. Never guess a SHA.
LLAMA_CPP_TAG="b13024"
LLAMA_CPP_COMMIT="2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737"

PREFIX="${1:-/usr/local}"
if [[ "${1:-}" == "--prefix" && -n "${2:-}" ]]; then
    PREFIX="$2"
fi

# A binary is only "already installed" if it reports the pinned build.
# Accepting any llama-server would let an unpinned distro package (e.g.
# Ubuntu's 8681) bypass the pin entirely.
# Upstream b13024 prints "version: 1.1.1-dev (build 1, commit 2ed8d09)" —
# a 7-character short commit and a build number that is NOT the tag digit
# sequence, so the pin check must accept the 7-char commit prefix (and the
# 8-char prefix / tag digits for other builds).
version_matches_pin() {
    local binary="$1" version_out
    version_out="$("$binary" --version 2>&1 || true)"
    [[ "$version_out" == *"${LLAMA_CPP_COMMIT:0:7}"* || "$version_out" == *"${LLAMA_CPP_COMMIT:0:8}"* || "$version_out" == *"${LLAMA_CPP_TAG#b}"* ]]
}

if command -v llama-server >/dev/null 2>&1; then
    if version_matches_pin "$(command -v llama-server)"; then
        echo "llama-server already installed at $(command -v llama-server) (matches pin $LLAMA_CPP_TAG)"
        exit 0
    fi
    echo "Found an unpinned llama-server at $(command -v llama-server); building pinned $LLAMA_CPP_TAG instead."
fi

# Try package manager first, but only accept it if it matches the pin.
# A distro package that does not match, or a TRANSIENT apt failure (dpkg lock
# held by unattended-upgrades, network hiccup), falls through to the pinned
# source build — which does the authoritative commit + version verification —
# instead of aborting the whole installation.
if command -v apt-get >/dev/null 2>&1 && apt-cache show llama.cpp >/dev/null 2>&1; then
    if sudo apt-get update -qq && sudo apt-get install -y llama.cpp; then
        if command -v llama-server >/dev/null 2>&1 && version_matches_pin "$(command -v llama-server)"; then
            echo "Installed pinned llama-server via apt-get"
            exit 0
        fi
        echo "apt llama.cpp does not match pin $LLAMA_CPP_TAG; continuing with pinned source build." >&2
    else
        echo "apt path unavailable (transient failure); continuing with pinned source build." >&2
    fi
fi

# Build from source with AVX2 enabled, pinned to the release above.
BUILD_DIR="${TMPDIR:-/tmp}/llama-cpp-build"
rm -rf "$BUILD_DIR"
git clone --depth 1 --branch "$LLAMA_CPP_TAG" https://github.com/ggml-org/llama.cpp.git "$BUILD_DIR"

# The clone must be exactly the pinned commit — a moved tag or a
# substituted mirror fails here, before anything is built.
ACTUAL_COMMIT="$(git -C "$BUILD_DIR" rev-parse HEAD)"
if [[ "$ACTUAL_COMMIT" != "$LLAMA_CPP_COMMIT" ]]; then
    echo "ERROR: llama.cpp checkout is $ACTUAL_COMMIT, expected pinned $LLAMA_CPP_COMMIT (tag $LLAMA_CPP_TAG)" >&2
    rm -rf "$BUILD_DIR"
    exit 1
fi

# CMAKE_INSTALL_RPATH: an installed binary in a custom --prefix must find its
# shared libs (libllama-server-impl.so etc.); without it the libs stay
# RUNPATH-less and the installed binary fails to start unless the prefix/lib
# happens to be in ld.so.conf.
cmake -S "$BUILD_DIR" -B "$BUILD_DIR/build" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_INSTALL_RPATH="$PREFIX/lib" \
    -DGGML_AVX2=ON \
    -DLLAMA_BUILD_SERVER=ON \
    -DLLAMA_BUILD_TESTS=OFF

# Build all configured targets: the upstream install rules try to install
# every configured tool/example, so a --target llama-server-only build fails
# `cmake --install` on the first unbuilt target.
cmake --build "$BUILD_DIR/build" -j"$(nproc)"
sudo cmake --install "$BUILD_DIR/build" --prefix "$PREFIX"
sudo ldconfig 2>/dev/null || true
rm -rf "$BUILD_DIR"

# The built binary must report the pinned build: llama-server --version
# prints "version: <build-number> (build N, commit <7-char>)".
# Anything else means the installed binary is not what was pinned.
VERSION_OUT="$("${PREFIX}/bin/llama-server" --version 2>&1 || true)"
if [[ "$VERSION_OUT" != *"${LLAMA_CPP_COMMIT:0:7}"* && "$VERSION_OUT" != *"${LLAMA_CPP_COMMIT:0:8}"* && "$VERSION_OUT" != *"${LLAMA_CPP_TAG#b}"* ]]; then
    echo "ERROR: installed llama-server version does not match the pin (tag $LLAMA_CPP_TAG, commit $LLAMA_CPP_COMMIT)" >&2
    echo "  llama-server --version said: ${VERSION_OUT:-<no output>}" >&2
    exit 1
fi
echo "Verified llama-server version matches pin: $VERSION_OUT"

echo "llama-server installed to ${PREFIX}/bin/llama-server"
