#!/usr/bin/env bash
# ============================================================
#  build_all.sh — Warfare Survival Suite
#  Builds all Flipper Zero .fap apps using ufbt
# ============================================================
set -e

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
log()  { echo -e "${GREEN}[+]${NC} $1"; }
warn() { echo -e "${YELLOW}[!]${NC} $1"; }
err()  { echo -e "${RED}[✗]${NC} $1"; exit 1; }

SUITE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Check ufbt ───────────────────────────────────────────────
if ! command -v ufbt &>/dev/null; then
    warn "ufbt not found — installing..."
    pip3 install --quiet ufbt
fi

# ── Update SDK ───────────────────────────────────────────────
log "Updating Flipper Zero SDK..."
ufbt update || warn "SDK update skipped"

# ── Build each app ───────────────────────────────────────────
APPS=(
    "Drone Detector:../Drone Detector"
    "Marauder Companion:marauder_companion"
    "Proto Pirate:proto_pirate"
)

BUILT=()
FAILED=()

for entry in "${APPS[@]}"; do
    name="${entry%%:*}"
    dir="${entry##*:}"
    abs_dir="$SUITE_DIR/$dir"

    log "Building: $name"
    if [ ! -d "$abs_dir" ]; then
        warn "Directory not found: $abs_dir — skipping"
        FAILED+=("$name")
        continue
    fi

    pushd "$abs_dir" > /dev/null
    if ufbt 2>&1; then
        log "$name built OK"
        BUILT+=("$name")
        # Copy .fap to dist dir
        mkdir -p "$SUITE_DIR/dist"
        find . -name "*.fap" -exec cp {} "$SUITE_DIR/dist/" \;
    else
        err_out=$(ufbt 2>&1 || true)
        warn "Build failed for $name:"
        echo "$err_out" | tail -20
        FAILED+=("$name")
    fi
    popd > /dev/null
done

echo ""
echo "══════════════════════════════════════"
echo "  BUILD SUMMARY"
echo "══════════════════════════════════════"
for a in "${BUILT[@]}";  do echo -e "  ${GREEN}✓${NC} $a"; done
for a in "${FAILED[@]}"; do echo -e "  ${RED}✗${NC} $a"; done
echo ""
echo "  .fap files → $SUITE_DIR/dist/"
echo ""
echo "  Copy to Flipper SD: /ext/apps/<category>/"
echo "══════════════════════════════════════"
