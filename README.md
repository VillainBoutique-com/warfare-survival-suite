# ⚡ Warfare Survival Suite
### RF awareness tools for HackRF and Flipper Zero

> **Status: early prototype.** Only the spectrum analyzer reads a real radio. Signal Hunter, Jammer Detector and Comms Scanner run on **simulated data** and cannot detect real signals yet. GPS spoofing detection is not implemented. Don't rely on this suite for safety.

---

## 📦 What's Included

| Tool | Platform | Status | Description |
|-----|----------|--------|-------------|
| `spectrum_analyzer.py` | HackRF | **Reads a HackRF** | Spectrum sweep with peak hold, using `hackrf_sweep`. Falls back to simulated data, labelled `DEMO MODE`, if no HackRF responds |
| `signal_hunter.py` | Desktop | Simulated data | Interface prototype: lock-on tracker for unknown emitters |
| `jammer_detector.py` | Desktop | Simulated data | Interface and scoring prototype: compares band power with a baseline |
| `comms_scanner.py` | Desktop | Simulated data | Interface prototype: PMR/VHF/UHF channel activity |
| `marauder_companion/` | Flipper Zero | Source only | Serial controller for an ESP32 Marauder board |
| `proto_pirate/` | Flipper Zero | Source only, experimental | Sub-GHz capture by signal strength. Replay does not reproduce the captured signal yet |
| `index.html` | Browser | Works | Page of open-source intelligence links |
| `install.sh` | Linux, macOS, Termux | | Installs the Python and HackRF dependencies |

---

## ⚡ Quick Install

### On Android (Termux) or Linux:
```bash
pkg install python wget git -y   # Termux
# or
apt install python3 pip git -y   # Debian/Ubuntu

bash install.sh
```

### On Windows (with WSL or Git Bash):
```powershell
bash install.sh
```

---

## 🔧 Requirements

- **HackRF One** with the `hackrf` command-line tools (spectrum analyzer only)
- `Python 3.9+` with `pip`
- `numpy`, `scipy`, `matplotlib` (auto-installed)
- Flipper Zero with `ufbt` for `.fap` building

---

## ⚠️ Legal Notice

This suite is intended for research, education and authorized testing only.
Use responsibly and in compliance with local RF regulations.
