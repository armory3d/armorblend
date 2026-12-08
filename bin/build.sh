#!/usr/bin/env bash
set -euo pipefail

BIN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TMP_DIR="$BIN_DIR/tmp"
WEB_DIR="$BIN_DIR/web"

cleanup() {
	rm -rf "$TMP_DIR"
}
trap cleanup EXIT

rm -rf "$TMP_DIR"
git clone --depth 1 https://github.com/armory3d/armory "$TMP_DIR"

# Copy amake
(
	. "$TMP_DIR/base/tools/platform.sh"
	cp "$TMP_DIR/base/tools/bin/$IRON_PLATFORM/amake" "$BIN_DIR/amake"
)

# Build ArmorPad
(
	cd "$TMP_DIR/base/tools/pad"
	../../make --compile --embed
	cp build/out/ArmorPad "$BIN_DIR/ArmorPad"
)

# Build ArmorBlend
(
	cd "$TMP_DIR/paint"
	cp "$BIN_DIR/project.c" project.c
	../base/make --compile --embed
	cp build/out/ArmorBlend "$BIN_DIR/ArmorBlend"
)

# Build ArmorBlend (WASM)
(
	cd "$TMP_DIR/paint"
	rm -rf build
	../base/make --target wasm --compile --embed
	mkdir -p "$WEB_DIR"
	cp build/out/start.wasm build/out/start.js build/out/worker.js build/out/audio_worklet.js "$WEB_DIR/"
)
