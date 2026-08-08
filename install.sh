#!/usr/bin/env bash
# ============================================================
#  WARFARE SURVIVAL SUITE — Bootstrap Installer
#  Supports: Linux, Android (Termux), macOS
# ============================================================
set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m'

SUITE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo -e "${CYAN}"
cat << 'EOF'
 ██╗    ██╗ █████╗ ██████╗ ███████╗ █████╗ ██████╗ ███████╗
 ██║    ██║██╔══██╗██╔══██╗██╔════╝██╔══██╗██╔══██╗██╔════╝
 ██║ █╗ ██║███████║██████╔╝█████╗  ███████║██████╔╝█████╗  
 ██║███╗██║██╔══██║██╔══██╗██╔══╝  ██╔══██║██╔══██╗██╔══╝  
 ╚███╔███╔╝██║  ██║██║  ██║██║     ██║  ██║██║  ██║███████╗
  ╚══╝╚══╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝╚══════╝
              SURVIVAL SUITE — EW TOOLKIT v1.0
EOF
echo -e "${NC}"

log()  { echo -e "${GREEN}[+]${NC} $1"; }
warn() { echo -e "${YELLOW}[!]${NC} $1"; }
err()  { echo -e "${RED}[✗]${NC} $1"; }

# ── Detect environment ──────────────────────────────────────
IS_TERMUX=false
IS_LINUX=false
IS_MAC=false

if [ -n "$TERMUX_VERSION" ] || [ -d "/data/data/com.termux" ]; then
    IS_TERMUX=true; log "Detected: Android Termux"
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    IS_LINUX=true;  log "Detected: Linux"
elif [[ "$OSTYPE" == "darwin"* ]]; then
    IS_MAC=true;    log "Detected: macOS"
fi

# ── Install system packages ──────────────────────────────────
log "Installing system dependencies..."
if $IS_TERMUX; then
    pkg install -y python git libhackrf hackrf numpy scipy \
        termux-api curl wget 2>/dev/null || true
    pip install --quiet matplotlib scipy numpy pyserial colorama rich requests
elif $IS_LINUX; then
    sudo apt-get update -qq
    sudo apt-get install -y -qq python3 python3-pip git \
        hackrf libhackrf-dev libusb-1.0-0-dev curl wget 2>/dev/null || true
    pip3 install --quiet matplotlib scipy numpy pyserial colorama rich requests
elif $IS_MAC; then
    brew install hackrf python3 git 2>/dev/null || true
    pip3 install --quiet matplotlib scipy numpy pyserial colorama rich requests
fi

# ── Install Python RF libraries ──────────────────────────────
log "Installing Python RF/SDR libraries..."
pip3 install --quiet \
    pyrtlsdr \
    SoapySDR 2>/dev/null || warn "SoapySDR not available — some features limited"

# ── Create data directories ──────────────────────────────────
log "Setting up suite directories..."
mkdir -p "$SUITE_DIR/data/captures"
mkdir -p "$SUITE_DIR/data/logs"
mkdir -p "$SUITE_DIR/data/maps"
mkdir -p "$SUITE_DIR/data/signatures"

# ── Download open-source frequency databases ────────────────
log "Fetching open-source frequency reference data..."

# Radioreference public export (common military/civil bands)
FREQ_DB="$SUITE_DIR/data/frequency_db.json"
if [ ! -f "$FREQ_DB" ]; then
    python3 - <<'PYEOF'
import json, os
# Compiled from ITU Radio Regulations + open SIGINT references
freq_db = {
  "drone_bands": [
    {"name": "DJI FPV 2.4GHz",    "freq_mhz": 2400, "bw_mhz": 83,   "modulation": "FHSS/DSS"},
    {"name": "DJI FPV 5.8GHz",    "freq_mhz": 5800, "bw_mhz": 150,  "modulation": "OFDM"},
    {"name": "DJI OcuSync 900MHz","freq_mhz": 902,  "bw_mhz": 26,   "modulation": "FHSS"},
    {"name": "Generic 433MHz",    "freq_mhz": 433,  "bw_mhz": 1.74, "modulation": "OOK/FSK"},
    {"name": "Generic 868MHz",    "freq_mhz": 868,  "bw_mhz": 0.5,  "modulation": "FSK"},
    {"name": "Generic 915MHz",    "freq_mhz": 915,  "bw_mhz": 26,   "modulation": "FHSS"},
    {"name": "Video Tx 1.2GHz",   "freq_mhz": 1280, "bw_mhz": 18,   "modulation": "FM/AM"},
  ],
  "gps_bands": [
    {"name": "GPS L1",  "freq_mhz": 1575.42, "use": "Civilian primary"},
    {"name": "GPS L2",  "freq_mhz": 1227.60, "use": "Military/dual-band"},
    {"name": "GPS L5",  "freq_mhz": 1176.45, "use": "Safety-of-life"},
    {"name": "GLONASS L1", "freq_mhz": 1602.0, "use": "Russian GNSS"},
    {"name": "GLONASS L2", "freq_mhz": 1246.0, "use": "Russian GNSS"},
    {"name": "Galileo E1", "freq_mhz": 1575.42,"use": "EU GNSS"},
    {"name": "BeiDou B1", "freq_mhz": 1561.098,"use": "Chinese GNSS"},
  ],
  "comms_bands": [
    {"name": "PMR446",      "freq_mhz": 446.0,  "bw_khz": 12.5, "use": "License-free UHF"},
    {"name": "VHF Marine",  "freq_mhz": 156.8,  "bw_khz": 25,   "use": "Channel 16 distress"},
    {"name": "AM Aircraft", "freq_mhz": 121.5,  "bw_khz": 8.33, "use": "Emergency guard"},
    {"name": "MURS",        "freq_mhz": 151.82, "bw_khz": 11.25,"use": "US license-free"},
    {"name": "FRS/GMRS",    "freq_mhz": 462.5625,"bw_khz": 12.5,"use": "US family radio"},
    {"name": "UHF CB AU",   "freq_mhz": 477.0,  "bw_khz": 12.5, "use": "AU UHF CB"},
    {"name": "Ham 70cm",    "freq_mhz": 433.5,  "bw_mhz": 1.7,  "use": "Amateur UHF"},
    {"name": "Ham 2m",      "freq_mhz": 144.5,  "bw_mhz": 4,    "use": "Amateur VHF"},
  ],
  "jammer_signatures": [
    {"name": "Wideband Noise",  "pattern": "flat_noise",       "bw_mhz": 100},
    {"name": "GPS Jammer",      "pattern": "cw_at_gps",        "freq_mhz": 1575.42},
    {"name": "Swept Jammer",    "pattern": "sweep",            "sweep_rate_mhz_s": 50},
    {"name": "Drone Jammer",    "pattern": "multi_cw",         "freqs_mhz": [433,915,2400,5800]},
    {"name": "Barrage Jammer",  "pattern": "barrage_noise",    "bw_mhz": 500},
  ]
}
with open(os.path.join(os.environ.get('SUITE_DIR', '.'), 'data', 'frequency_db.json'), 'w') as f:
    json.dump(freq_db, f, indent=2)
print("Frequency database written.")
PYEOF
fi

# ── Verify HackRF ────────────────────────────────────────────
log "Checking HackRF connection..."
if hackrf_info &>/dev/null; then
    log "HackRF detected ✓"
else
    warn "HackRF not found — connect device and re-run, or tools run in demo mode"
fi

# ── Print launch menu ────────────────────────────────────────
echo ""
echo -e "${CYAN}══════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  WARFARE SURVIVAL SUITE — Ready${NC}"
echo -e "${CYAN}══════════════════════════════════════════════════${NC}"
echo ""
echo "  1) Spectrum Analyzer    →  python3 spectrum_analyzer.py"
echo "  2) Signal Hunter        →  python3 signal_hunter.py"
echo "  3) Jammer Detector      →  python3 jammer_detector.py"
echo "  4) GPS Spoof Detector   →  python3 gps_spoof_detector.py"
echo "  5) Comms Scanner        →  python3 comms_scanner.py"
echo "  6) EW Threat Map (Web)  →  cd ew_threat_map && python3 -m http.server 8080"
echo ""
echo -e "  Logs:  ${YELLOW}$SUITE_DIR/data/logs/${NC}"
echo -e "  Caps:  ${YELLOW}$SUITE_DIR/data/captures/${NC}"
echo ""
