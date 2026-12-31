#!/usr/bin/env bash
# Build the long-lived TinyASR bridge.
# Usage: build-bridge.sh [--tinyasr-src DIR] [--out PATH]
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TINYASR_SRC="${TINYASR_SRC:-$HOME/tinyasr}"
OUT="$SRC/tinyasr_bridge"

while [ $# -gt 0 ]; do
    case "$1" in
        --tinyasr-src) TINYASR_SRC="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

LIB="$TINYASR_SRC/target/release/libtinyasr.a"
INC="$TINYASR_SRC/include"
if [ ! -f "$LIB" ]; then
    echo "TinyASR static library not found: $LIB" >&2
    echo "Build it first (cd $TINYASR_SRC && cargo build --release)" >&2
    exit 1
fi
if [ ! -f "$INC/tinyasr.h" ]; then
    echo "TinyASR header not found: $INC/tinyasr.h" >&2
    exit 1
fi

echo "==> Building TinyASR bridge -> $OUT"
gcc -O2 -std=c11 -Wall -Wextra -I"$INC" "$SRC/tinyasr_bridge.c" "$LIB" \
    -lm -lpthread -ldl -o "$OUT"
chmod +x "$OUT"
echo "Built $OUT"
