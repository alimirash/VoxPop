#!/usr/bin/env bash
# Build a portable Linux bundle (voxpop-bundle.tar.gz by default) for another
# Ubuntu GNOME (x86_64) machine. Local model .gz files are optional: when they
# are absent, install.sh downloads the default packs from the pinned TinyASR
# repository with SHA-256 verification.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$SRC"

TINYASR_SRC="${TINYASR_SRC:-$HOME/tinyasr}"
MODELS="${TINYASR_MODELS_SRC:-$TINYASR_SRC/models}"
OUT="${VOXPOP_BUNDLE_OUT:-$SRC/voxpop-bundle.tar.gz}"

T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
DEST="$T/voxpop"
mkdir -p "$DEST/models"

cp pyproject.toml README.md .gitignore "$DEST/"
for extra in LICENSE CHANGELOG.md CONTRIBUTING.md SECURITY.md; do
    if [ -f "$extra" ]; then
        cp "$extra" "$DEST/"
    fi
done
cp -r src native extension docs tests packaging "$DEST/"
find "$DEST" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$DEST" -type f -name '*.pyc' -delete
# Internal planning notes are never part of a published bundle.
rm -rf "$DEST/docs/superpowers"
rm -f "$DEST/native/tinyasr_bridge" "$DEST/native/tinyasr_bridge.exe"

if [ -f "$TINYASR_SRC/target/release/libtinyasr.a" ] && [ -f "$TINYASR_SRC/include/tinyasr.h" ]; then
    "$SRC/native/build-bridge.sh" --tinyasr-src "$TINYASR_SRC" --out "$DEST/native/tinyasr_bridge"
elif [ -x "$SRC/native/tinyasr_bridge" ]; then
    install -m 755 "$SRC/native/tinyasr_bridge" "$DEST/native/tinyasr_bridge"
else
    echo "WARNING: no TinyASR bridge built; destination install will need TINYASR_SRC." >&2
fi

if [ -d "$MODELS" ]; then
    shopt -s nullglob
    model_files=("$MODELS"/*.gz)
    shopt -u nullglob
    if [ "${#model_files[@]}" -gt 0 ]; then
        cp "${model_files[@]}" "$DEST/models/"
    else
        echo "No .gz models in $MODELS; install.sh will download defaults."
    fi
else
    echo "Models directory not found ($MODELS); install.sh will download defaults."
fi

cat > "$DEST/setup.sh" <<'SH'
#!/bin/sh
set -eu
cd "$(dirname "$0")"
TINYASR_MODELS_SRC="$PWD/models"
export TINYASR_MODELS_SRC
exec ./packaging/linux/install.sh "$@"
SH
chmod +x "$DEST/setup.sh" "$DEST/native/build-bridge.sh" "$DEST/packaging/linux/"*.sh

mkdir -p "$(dirname "$OUT")"
tar -czf "$OUT" -C "$T" voxpop
echo "Created $OUT ($(du -h "$OUT" | cut -f1))"
