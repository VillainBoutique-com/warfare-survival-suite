#!/usr/bin/env python3
"""
jammer_detector.py — Warfare Survival Suite
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PROTOTYPE: runs on simulated data only. It does not read a radio yet, so it
cannot detect real jamming. The display and scoring logic demonstrate:
  • Baseline noise floor comparison
  • Known jammer signature pattern matching (from frequency_db.json)
  • Wideband energy rise detection
  • Multi-band sweep visualization with threat scoring

Open-source references:
  - NATO STANAG 4159 (EW threat definitions, public portions)
  - FCC Part 15 noise floor baselines
  - Open SIGINT community jammer signature archive
"""

import os, sys, json, time, datetime, csv, argparse
import numpy as np
import matplotlib
matplotlib.use('TkAgg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from matplotlib.animation import FuncAnimation
from matplotlib.patches import FancyArrowPatch
from collections import deque

SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
DATA_DIR     = os.path.join(SCRIPT_DIR, "data")
LOG_DIR      = os.path.join(DATA_DIR, "logs")
FREQ_DB_PATH = os.path.join(DATA_DIR, "frequency_db.json")
os.makedirs(LOG_DIR, exist_ok=True)

HISTORY_LEN  = 120  # seconds of history

# ── Known jammer signatures (open SIGINT references) ─────────
def load_jammer_sigs():
    db = {}
    if os.path.exists(FREQ_DB_PATH):
        with open(FREQ_DB_PATH) as f:
            db = json.load(f)
    return db.get("jammer_signatures", [
        {"name": "GPS CW Jammer",    "pattern": "cw_at_gps",  "freq_mhz": 1575.42},
        {"name": "Drone Jammer",     "pattern": "multi_cw",   "freqs_mhz": [433,915,2400,5800]},
        {"name": "Wideband Noise",   "pattern": "flat_noise", "bw_mhz": 100},
        {"name": "Swept Jammer",     "pattern": "sweep",      "sweep_rate_mhz_s": 50},
        {"name": "Barrage Jammer",   "pattern": "barrage_noise","bw_mhz": 500},
    ])

JAMMER_SIGS = load_jammer_sigs()

# ── Monitored bands (key tactical frequencies) ────────────────
MONITOR_BANDS = [
    {"name": "GPS L1",   "freq_mhz": 1575.42, "color": "#44aaff", "critical": True},
    {"name": "GPS L2",   "freq_mhz": 1227.60, "color": "#2288cc", "critical": True},
    {"name": "Drone 433","freq_mhz": 433.0,   "color": "#ff6644", "critical": False},
    {"name": "Drone 868","freq_mhz": 868.0,   "color": "#ff8844", "critical": False},
    {"name": "Drone 915","freq_mhz": 915.0,   "color": "#ffaa44", "critical": False},
    {"name": "2.4 GHz",  "freq_mhz": 2400.0,  "color": "#ff44aa", "critical": False},
    {"name": "5.8 GHz",  "freq_mhz": 5800.0,  "color": "#cc44ff", "critical": False},
    {"name": "PMR446",   "freq_mhz": 446.0,   "color": "#44ffaa", "critical": False},
]

# ── Realistic noise floor baselines (ITU-R P.372) ────────────
BASELINE_DBM = {
    "GPS L1":    -130,
    "GPS L2":    -133,
    "Drone 433": -95,
    "Drone 868": -98,
    "Drone 915": -96,
    "2.4 GHz":   -90,
    "5.8 GHz":   -88,
    "PMR446":    -97,
}
JAMMER_THRESHOLD_DB = 15  # dB rise above baseline = jam

class JammerDetector:
    def __init__(self):
        self.band_history  = {b["name"]: deque(maxlen=HISTORY_LEN) for b in MONITOR_BANDS}
        self.threat_scores = {b["name"]: 0.0 for b in MONITOR_BANDS}
        self.alert_log     = []
        self.frame_count   = 0
        self.ts            = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self._build_figure()

    def _build_figure(self):
        plt.style.use('dark_background')
        self.fig = plt.figure(figsize=(16, 9), facecolor='#080c12')
        self.fig.canvas.manager.set_window_title(
            "⚡ Warfare Survival Suite — Jammer Detector (SIMULATED)"
        )
        self.fig.text(0.5, 0.965, "SIMULATED DATA - NOT READING A RADIO",
                      ha='center', color='#ffcc00', fontsize=12, fontweight='bold')
        gs = gridspec.GridSpec(
            3, 3, figure=self.fig,
            hspace=0.45, wspace=0.3,
            left=0.06, right=0.98, top=0.93, bottom=0.06
        )

        # Threat gauge panel (top left)
        self.ax_gauge = self.fig.add_subplot(gs[0, 0])
        self.ax_gauge.set_facecolor('#0d1117')
        self.ax_gauge.set_title("THREAT LEVEL", color='#ff4444', fontsize=9, fontweight='bold')

        # Band power bars (top center)
        self.ax_bars = self.fig.add_subplot(gs[0, 1])
        self.ax_bars.set_facecolor('#0d1117')
        self.ax_bars.set_title("BAND POWER vs BASELINE", color='#ffaa00', fontsize=9, fontweight='bold')

        # Signature match (top right)
        self.ax_sig = self.fig.add_subplot(gs[0, 2])
        self.ax_sig.set_facecolor('#0d1117')
        self.ax_sig.set_title("SIGNATURE MATCH", color='#aa44ff', fontsize=9, fontweight='bold')

        # Time-series per band (middle row)
        self.ax_time = self.fig.add_subplot(gs[1, 0:3])
        self.ax_time.set_facecolor('#0d1117')
        self.ax_time.set_title("BAND POWER HISTORY (120s)", color='#00aaff', fontsize=9, fontweight='bold')
        self.ax_time.set_ylabel("Power (dBm)", color='#8899aa')
        self.ax_time.set_xlabel("Time (s ago)", color='#8899aa')
        self.ax_time.tick_params(colors='#8899aa')
        self.ax_time.grid(True, color='#1e2530', linewidth=0.5)
        self.ax_time.set_xlim(0, HISTORY_LEN)
        self.ax_time.set_ylim(-140, -40)
        for spine in self.ax_time.spines.values():
            spine.set_color('#1e2530')

        # Alert log (bottom)
        self.ax_log = self.fig.add_subplot(gs[2, 0:3])
        self.ax_log.set_facecolor('#050810')
        self.ax_log.axis('off')
        self.ax_log.set_title("ALERT LOG", color='#ff4444', fontsize=9, fontweight='bold', loc='left')

    def _get_band_power(self, band_name, freq_mhz):
        """Return simulated power. HackRF input is not implemented yet."""
        baseline = BASELINE_DBM.get(band_name, -95)
        # TODO: real HackRF single-frequency power read
        # Occasionally inject a simulated jammer event
        import random
        if random.random() < 0.05:  # 5% chance per update
            return baseline + random.uniform(20, 45)
        return baseline + np.random.normal(0, 2)

    def _score_threat(self, band_name, power_dbm):
        baseline = BASELINE_DBM.get(band_name, -95)
        rise     = power_dbm - baseline
        score    = max(0.0, min(1.0, rise / JAMMER_THRESHOLD_DB))
        # Smooth
        self.threat_scores[band_name] = (
            self.threat_scores[band_name] * 0.85 + score * 0.15
        )
        return self.threat_scores[band_name]

    def _match_signatures(self, current_powers):
        """Return best signature match and confidence."""
        results = []
        for sig in JAMMER_SIGS:
            confidence = 0.0
            if sig["pattern"] == "cw_at_gps":
                f = sig.get("freq_mhz", 1575.42)
                # find matching band
                for b in MONITOR_BANDS:
                    if abs(b["freq_mhz"] - f) < 10:
                        p = current_powers.get(b["name"], -130)
                        bl= BASELINE_DBM.get(b["name"], -130)
                        confidence = max(0, min(1, (p - bl) / 30))
            elif sig["pattern"] == "multi_cw":
                freqs = sig.get("freqs_mhz", [])
                matches = 0
                for f in freqs:
                    for b in MONITOR_BANDS:
                        if abs(b["freq_mhz"] - f) < 20:
                            p  = current_powers.get(b["name"], -100)
                            bl = BASELINE_DBM.get(b["name"], -95)
                            if p > bl + 10:
                                matches += 1
                confidence = matches / max(len(freqs), 1)
            elif sig["pattern"] == "flat_noise":
                high_count = sum(
                    1 for nm, p in current_powers.items()
                    if p > BASELINE_DBM.get(nm, -95) + 8
                )
                confidence = min(1.0, high_count / len(MONITOR_BANDS))
            results.append({"name": sig["name"], "confidence": confidence})
        results.sort(key=lambda x: x["confidence"], reverse=True)
        return results

    def _draw_gauge(self, max_threat):
        ax = self.ax_gauge
        ax.clear()
        ax.set_facecolor('#0d1117')
        ax.set_aspect('equal')
        ax.set_xlim(-1.3, 1.3)
        ax.set_ylim(-0.2, 1.3)
        ax.axis('off')

        # Gauge arc
        angles = np.linspace(np.pi, 0, 180)
        for i in range(len(angles) - 1):
            frac = i / 180
            col = plt.cm.RdYlGn_r(frac)
            ax.plot([0.9*np.cos(angles[i]), 0.9*np.cos(angles[i+1])],
                    [0.9*np.sin(angles[i]), 0.9*np.sin(angles[i+1])],
                    color=col, linewidth=6, solid_capstyle='round')

        # Needle
        needle_angle = np.pi - max_threat * np.pi
        ax.annotate("", xy=(0.75*np.cos(needle_angle), 0.75*np.sin(needle_angle)),
                    xytext=(0, 0),
                    arrowprops=dict(arrowstyle="-|>", color='white', lw=2))

        # Labels
        for label, angle in [("SAFE", np.pi*0.95), ("WARN", np.pi*0.65),
                               ("JAM!", np.pi*0.35), ("CRIT", np.pi*0.05)]:
            ax.text(1.05*np.cos(angle), 1.05*np.sin(angle), label,
                    ha='center', va='center', fontsize=6,
                    color=plt.cm.RdYlGn_r(1 - np.cos(angle)/2))

        level_color = '#00ff88' if max_threat < 0.3 else ('#ffaa00' if max_threat < 0.7 else '#ff2222')
        ax.text(0, -0.05, f"{max_threat*100:.0f}%", ha='center', va='center',
                fontsize=18, fontweight='bold', color=level_color)
        ax.set_title("THREAT LEVEL", color='#ff4444', fontsize=9, fontweight='bold')

    def _draw_bars(self, current_powers):
        ax = self.ax_bars
        ax.clear()
        ax.set_facecolor('#0d1117')
        names  = [b["name"] for b in MONITOR_BANDS]
        values = [current_powers.get(n, BASELINE_DBM.get(n, -95)) for n in names]
        bases  = [BASELINE_DBM.get(n, -95) for n in names]
        rises  = [v - b for v, b in zip(values, bases)]
        colors = ['#ff2222' if r > JAMMER_THRESHOLD_DB else
                  ('#ffaa00' if r > JAMMER_THRESHOLD_DB/2 else '#44ff88')
                  for r in rises]
        y_pos  = np.arange(len(names))
        ax.barh(y_pos, rises, color=colors, height=0.6, alpha=0.85)
        ax.axvline(JAMMER_THRESHOLD_DB, color='#ff4444', linewidth=1.5,
                   linestyle='--', alpha=0.7, label=f'Jam threshold (+{JAMMER_THRESHOLD_DB}dB)')
        ax.set_yticks(y_pos)
        ax.set_yticklabels(names, fontsize=7, color='#aabbcc')
        ax.tick_params(colors='#8899aa')
        ax.set_xlabel("Rise above baseline (dB)", color='#8899aa', fontsize=7)
        ax.set_xlim(-5, 50)
        ax.set_title("BAND POWER vs BASELINE", color='#ffaa00', fontsize=9, fontweight='bold')
        ax.grid(True, color='#1e2530', linewidth=0.4, axis='x')
        for spine in ax.spines.values():
            spine.set_color('#1e2530')
        ax.legend(fontsize=6, facecolor='#1a1f2e', edgecolor='#333')

    def _draw_signatures(self, sig_results):
        ax = self.ax_sig
        ax.clear()
        ax.set_facecolor('#0d1117')
        ax.axis('off')
        ax.set_title("SIGNATURE MATCH", color='#aa44ff', fontsize=9, fontweight='bold')
        y = 0.92
        for r in sig_results[:6]:
            conf  = r["confidence"]
            bar_w = conf * 0.6
            color = '#ff2222' if conf > 0.6 else ('#ffaa00' if conf > 0.3 else '#44ff88')
            # confidence bar
            ax.add_patch(plt.Rectangle((0.35, y - 0.04), bar_w, 0.06,
                                        color=color, alpha=0.7,
                                        transform=ax.transAxes))
            ax.text(0.02, y, r["name"][:20], transform=ax.transAxes,
                    color='#ccddee', fontsize=7)
            ax.text(0.97, y, f"{conf*100:.0f}%", transform=ax.transAxes,
                    color=color, fontsize=7, ha='right', fontweight='bold')
            y -= 0.14
            if y < 0.05:
                break

    def _draw_log(self):
        ax = self.ax_log
        ax.clear()
        ax.set_facecolor('#050810')
        ax.axis('off')
        ax.text(0, 0.95, "ALERT LOG", transform=ax.transAxes,
                color='#ff4444', fontsize=9, fontweight='bold')
        for i, entry in enumerate(self.alert_log[-4:]):
            ax.text(0.01, 0.72 - i * 0.22, entry,
                    transform=ax.transAxes, color='#ffbb44', fontsize=7.5,
                    fontfamily='monospace')

    def _update(self, frame):
        self.frame_count += 1
        now = datetime.datetime.now()

        # Collect current powers
        current_powers = {}
        for b in MONITOR_BANDS:
            p = self._get_band_power(b["name"], b["freq_mhz"])
            current_powers[b["name"]] = p
            self.band_history[b["name"]].append(p)

        # Score threats
        max_threat = 0.0
        for b in MONITOR_BANDS:
            score = self._score_threat(b["name"], current_powers[b["name"]])
            max_threat = max(max_threat, score)
            # Log alerts
            if score > 0.5:
                msg = (f"[{now.strftime('%H:%M:%S')}] ⚠ JAMMING on {b['name']} "
                       f"({current_powers[b['name']]:.1f} dBm, score {score*100:.0f}%)")
                if not self.alert_log or self.alert_log[-1] != msg:
                    self.alert_log.append(msg)
                    if len(self.alert_log) > 50:
                        self.alert_log.pop(0)

        # Match signatures
        sig_results = self._match_signatures(current_powers)

        # Draw panels
        self._draw_gauge(max_threat)
        self._draw_bars(current_powers)
        self._draw_signatures(sig_results)

        # Time series
        self.ax_time.clear()
        self.ax_time.set_facecolor('#0d1117')
        self.ax_time.set_title("BAND POWER HISTORY (120s)", color='#00aaff',
                                fontsize=9, fontweight='bold')
        self.ax_time.set_ylabel("Power (dBm)", color='#8899aa')
        self.ax_time.set_xlabel("Time (s ago)", color='#8899aa')
        self.ax_time.tick_params(colors='#8899aa')
        self.ax_time.grid(True, color='#1e2530', linewidth=0.5)
        for spine in self.ax_time.spines.values():
            spine.set_color('#1e2530')

        for b in MONITOR_BANDS:
            hist = list(self.band_history[b["name"]])
            x    = list(range(len(hist), 0, -1))
            self.ax_time.plot(x, hist, color=b["color"],
                              linewidth=0.9, label=b["name"], alpha=0.85)
            # Baseline reference
            bl = BASELINE_DBM.get(b["name"], -95)
            self.ax_time.axhline(bl, color=b["color"], linewidth=0.4,
                                 linestyle=':', alpha=0.3)

        # Jam threshold bands
        for b in MONITOR_BANDS:
            bl = BASELINE_DBM.get(b["name"], -95)
            self.ax_time.axhspan(bl + JAMMER_THRESHOLD_DB, -40,
                                 alpha=0.015, color='#ff2222')

        self.ax_time.set_xlim(HISTORY_LEN, 0)
        self.ax_time.set_ylim(-140, -40)
        self.ax_time.legend(ncol=4, fontsize=6, facecolor='#1a1f2e',
                            edgecolor='#333', loc='lower left')

        self._draw_log()

    def run(self):
        ani = FuncAnimation(self.fig, self._update, interval=250,
                            blit=False, cache_frame_data=False)
        plt.show()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Warfare Survival Suite — Jammer Detector")
    parser.add_argument("--demo", action="store_true", help="Accepted for compatibility; data is always simulated")
    parser.parse_args()

    print("=" * 60)
    print("  WARFARE SURVIVAL SUITE — Jammer Detector")
    print("  Monitoring:", ", ".join(b["name"] for b in MONITOR_BANDS))
    print("  SIMULATED DATA: this tool does not read a radio yet.")
    print("  Do not rely on it to detect real signals.")
    print("=" * 60)

    jd = JammerDetector()
    jd.run()
