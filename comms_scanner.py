#!/usr/bin/env python3
"""
comms_scanner.py — Warfare Survival Suite
Passive PMR/VHF/UHF/AM-aircraft comms band scanner.
PROTOTYPE: runs on simulated data only. It does not read a radio yet.
Auto-squelch, voice activity detection, channel logging.
"""
import os, json, time, datetime, numpy as np
import matplotlib
matplotlib.use('TkAgg')
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from collections import deque

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR   = os.path.join(SCRIPT_DIR, "data")
LOG_DIR    = os.path.join(DATA_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

CHANNELS = [
    {"name": "Guard 121.5",  "freq_mhz": 121.500, "type": "AM Aircraft",   "color": "#ffdd44", "bw_khz": 8.33},
    {"name": "VHF Mar 16",   "freq_mhz": 156.800, "type": "Marine VHF",    "color": "#44aaff", "bw_khz": 25},
    {"name": "Ham 2m",       "freq_mhz": 144.500, "type": "Amateur VHF",   "color": "#44ffaa", "bw_khz": 15},
    {"name": "MURS 1",       "freq_mhz": 151.820, "type": "MURS",          "color": "#aaffcc", "bw_khz": 11.25},
    {"name": "PMR446-1",     "freq_mhz": 446.006, "type": "PMR446",        "color": "#ff8844", "bw_khz": 12.5},
    {"name": "PMR446-2",     "freq_mhz": 446.019, "type": "PMR446",        "color": "#ff9955", "bw_khz": 12.5},
    {"name": "PMR446-3",     "freq_mhz": 446.031, "type": "PMR446",        "color": "#ffaa66", "bw_khz": 12.5},
    {"name": "PMR446-4",     "freq_mhz": 446.044, "type": "PMR446",        "color": "#ffbb77", "bw_khz": 12.5},
    {"name": "PMR446-5",     "freq_mhz": 446.056, "type": "PMR446",        "color": "#ffcc88", "bw_khz": 12.5},
    {"name": "PMR446-6",     "freq_mhz": 446.069, "type": "PMR446",        "color": "#ffdd99", "bw_khz": 12.5},
    {"name": "PMR446-7",     "freq_mhz": 446.081, "type": "PMR446",        "color": "#ffeebb", "bw_khz": 12.5},
    {"name": "PMR446-8",     "freq_mhz": 446.094, "type": "PMR446",        "color": "#ffffcc", "bw_khz": 12.5},
    {"name": "FRS 1",        "freq_mhz": 462.563, "type": "FRS/GMRS",      "color": "#cc44ff", "bw_khz": 12.5},
    {"name": "FRS 2",        "freq_mhz": 462.588, "type": "FRS/GMRS",      "color": "#dd55ff", "bw_khz": 12.5},
    {"name": "Ham 70cm",     "freq_mhz": 433.500, "type": "Amateur UHF",   "color": "#44ffff", "bw_khz": 12.5},
    {"name": "UHF CB 40",    "freq_mhz": 477.400, "type": "UHF CB",        "color": "#aaaaff", "bw_khz": 12.5},
]

SQUELCH_DBM = -92

class CommsScanner:
    def __init__(self):
        self.ch_history  = {c["name"]: deque(maxlen=200) for c in CHANNELS}
        self.ch_active   = {c["name"]: False for c in CHANNELS}
        self.activity_log= []
        self.scan_ptr    = 0
        self.frame       = 0
        self._build_figure()

    def _get_power(self, ch):
        base = -94
        import random
        if random.random() < 0.04:
            return base + random.uniform(15, 35)
        return base + np.random.normal(0, 2)

    def _build_figure(self):
        plt.style.use('dark_background')
        self.fig = plt.figure(figsize=(16, 9), facecolor='#07080f')
        self.fig.canvas.manager.set_window_title("⚡ Warfare Survival Suite — Comms Scanner (SIMULATED)")
        self.fig.text(0.5, 0.965, "SIMULATED DATA - NOT READING A RADIO",
                      ha='center', color='#ffcc00', fontsize=12, fontweight='bold')
        gs = self.fig.add_gridspec(2, 2, hspace=0.4, wspace=0.3,
                                   left=0.06, right=0.98, top=0.93, bottom=0.06)
        self.ax_bars = self.fig.add_subplot(gs[0, 0:2])
        self.ax_hist = self.fig.add_subplot(gs[1, 0])
        self.ax_log  = self.fig.add_subplot(gs[1, 1])
        for ax in [self.ax_bars, self.ax_hist, self.ax_log]:
            ax.set_facecolor('#0d1117')
            for sp in ax.spines.values(): sp.set_color('#1e2530')

    def _update(self, frame):
        self.frame += 1
        now = datetime.datetime.now()

        for ch in CHANNELS:
            p = self._get_power(ch)
            self.ch_history[ch["name"]].append(p)
            was_active = self.ch_active[ch["name"]]
            self.ch_active[ch["name"]] = p > SQUELCH_DBM
            if not was_active and self.ch_active[ch["name"]]:
                msg = f"[{now.strftime('%H:%M:%S')}] ▶ ACTIVE: {ch['name']} ({ch['freq_mhz']}MHz) {p:.0f}dBm"
                self.activity_log.append(msg)

        # ── Channel power bars ─────────────────────────────────
        ax = self.ax_bars
        ax.clear(); ax.set_facecolor('#0d1117')
        names  = [c["name"] for c in CHANNELS]
        powers = [list(self.ch_history[c["name"]])[-1] if self.ch_history[c["name"]] else -95
                  for c in CHANNELS]
        colors = [('#ff2222' if self.ch_active[c["name"]] else c["color"]) for c in CHANNELS]
        y_pos  = np.arange(len(CHANNELS))
        bars   = ax.barh(y_pos, powers, color=colors, height=0.65, alpha=0.85)
        ax.axvline(SQUELCH_DBM, color='#ffaa00', linewidth=1.5, linestyle='--',
                   label=f'Squelch ({SQUELCH_DBM}dBm)', alpha=0.8)
        ax.set_yticks(y_pos)
        ax.set_yticklabels([f"{c['name']}  {c['freq_mhz']:.3f}MHz" for c in CHANNELS],
                           fontsize=6.5, color='#aabbcc')
        ax.set_xlim(-110, -45)
        ax.set_xlabel("Power (dBm)", color='#8899aa', fontsize=7)
        ax.set_title("COMMS SCANNER — ALL CHANNELS", color='#00ff88', fontsize=9, fontweight='bold')
        ax.tick_params(colors='#8899aa', labelsize=6)
        ax.grid(True, color='#1e2530', linewidth=0.4, axis='x')
        ax.legend(fontsize=7, facecolor='#1a1f2e', edgecolor='none', loc='lower right')
        for sp in ax.spines.values(): sp.set_color('#1e2530')
        # Active indicators
        for i, ch in enumerate(CHANNELS):
            if self.ch_active[ch["name"]]:
                ax.text(-47, i, " ◀ ACTIVE", color='#ff2222', fontsize=7, fontweight='bold', va='center')

        # ── Time history of most active channel ───────────────
        ax2 = self.ax_hist
        ax2.clear(); ax2.set_facecolor('#0d1117')
        # Find most active
        active_ch = next((c for c in CHANNELS if self.ch_active[c["name"]]), CHANNELS[0])
        hist = list(self.ch_history[active_ch["name"]])
        if hist:
            ax2.plot(hist, color=active_ch["color"], linewidth=1.0)
            ax2.fill_between(range(len(hist)), hist, -100, alpha=0.1, color=active_ch["color"])
            ax2.axhline(SQUELCH_DBM, color='#ffaa00', linewidth=0.8, linestyle='--', alpha=0.6)
        ax2.set_ylim(-105, -50)
        ax2.set_title(f"ACTIVE CHANNEL: {active_ch['name']}", color=active_ch["color"],
                      fontsize=9, fontweight='bold')
        ax2.set_ylabel("Power (dBm)", color='#8899aa', fontsize=7)
        ax2.set_xlabel("Samples", color='#8899aa', fontsize=7)
        ax2.tick_params(colors='#8899aa', labelsize=6)
        ax2.grid(True, color='#1e2530', linewidth=0.4)
        for sp in ax2.spines.values(): sp.set_color('#1e2530')

        # ── Activity log ───────────────────────────────────────
        ax3 = self.ax_log
        ax3.clear(); ax3.set_facecolor('#0d1117'); ax3.axis('off')
        ax3.set_title("TRANSMISSION LOG", color='#ffaa00', fontsize=9, fontweight='bold')
        for i, entry in enumerate(self.activity_log[-10:]):
            ax3.text(0.02, 0.92 - i*0.09, entry, transform=ax3.transAxes,
                     color='#44ffaa', fontsize=6.5, fontfamily='monospace')

    def run(self):
        ani = FuncAnimation(self.fig, self._update, interval=250,
                            blit=False, cache_frame_data=False)
        plt.show()

if __name__ == "__main__":
    print("=" * 60)
    print("  WARFARE SURVIVAL SUITE — Comms Scanner")
    print(f"  Monitoring {len(CHANNELS)} channels")
    print("  SIMULATED DATA: this tool does not read a radio yet.")
    print("  Do not rely on it to detect real signals.")
    print("=" * 60)
    CommsScanner().run()
