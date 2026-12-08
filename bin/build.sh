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

. "$TMP_DIR/base/tools/platform.sh"

# Copy amake
if [[ "$IRON_PLATFORM" == "macos" ]]; then
	cp "$TMP_DIR/base/tools/bin/$IRON_PLATFORM/amake" "$BIN_DIR/amake_mac"
else
	cp "$TMP_DIR/base/tools/bin/$IRON_PLATFORM/amake" "$BIN_DIR/amake"
fi

# Build ArmorPad
(
	cd "$TMP_DIR/base/tools/pad"
	../../make --compile --embed
	if [[ "$IRON_PLATFORM" == "macos" ]]; then
		rm -rf "$BIN_DIR/ArmorPad.app"
		cp -R build/build/Release/ArmorPad.app "$BIN_DIR/ArmorPad.app"
	else
		cp build/out/ArmorPad "$BIN_DIR/ArmorPad"
	fi
)

# Build ArmorBlend
(
	cd "$TMP_DIR/paint"
	cp "$BIN_DIR/project.c" project.c
	if [[ -f "$BIN_DIR/icon.png" ]]; then
		cp "$BIN_DIR/icon.png" icon.png
	fi
	../base/make --compile --embed
	if [[ "$IRON_PLATFORM" == "macos" ]]; then
		rm -rf "$BIN_DIR/ArmorBlend.app"
		cp -R build/build/Release/ArmorBlend.app "$BIN_DIR/ArmorBlend.app"
	else
		cp build/out/ArmorBlend "$BIN_DIR/ArmorBlend"
	fi
)

# Build ArmorBlend (WASM)
if [[ "$IRON_PLATFORM" != "macos" ]] || command -v wasm-ld >/dev/null 2>&1; then
	(
		cd "$TMP_DIR/paint"
		rm -rf build
		../base/make --target wasm --compile --embed
		mkdir -p "$WEB_DIR"
		cp build/out/start.wasm build/out/start.js build/out/worker.js build/out/audio_worklet.js "$WEB_DIR/"
	)
else
	echo "Skipping WASM build (wasm-ld not found)"
fi
