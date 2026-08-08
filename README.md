# ⚡ Warfare Survival Suite
### Multi-Platform Electronic Warfare Toolkit — HackRF + Phone + Flipper Zero

---

## 🎯 Overview

The **Warfare Survival Suite** is a unified, one-command install package that deploys a complete electronic warfare awareness toolkit across:

- 📡 **HackRF One** — RF spectrum analysis, signal hunting, jammer detection, GPS anomaly monitoring
- 📱 **Android Phone** (via Termux) — EW Threat Map, live sensor dashboard, data relay
- 🐬 **Flipper Zero** — Drone detector, Sub-GHz radar (pre-built `.fap`)

---

## 📦 Apps Included

| App | Platform | Description |
|-----|----------|-------------|
| `drone_detector.fap` | Flipper Zero | Sub-GHz drone signal radar with haptic alerts |
| `spectrum_analyzer.py` | HackRF | Full-band spectrum sweep with peak hold |
| `signal_hunter.py` | HackRF | Lock-on tracker for unknown emitters |
| `jammer_detector.py` | HackRF | Detects active RF jamming/denial attacks |
| `gps_spoof_detector.py` | HackRF | Monitors GPS L1/L2 for spoofing anomalies |
| `comms_scanner.py` | HackRF | Passive PMR/VHF/UHF comms band scanner |
| `ew_threat_map/` | Phone/Browser | Offline-capable EW Threat Map PWA |
| `install.sh` | Linux/Android | One-command bootstrap for all tools |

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

- **HackRF One** with `hackrf_tools` or `gr-osmosdr`
- `Python 3.9+` with `pip`
- `numpy`, `scipy`, `matplotlib` (auto-installed)
- Android with **Termux** for phone deployment
- Flipper Zero with `ufbt` for `.fap` building

---

## ⚠️ Legal Notice

This suite is intended for **authorized defensive electronic warfare awareness**, signals intelligence research, and personal/team force protection only.
Use responsibly and in compliance with local RF regulations.
