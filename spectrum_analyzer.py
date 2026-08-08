#!/usr/bin/env python3
"""
spectrum_analyzer.py — Warfare Survival Suite
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
HackRF-driven spectrum analyzer with:
  • Real-time matplotlib waterfall display
  • Peak-hold trace
  • Known-band overlay (drone, GPS, comms) from local frequency_db.json
  • Auto-detection annotations
  • CSV capture logging

Open-source data: ITU Radio Regulations + public SIGINT references
Requires: hackrf CLI tools or pyrtlsdr fallback
"""

import os, sys, json, time, datetime, csv, threading, subprocess, math, argparse
import numpy as np
import matplotlib
matplotlib.use('TkAgg')  # works on Termux with X/VNC and desktop Linux
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.animation import FuncAnimation
from collections import deque

# ── Config ───────────────────────────────────────────────────
SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
DATA_DIR     = os.path.join(SCRIPT_DIR, "data")
LOG_DIR      = os.path.join(DATA_DIR, "logs")
CAP_DIR      = os.path.join(DATA_DIR, "captures")
FREQ_DB_PATH = os.path.join(DATA_DIR, "frequency_db.json")

os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(CAP_DIR, exist_ok=True)

# Default sweep: 70 MHz → 6000 MHz (HackRF full range)
DEFAULT_START_MHZ = 70
DEFAULT_STOP_MHZ  = 1700
DEFAULT_BIN_SIZE  = 500_000   # 500 kHz bins
WATERFALL_ROWS    = 80        # history rows
UPDATE_INTERVAL   = 150       # ms

DEMO_MODE = False  # Set True if no HackRF connected

# ── Frequency database ───────────────────────────────────────
def load_freq_db():
    if os.path.exists(FREQ_DB_PATH):
        with open(FREQ_DB_PATH) as f:
            return json.load(f)
    # Fallback inline
    return {
        "drone_bands": [
            {"name": "433MHz", "freq_mhz": 433,  "bw_mhz": 1.74},
            {"name": "868MHz", "freq_mhz": 868,  "bw_mhz": 0.5},
            {"name": "915MHz", "freq_mhz": 915,  "bw_mhz": 26},
        ],
        "gps_bands": [
            {"name": "GPS L1", "freq_mhz": 1575.42},
            {"name": "GPS L2", "freq_mhz": 1227.60},
        ],
        "comms_bands": [
            {"name": "PMR446", "freq_mhz": 446.0},
            {"name": "Aircraft", "freq_mhz": 121.5},
        ],
        "jammer_signatures": []
    }

FREQ_DB = load_freq_db()

# ── HackRF sweep via subprocess ──────────────────────────────
def run_hackrf_sweep(start_mhz, stop_mhz, bin_size_hz=DEFAULT_BIN_SIZE):
    """Call hackrf_sweep and return (freqs_mhz, powers_dbm) arrays."""
    try:
        cmd = [
            "hackrf_sweep",
            f"-f {start_mhz}:{stop_mhz}",
            f"-B {bin_size_hz}",
            "-N 1",  # one pass
            "-w 100000"
        ]
        result = subprocess.run(
            " ".join(cmd), shell=True, capture_output=True, text=True, timeout=8
        )
        lines = result.stdout.strip().split('\n')
        freqs, powers = [], []
        for line in lines:
            parts = line.strip().split(',')
            if len(parts) < 7:
                continue
            try:
                hz_low  = float(parts[2])
                hz_step = float(parts[4])
                dbs = [float(x) for x in parts[6:]]
                for i, db in enumerate(dbs):
                    freqs.append((hz_low + i * hz_step) / 1e6)
                    powers.append(db)
            except ValueError:
                continue
        if freqs:
            return np.array(freqs), np.array(powers)
    except Exception as e:
        pass
    return None, None

def generate_demo_spectrum(start_mhz, stop_mhz, bin_size_hz=DEFAULT_BIN_SIZE):
    """Synthetic spectrum with realistic noise floor + known-band signals."""
    n_bins = int((stop_mhz - start_mhz) * 1e6 / bin_size_hz)
    freqs  = np.linspace(start_mhz, stop_mhz, n_bins)
    # Noise floor ~-95 dBm with thermal variation
    powers = np.random.normal(-92, 3, n_bins)

    # Inject known signals
    for band in FREQ_DB.get("drone_bands", []):
        f = band["freq_mhz"]
        if start_mhz <= f <= stop_mhz:
            bw  = band.get("bw_mhz", 1)
            idx = np.where((freqs >= f - bw/2) & (freqs <= f + bw/2))[0]
            amp = np.random.uniform(-65, -45)
            powers[idx] = amp + np.random.normal(0, 2, len(idx))

    for band in FREQ_DB.get("gps_bands", []):
        f = band["freq_mhz"]
        if start_mhz <= f <= stop_mhz:
            idx = np.where(np.abs(freqs - f) < 1)[0]
            powers[idx] = np.random.uniform(-130, -125)  # GPS is very weak

    for band in FREQ_DB.get("comms_bands", []):
        f = band["freq_mhz"]
        if start_mhz <= f <= stop_mhz:
            idx = np.where(np.abs(freqs - f) < 0.5)[0]
            if np.random.random() > 0.6:  # not always active
                powers[idx] = np.random.uniform(-80, -55)

    return freqs, powers

# ── Matplotlib setup ──────────────────────────────────────────
class SpectrumAnalyzer:
    def __init__(self, start_mhz=DEFAULT_START_MHZ, stop_mhz=DEFAULT_STOP_MHZ):
        self.start_mhz  = start_mhz
        self.stop_mhz   = stop_mhz
        self.peak_hold  = None
        self.waterfall  = deque(maxlen=WATERFALL_ROWS)
        self.freqs      = None
        self.powers     = None
        self.capture_log= []
        self.frame_count= 0
        self.demo       = DEMO_MODE

        # Custom waterfall colormap: black → purple → cyan → yellow → white
        cmap_colors = [
            (0.0,  (0.0,  0.0,  0.0 )),
            (0.25, (0.2,  0.0,  0.4 )),
            (0.5,  (0.0,  0.8,  0.8 )),
            (0.75, (1.0,  0.8,  0.0 )),
            (1.0,  (1.0,  1.0,  1.0 )),
        ]
        cmap_r = [(p, c[0], c[0]) for p, c in cmap_colors]
        cmap_g = [(p, c[1], c[1]) for p, c in cmap_colors]
        cmap_b = [(p, c[2], c[2]) for p, c in cmap_colors]
        self.wf_cmap = LinearSegmentedColormap(
            'ew_wf', {'red': cmap_r, 'green': cmap_g, 'blue': cmap_b}
        )

        self._build_figure()
        self.timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    def _build_figure(self):
        plt.style.use('dark_background')
        self.fig = plt.figure(figsize=(16, 9), facecolor='#0a0d14')
        self.fig.canvas.manager.set_window_title(
            "⚡ Warfare Survival Suite — Spectrum Analyzer"
        )
        gs = self.fig.add_gridspec(
            3, 2,
            height_ratios=[2, 3, 1],
            width_ratios=[4, 1],
            hspace=0.35,
            wspace=0.08,
            left=0.06, right=0.98, top=0.93, bottom=0.06
        )

        # Spectrum trace
        self.ax_spec = self.fig.add_subplot(gs[0, 0])
        self.ax_spec.set_facecolor('#0d1117')
        self.ax_spec.set_title("LIVE SPECTRUM TRACE", color='#00ff88',
                                fontsize=10, loc='left', fontweight='bold')
        self.ax_spec.set_ylabel("Power (dBm)", color='#8899aa')
        self.ax_spec.set_ylim(-120, -20)
        self.ax_spec.tick_params(colors='#8899aa')
        for spine in self.ax_spec.spines.values():
            spine.set_color('#1e2530')
        self.ax_spec.grid(True, color='#1e2530', linewidth=0.5, alpha=0.7)

        # Waterfall
        self.ax_wf = self.fig.add_subplot(gs[1, 0])
        self.ax_wf.set_facecolor('#0d1117')
        self.ax_wf.set_title("WATERFALL (time ↓)", color='#00aaff',
                              fontsize=10, loc='left', fontweight='bold')
        self.ax_wf.set_ylabel("Time →", color='#8899aa')
        self.ax_wf.set_xlabel("Frequency (MHz)", color='#8899aa')
        self.ax_wf.tick_params(colors='#8899aa')
        for spine in self.ax_wf.spines.values():
            spine.set_color('#1e2530')

        # Band legend panel
        self.ax_legend = self.fig.add_subplot(gs[0:2, 1])
        self.ax_legend.set_facecolor('#0d1117')
        self.ax_legend.axis('off')
        self.ax_legend.set_title("BAND REFERENCE", color='#ffaa00',
                                  fontsize=9, fontweight='bold')

        # Status bar
        self.ax_status = self.fig.add_subplot(gs[2, 0:2])
        self.ax_status.set_facecolor('#050810')
        self.ax_status.axis('off')

        # Init placeholder plot objects
        dummy_f = np.linspace(self.start_mhz, self.stop_mhz, 200)
        dummy_p = np.full(200, -95)
        self.line_live, = self.ax_spec.plot(
            dummy_f, dummy_p, color='#00ff88', linewidth=0.8, label='Live'
        )
        self.line_peak, = self.ax_spec.plot(
            dummy_f, dummy_p, color='#ff4444', linewidth=0.8,
            linestyle='--', alpha=0.7, label='Peak Hold'
        )
        self.ax_spec.legend(loc='upper right', fontsize=7,
                            facecolor='#1a1f2e', edgecolor='#333')

        wf_init = np.full((WATERFALL_ROWS, 200), -95)
        self.img_wf = self.ax_wf.imshow(
            wf_init, aspect='auto', origin='upper',
            cmap=self.wf_cmap, vmin=-110, vmax=-40,
            extent=[self.start_mhz, self.stop_mhz, WATERFALL_ROWS, 0]
        )
        plt.colorbar(self.img_wf, ax=self.ax_wf,
                     label='dBm', orientation='horizontal',
                     fraction=0.03, pad=0.18).ax.tick_params(colors='#8899aa')

        self._draw_band_legend()
        self._draw_status("Initializing…")

    def _draw_band_legend(self):
        ax = self.ax_legend
        ax.clear()
        ax.set_facecolor('#0d1117')
        ax.axis('off')
        ax.set_title("BAND REFERENCE", color='#ffaa00',
                     fontsize=9, fontweight='bold')
        y = 0.95
        dy = 0.055

        sections = [
            ("🚁 DRONE BANDS",    "#ff6644", "drone_bands",   "freq_mhz", "name"),
            ("🛰 GPS/GNSS",       "#44aaff", "gps_bands",     "freq_mhz", "name"),
            ("📻 COMMS BANDS",    "#aaffaa", "comms_bands",   "freq_mhz", "name"),
        ]

        for title, color, key, fkey, nkey in sections:
            ax.text(0.05, y, title, transform=ax.transAxes,
                    color=color, fontsize=8, fontweight='bold')
            y -= dy * 0.8
            for band in FREQ_DB.get(key, []):
                f   = band.get(fkey, 0)
                nm  = band.get(nkey, "?")
                if self.start_mhz <= f <= self.stop_mhz:
                    marker = "◆"
                    col2   = color
                else:
                    marker = "◇"
                    col2   = '#555566'
                ax.text(0.08, y, f"{marker} {nm}  {f:.2f} MHz",
                        transform=ax.transAxes,
                        color=col2, fontsize=6.5)
                y -= dy * 0.75
                if y < 0.02:
                    break
            y -= dy * 0.4

    def _draw_status(self, msg, detections=None):
        ax = self.ax_status
        ax.clear()
        ax.set_facecolor('#050810')
        ax.axis('off')
        ax.text(0.01, 0.7, f"⚡ {msg}",
                transform=ax.transAxes, color='#00ff88', fontsize=8)
        if detections:
            det_str = "  |  ".join(
                [f"🔴 {d['name']} @ {d['freq']:.1f} MHz ({d['power']:.0f} dBm)"
                 for d in detections[:5]]
            )
            ax.text(0.01, 0.2, det_str,
                    transform=ax.transAxes, color='#ff4444', fontsize=7.5,
                    fontweight='bold')
        ax.text(0.85, 0.7, f"Frame: {self.frame_count}  |  "
                            f"Range: {self.start_mhz}–{self.stop_mhz} MHz",
                transform=ax.transAxes, color='#8899aa', fontsize=7)

    def _overlay_bands(self, ax, freqs):
        """Draw vertical band markers on spectrum/waterfall axes."""
        for band in FREQ_DB.get("drone_bands", []):
            f = band["freq_mhz"]
            if self.start_mhz <= f <= self.stop_mhz:
                ax.axvline(f, color='#ff6644', alpha=0.35, linewidth=0.8, linestyle=':')
                ax.text(f, ax.get_ylim()[1] * 0.97 if hasattr(ax, 'get_ylim') else 0,
                        band["name"][:6], color='#ff6644', fontsize=5.5,
                        rotation=90, va='top', ha='center')

        for band in FREQ_DB.get("gps_bands", []):
            f = band["freq_mhz"]
            if self.start_mhz <= f <= self.stop_mhz:
                ax.axvline(f, color='#44aaff', alpha=0.4, linewidth=0.8, linestyle='-.')

        for band in FREQ_DB.get("comms_bands", []):
            f = band["freq_mhz"]
            if self.start_mhz <= f <= self.stop_mhz:
                ax.axvline(f, color='#aaffaa', alpha=0.3, linewidth=0.6, linestyle=':')

    def _detect_signals(self, freqs, powers, threshold=-80):
        """Simple threshold-based detection with band matching."""
        detections = []
        above = powers > threshold
        # Group consecutive above-threshold bins
        in_signal = False
        sig_start = 0
        for i, a in enumerate(above):
            if a and not in_signal:
                in_signal  = True
                sig_start  = i
            elif not a and in_signal:
                in_signal  = False
                seg_f = freqs[sig_start:i]
                seg_p = powers[sig_start:i]
                peak_f = seg_f[np.argmax(seg_p)]
                peak_p = seg_p.max()
                name = self._match_band(peak_f)
                detections.append({
                    "freq":  peak_f,
                    "power": peak_p,
                    "name":  name,
                    "time":  datetime.datetime.now().isoformat()
                })
        return detections

    def _match_band(self, freq_mhz, tol_mhz=5):
        all_bands = (
            FREQ_DB.get("drone_bands", []) +
            FREQ_DB.get("gps_bands", [])   +
            FREQ_DB.get("comms_bands", [])
        )
        closest = min(all_bands, key=lambda b: abs(b["freq_mhz"] - freq_mhz), default=None)
        if closest and abs(closest["freq_mhz"] - freq_mhz) <= tol_mhz:
            return closest["name"]
        return f"Unknown {freq_mhz:.1f}MHz"

    def _update(self, frame):
        self.frame_count += 1

        # Fetch spectrum
        if not self.demo:
            freqs, powers = run_hackrf_sweep(self.start_mhz, self.stop_mhz)
            if freqs is None:
                self.demo = True

        if self.demo or self.freqs is None:
            freqs, powers = generate_demo_spectrum(self.start_mhz, self.stop_mhz)

        self.freqs  = freqs
        self.powers = powers

        # Peak hold
        if self.peak_hold is None or len(self.peak_hold) != len(powers):
            self.peak_hold = powers.copy()
        else:
            self.peak_hold = np.maximum(self.peak_hold, powers)

        # Update spectrum trace
        self.line_live.set_xdata(freqs)
        self.line_live.set_ydata(powers)
        self.line_peak.set_xdata(freqs)
        self.line_peak.set_ydata(self.peak_hold)
        self.ax_spec.set_xlim(freqs[0], freqs[-1])

        # Overlay band markers
        self.ax_spec.lines = self.ax_spec.lines[:2]  # keep only live + peak
        self._overlay_bands(self.ax_spec, freqs)

        # Waterfall
        self.waterfall.append(powers.copy())
        wf_matrix = np.array(list(self.waterfall))
        rows_needed = WATERFALL_ROWS
        if len(wf_matrix) < rows_needed:
            pad = np.full((rows_needed - len(wf_matrix), len(powers)), -95)
            wf_matrix = np.vstack([pad, wf_matrix])
        # Resize waterfall if bin count changed
        cols = wf_matrix.shape[1]
        self.img_wf.set_data(wf_matrix)
        self.img_wf.set_extent([freqs[0], freqs[-1], rows_needed, 0])

        # Detect signals
        detections = self._detect_signals(freqs, powers)
        if detections:
            self._log_detections(detections)

        # Status
        mode_str = "DEMO MODE" if self.demo else "HackRF LIVE"
        self._draw_status(
            f"{mode_str}  |  {datetime.datetime.now().strftime('%H:%M:%S')}",
            detections
        )

        return [self.line_live, self.line_peak, self.img_wf]

    def _log_detections(self, detections):
        path = os.path.join(LOG_DIR, f"detections_{self.timestamp}.csv")
        write_header = not os.path.exists(path)
        with open(path, 'a', newline='') as f:
            w = csv.DictWriter(f, fieldnames=["time","name","freq","power"])
            if write_header:
                w.writeheader()
            w.writerows(detections)

    def run(self):
        ani = FuncAnimation(
            self.fig, self._update,
            interval=UPDATE_INTERVAL,
            blit=False, cache_frame_data=False
        )
        plt.tight_layout()
        plt.show()


# ── Entry point ───────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Warfare Survival Suite — Spectrum Analyzer"
    )
    parser.add_argument("--start",  type=float, default=DEFAULT_START_MHZ,
                        help="Start frequency MHz (default 70)")
    parser.add_argument("--stop",   type=float, default=DEFAULT_STOP_MHZ,
                        help="Stop frequency MHz (default 1700)")
    parser.add_argument("--demo",   action="store_true",
                        help="Force demo mode (no HackRF required)")
    args = parser.parse_args()

    DEMO_MODE = args.demo

    print("=" * 60)
    print("  WARFARE SURVIVAL SUITE — Spectrum Analyzer")
    print(f"  Range: {args.start} – {args.stop} MHz")
    print(f"  Mode:  {'DEMO' if DEMO_MODE else 'HackRF LIVE'}")
    print("=" * 60)

    sa = SpectrumAnalyzer(start_mhz=args.start, stop_mhz=args.stop)
    sa.run()
