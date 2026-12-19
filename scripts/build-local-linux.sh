#!/usr/bin/env bash
# Convenience wrapper around scripts/build-linux-kernel.py for local Linux builds.
#
# Reconstructs xnu-8796.141.3 from feeds.toml + patches/xnu/series and builds
# DEVELOPMENT ARM64 MH2LM using the UniXNU Linux toolchain (/opt/unixnu-linux)
# and a 100% open-source fakeroot (or an existing one via --fakeroot).
#
# Usage:
#   bash scripts/build-local-linux.sh [--clean] [-j N] [extra build-linux-kernel.py args...]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

TOOLCHAIN="${UNIXNU_TOOLCHAIN:-/opt/unixnu-linux}"
BUILD_ROOT="${MH2LM_LOCAL_BUILD_ROOT:-$REPO_ROOT/out/linux-kernel}"
TARGET_CONDITIONALS="${MH2LM_TARGET_CONDITIONALS:-$REPO_ROOT/../UniXNU/scripts/linux/TargetConditionals.h}"

if [ ! -f "$TARGET_CONDITIONALS" ] && [ -f "$REPO_ROOT/../UniXNU-src/scripts/linux/TargetConditionals.h" ]; then
  TARGET_CONDITIONALS="$REPO_ROOT/../UniXNU-src/scripts/linux/TargetConditionals.h"
fi

if [ ! -f "$TARGET_CONDITIONALS" ]; then
  echo "ERROR: TargetConditionals.h not found. Set MH2LM_TARGET_CONDITIONALS=/path/to/UniXNU/scripts/linux/TargetConditionals.h" >&2
  exit 1
fi

exec python3 "$SCRIPT_DIR/build-linux-kernel.py" \
  --toolchain "$TOOLCHAIN" \
  --build-root "$BUILD_ROOT" \
  --target-conditionals "$TARGET_CONDITIONALS" \
  "$@"
