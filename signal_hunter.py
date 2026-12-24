#!/usr/bin/env python3
"""
signal_hunter.py — Warfare Survival Suite
Lock-on tracker for unknown emitters.
PROTOTYPE: runs on simulated data only. It does not read a radio yet.
Scans for strongest unknown signal, locks on, tracks over time.
"""
import os, json, time, datetime, argparse, numpy as np
import matplotlib
matplotlib.use('TkAgg')
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from collections import deque

SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
DATA_DIR     = os.path.join(SCRIPT_DIR, "data")
LOG_DIR      = os.path.join(DATA_DIR, "logs")
FREQ_DB_PATH = os.path.join(DATA_DIR, "frequency_db.json")
os.makedirs(LOG_DIR, exist_ok=True)

SCAN_START   = 70    # MHz
SCAN_STOP    = 1700  # MHz
SCAN_BINS    = 800
LOCK_HOLD    = 120   # samples to hold locked signal
HISTORY      = 200

def load_db():
    if os.path.exists(FREQ_DB_PATH):
        with open(FREQ_DB_PATH) as f:
            return json.load(f)
    return {}

DB = load_db()
ALL_KNOWN = [b["freq_mhz"] for cat in DB.values() if isinstance(cat, list)
             for b in cat if "freq_mhz" in b]

class SignalHunter:
    def __init__(self):
        self.freqs         = np.linspace(SCAN_START, SCAN_STOP, SCAN_BINS)
        self.locked_freq   = None
        self.locked_power  = -999
        self.lock_counter  = 0
        self.power_history = deque(maxlen=HISTORY)
        self.freq_history  = deque(maxlen=HISTORY)
        self.scan_history  = deque(maxlen=60)
        self.frame         = 0
        self._build_figure()

    def _is_known(self, freq_mhz, tol=3):
        return any(abs(freq_mhz - k) < tol for k in ALL_KNOWN)

    def _get_spectrum(self):
        powers = np.random.normal(-92, 3, SCAN_BINS)
        # Inject some signals
        import random
        for _ in range(random.randint(1, 4)):
            f_idx = random.randint(0, SCAN_BINS-1)
            bw    = random.randint(2, 15)
            amp   = random.uniform(-80, -50)
            lo, hi = max(0, f_idx-bw), min(SCAN_BINS, f_idx+bw)
            powers[lo:hi] = amp + np.random.normal(0, 1, hi-lo)
        return powers

    def _build_figure(self):
        plt.style.use('dark_background')
        self.fig = plt.figure(figsize=(16, 9), facecolor='#080c12')
        self.fig.canvas.manager.set_window_title("⚡ Warfare Survival Suite — Signal Hunter (SIMULATED)")
        self.fig.text(0.5, 0.965, "SIMULATED DATA - NOT READING A RADIO",
                      ha='center', color='#ffcc00', fontsize=12, fontweight='bold')
        gs = self.fig.add_gridspec(3, 2, hspace=0.4, wspace=0.3,
                                   left=0.06, right=0.98, top=0.93, bottom=0.06)
        self.ax_scan  = self.fig.add_subplot(gs[0, 0:2])
        self.ax_lock  = self.fig.add_subplot(gs[1, 0])
        self.ax_polar = self.fig.add_subplot(gs[1, 1], projection='polar')
        self.ax_info  = self.fig.add_subplot(gs[2, 0:2])
        for ax in [self.ax_scan, self.ax_lock, self.ax_info]:
            ax.set_facecolor('#0d1117')
            for sp in ax.spines.values(): sp.set_color('#1e2530')

    def _update(self, frame):
        self.frame += 1
        powers = self._get_spectrum()
        self.scan_history.append(powers.copy())

        # Find unknown peaks
        threshold = np.percentile(powers, 92)
        candidates = []
        for i, p in enumerate(powers):
            if p > threshold and not self._is_known(self.freqs[i]):
                candidates.append((self.freqs[i], p))

        # Lock on strongest unknown
        if candidates:
            candidates.sort(key=lambda x: -x[1])
            best_f, best_p = candidates[0]
            if self.locked_freq is None or best_p > self.locked_power - 5:
                self.locked_freq  = best_f
                self.locked_power = best_p
                self.lock_counter = LOCK_HOLD

        if self.lock_counter > 0:
            self.lock_counter -= 1
            self.power_history.append(self.locked_power + np.random.normal(0, 1.5))
            self.freq_history.append(self.locked_freq + np.random.normal(0, 0.05))
        else:
            self.locked_freq = None

        # ── Scan display ───────────────────────────────────────
        ax = self.ax_scan
        ax.clear(); ax.set_facecolor('#0d1117')
        ax.plot(self.freqs, powers, color='#00ff88', linewidth=0.7, label='Live')
        ax.axhline(threshold, color='#ffaa00', linewidth=0.8, linestyle='--',
                   label=f'Hunt threshold ({threshold:.0f}dBm)')
        # Mark known bands
        for b in DB.get("drone_bands", []):
            if SCAN_START <= b["freq_mhz"] <= SCAN_STOP:
                ax.axvline(b["freq_mhz"], color='#ff6644', alpha=0.3, linewidth=0.7)
        # Mark locked
        if self.locked_freq:
            ax.axvline(self.locked_freq, color='#ff2222', linewidth=2.0, alpha=0.85,
                       label=f'LOCKED {self.locked_freq:.1f}MHz')
        ax.set_title("WIDE SCAN — HUNTING UNKNOWN EMITTERS", color='#00ff88',
                     fontsize=9, fontweight='bold')
        ax.set_ylabel("Power (dBm)", color='#8899aa', fontsize=7)
        ax.set_xlabel("Frequency (MHz)", color='#8899aa', fontsize=7)
        ax.set_ylim(-115, -35)
        ax.tick_params(colors='#8899aa', labelsize=6)
        ax.grid(True, color='#1e2530', linewidth=0.4)
        ax.legend(fontsize=7, facecolor='#1a1f2e', edgecolor='none', loc='upper right')
        for sp in ax.spines.values(): sp.set_color('#1e2530')

        # ── Lock-on history ────────────────────────────────────
        ax2 = self.ax_lock
        ax2.clear(); ax2.set_facecolor('#0d1117')
        ph = list(self.power_history)
        fh = list(self.freq_history)
        if ph:
            ax2.plot(ph, color='#ff4444', linewidth=1.2)
            ax2.fill_between(range(len(ph)), ph, min(ph)-2, alpha=0.12, color='#ff4444')
            ax2.set_ylim(min(ph)-5, max(ph)+5)
        ax2.set_title(f"LOCKED SIGNAL POWER TRACK  {self.locked_freq:.2f}MHz"
                      if self.locked_freq else "SCANNING...",
                      color='#ff4444', fontsize=9, fontweight='bold')
        ax2.set_ylabel("dBm", color='#8899aa', fontsize=7)
        ax2.tick_params(colors='#8899aa', labelsize=6)
        ax2.grid(True, color='#1e2530', linewidth=0.4)
        for sp in ax2.spines.values(): sp.set_color('#1e2530')

        # ── Polar signal map ───────────────────────────────────
        ax3 = self.ax_polar
        ax3.clear(); ax3.set_facecolor('#0d1117')
        if candidates:
            thetas = [2 * np.pi * (f - SCAN_START) / (SCAN_STOP - SCAN_START) for f, _ in candidates[:20]]
            radii  = [(p + 115) / 70 for _, p in candidates[:20]]
            cols   = ['#ff2222' if not self._is_known(f) else '#44ff88' for f, _ in candidates[:20]]
            ax3.scatter(thetas, radii, c=cols, s=30, alpha=0.85)
        ax3.set_title("SIGNAL MAP", color='#aaaaff', fontsize=9, fontweight='bold', pad=12)
        ax3.tick_params(colors='#555566', labelsize=5)
        ax3.set_facecolor('#0d1117')
        ax3.grid(True, color='#1e2530', linewidth=0.4)

        # ── Info bar ───────────────────────────────────────────
        ax4 = self.ax_info
        ax4.clear(); ax4.set_facecolor('#050810'); ax4.axis('off')
        locked_str = (f"🔴 LOCKED: {self.locked_freq:.3f} MHz  |  "
                      f"{self.locked_power:.1f} dBm  |  "
                      f"UNKNOWN EMITTER  |  Lock TTL: {self.lock_counter}")
        color = '#ff2222' if self.locked_freq else '#44ff88'
        status = locked_str if self.locked_freq else "🟢 SCANNING — No unknown emitters above threshold"
        ax4.text(0.01, 0.6, status, transform=ax4.transAxes,
                 color=color, fontsize=9, fontweight='bold')
        ax4.text(0.01, 0.15,
                 f"  Candidates: {len(candidates)}  |  "
                 f"Known skipped: {sum(1 for f,_ in candidates if self._is_known(f))}  |  "
                 f"Frame: {self.frame}",
                 transform=ax4.transAxes, color='#8899aa', fontsize=7)

    def run(self):
        ani = FuncAnimation(self.fig, self._update, interval=200,
                            blit=False, cache_frame_data=False)
        plt.show()

if __name__ == "__main__":
    print("=" * 60)
    print("  WARFARE SURVIVAL SUITE — Signal Hunter")
    print(f"  Sweep: {SCAN_START}–{SCAN_STOP} MHz")
    print("  SIMULATED DATA: this tool does not read a radio yet.")
    print("  Do not rely on it to detect real signals.")
    print("=" * 60)
    SignalHunter().run()
