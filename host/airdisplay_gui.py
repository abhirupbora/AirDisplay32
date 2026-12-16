import json
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import mss

from airdisplay import AirDisplayStreamer, ESP32_IP, ESP32_PORT

CONFIG_PATH = Path(__file__).resolve().parent / "config.json"

QUALITY_PRESETS = {
    "Speed (-10)": -10,
    "Balanced (0)": 0,
    "Sharp (+10)": 10,
}

# Dark theme palette
BG_ROOT = "#0d1117"
BG_CARD = "#161b22"
BG_INPUT = "#0d1117"
BORDER = "#30363d"
TEXT_PRIMARY = "#f0f6fc"
TEXT_MUTED = "#8b949e"
ACCENT_BLUE = "#388bfd"
ACCENT_BLUE_HOVER = "#58a6ff"
ACCENT_RED = "#da3633"
ACCENT_RED_HOVER = "#f85149"
BADGE_IDLE = "#30363d"
BADGE_LIVE = "#238636"
BADGE_WARN = "#9e6a03"


def load_config():
    if CONFIG_PATH.exists():
        try:
            with CONFIG_PATH.open("r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}


def save_config(data):
    try:
        with CONFIG_PATH.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def detect_monitors():
    """Return list of (index, label) tuples for available displays."""
    options = []
    try:
        with mss.mss() as sct:
            for idx, mon in enumerate(sct.monitors):
                if idx == 0:
                    continue
                tag = " (Primary)" if idx == 1 else ""
                options.append((idx, f"Display {idx}: {mon['width']}x{mon['height']}{tag}"))
    except Exception:
        pass
    if not options:
        options.append((1, "Display 1 (Primary)"))
    return options


class AirDisplayGUI:
    """Lightweight Tkinter desktop launcher for AirDisplay32 v2.0.0."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("AirDisplay32 v2.0.0")
        self.root.configure(bg=BG_ROOT)
        self.root.resizable(False, False)

        self.streamer = None
        self.stream_thread = None
        self.is_streaming = False

        self.config = load_config()
        self.monitors = detect_monitors()

        self._setup_styles()
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Dark.TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_CARD,
            foreground=TEXT_PRIMARY,
            bordercolor=BORDER,
            arrowcolor=TEXT_PRIMARY,
            selectbackground=ACCENT_BLUE,
            selectforeground=TEXT_PRIMARY,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", BG_INPUT)],
            foreground=[("readonly", TEXT_PRIMARY)],
        )

    def _build_ui(self):
        outer = tk.Frame(self.root, bg=BG_ROOT, padx=22, pady=20)
        outer.pack(fill="both", expand=True)

        # Header
        header = tk.Frame(outer, bg=BG_ROOT)
        header.pack(fill="x", pady=(0, 14))

        title_col = tk.Frame(header, bg=BG_ROOT)
        title_col.pack(side="left")

        tk.Label(
            title_col,
            text="AirDisplay32",
            font=("Helvetica", 20, "bold"),
            fg=ACCENT_BLUE_HOVER,
            bg=BG_ROOT,
        ).pack(anchor="w")

        tk.Label(
            title_col,
            text="by Abhirup Bora • OlintoStudios",
            font=("Helvetica", 10),
            fg=TEXT_MUTED,
            bg=BG_ROOT,
        ).pack(anchor="w", pady=(2, 0))

        self.badge_label = tk.Label(
            header,
            text="IDLE",
            font=("Helvetica", 9, "bold"),
            fg=TEXT_PRIMARY,
            bg=BADGE_IDLE,
            padx=10,
            pady=4,
        )
        self.badge_label.pack(side="right", anchor="n", pady=4)

        # Settings card
        card = tk.Frame(
            outer,
            bg=BG_CARD,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=16,
            pady=14,
        )
        card.pack(fill="x")

        # IP / Hostname
        tk.Label(
            card,
            text="ESP32 IP / Hostname",
            font=("Helvetica", 10, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(anchor="w")

        self.host_var = tk.StringVar(value=self.config.get("host", ESP32_IP))
        self.host_entry = tk.Entry(
            card,
            textvariable=self.host_var,
            font=("Courier", 12),
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
            width=32,
        )
        self.host_entry.pack(fill="x", pady=(4, 12), ipady=5)

        # Monitor selector
        tk.Label(
            card,
            text="Monitor",
            font=("Helvetica", 10, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(anchor="w")

        monitor_labels = [label for _, label in self.monitors]
        saved_mon = self.config.get("monitor_index", 1)
        default_mon_label = next(
            (label for idx, label in self.monitors if idx == saved_mon),
            monitor_labels[0],
        )
        self.monitor_var = tk.StringVar(value=default_mon_label)
        self.monitor_combo = ttk.Combobox(
            card,
            textvariable=self.monitor_var,
            values=monitor_labels,
            state="readonly",
            style="Dark.TCombobox",
            font=("Helvetica", 11),
        )
        self.monitor_combo.pack(fill="x", pady=(4, 12))

        # Quality preset selector
        tk.Label(
            card,
            text="Quality Preset",
            font=("Helvetica", 10, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(anchor="w")

        preset_names = list(QUALITY_PRESETS.keys())
        saved_preset = self.config.get("quality_preset", "Balanced (0)")
        if saved_preset not in QUALITY_PRESETS:
            saved_preset = "Balanced (0)"
        self.quality_var = tk.StringVar(value=saved_preset)
        self.quality_combo = ttk.Combobox(
            card,
            textvariable=self.quality_var,
            values=preset_names,
            state="readonly",
            style="Dark.TCombobox",
            font=("Helvetica", 11),
        )
        self.quality_combo.pack(fill="x", pady=(4, 4))

        # Start / Stop button
        self.toggle_btn = tk.Button(
            outer,
            text="Start Streaming",
            font=("Helvetica", 12, "bold"),
            fg=TEXT_PRIMARY,
            bg=ACCENT_BLUE,
            activebackground=ACCENT_BLUE_HOVER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            cursor="hand2",
            command=self._toggle_streaming,
            pady=10,
        )
        self.toggle_btn.pack(fill="x", pady=(14, 12))

        # Telemetry card
        stats_card = tk.Frame(
            outer,
            bg=BG_CARD,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        stats_card.pack(fill="x")

        self.status_var = tk.StringVar(value="Ready. Enter ESP32 IP or use airdisplay32.local.")
        tk.Label(
            stats_card,
            textvariable=self.status_var,
            font=("Helvetica", 10),
            fg=TEXT_MUTED,
            bg=BG_CARD,
            wraplength=330,
            justify="left",
        ).pack(anchor="w", pady=(0, 8))

        grid = tk.Frame(stats_card, bg=BG_CARD)
        grid.pack(fill="x")
        for col in range(4):
            grid.columnconfigure(col, weight=1)

        self.fps_val = self._make_stat(grid, 0, "FPS", "--")
        self.kb_val = self._make_stat(grid, 1, "AVG KB", "--")
        self.q_val = self._make_stat(grid, 2, "QUALITY", "--")
        self.reg_val = self._make_stat(grid, 3, "REGION", "--")

    def _make_stat(self, parent, col, label, initial):
        cell = tk.Frame(parent, bg=BG_CARD)
        cell.grid(row=0, column=col, sticky="ew")
        tk.Label(
            cell,
            text=label,
            font=("Helvetica", 8, "bold"),
            fg=TEXT_MUTED,
            bg=BG_CARD,
        ).pack()
        val_var = tk.StringVar(value=initial)
        tk.Label(
            cell,
            textvariable=val_var,
            font=("Courier", 11, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(pady=(2, 0))
        return val_var

    def _selected_monitor_index(self):
        selected = self.monitor_var.get()
        for idx, label in self.monitors:
            if label == selected:
                return idx
        return 1

    def _toggle_streaming(self):
        if self.is_streaming:
            self._stop_streaming()
        else:
            self._start_streaming()

    def _start_streaming(self):
        host = self.host_var.get().strip() or ESP32_IP
        mon_idx = self._selected_monitor_index()
        preset_name = self.quality_var.get()
        q_offset = QUALITY_PRESETS.get(preset_name, 0)

        save_config(
            {
                "host": host,
                "monitor_index": mon_idx,
                "quality_preset": preset_name,
            }
        )

        self.is_streaming = True
        self._set_controls_enabled(False)
        self.toggle_btn.configure(
            text="Stop Streaming",
            bg=ACCENT_RED,
            activebackground=ACCENT_RED_HOVER,
        )
        self._set_badge("CONNECTING", BADGE_WARN)

        self.streamer = AirDisplayStreamer(
            host=host,
            port=ESP32_PORT,
            monitor_index=mon_idx,
            quality_offset=q_offset,
            on_status=lambda msg: self.root.after(0, self._handle_status, msg),
            on_stats=lambda fps, kb, q, reg: self.root.after(0, self._handle_stats, fps, kb, q, reg),
        )
        self.stream_thread = threading.Thread(target=self._run_streamer, daemon=True)
        self.stream_thread.start()

    def _run_streamer(self):
        try:
            self.streamer.run()
        finally:
            self.root.after(0, self._on_streamer_stopped)

    def _stop_streaming(self):
        if self.streamer:
            self.status_var.set("Stopping stream...")
            self.streamer.stop()

    def _on_streamer_stopped(self):
        self.is_streaming = False
        self.streamer = None
        self._set_controls_enabled(True)
        self.toggle_btn.configure(
            text="Start Streaming",
            bg=ACCENT_BLUE,
            activebackground=ACCENT_BLUE_HOVER,
        )
        self._set_badge("IDLE", BADGE_IDLE)
        self.fps_val.set("--")
        self.kb_val.set("--")
        self.q_val.set("--")
        self.reg_val.set("--")
        self.status_var.set("Stream stopped.")

    def _set_controls_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        combo_state = "readonly" if enabled else "disabled"
        self.host_entry.configure(state=state)
        self.monitor_combo.configure(state=combo_state)
        self.quality_combo.configure(state=combo_state)

    def _set_badge(self, text, color):
        self.badge_label.configure(text=text, bg=color)

    def _handle_status(self, msg: str):
        clean = msg.strip()
        if not clean:
            return
        self.status_var.set(clean)
        if clean.startswith("Connected!"):
            self._set_badge("LIVE", BADGE_LIVE)
        elif "Connection lost" in clean or "Connecting" in clean:
            self._set_badge("CONNECTING", BADGE_WARN)

    def _handle_stats(self, fps: float, avg_kb: float, q: int, region_str: str):
        self._set_badge("LIVE", BADGE_LIVE)
        self.fps_val.set(f"{fps:.1f}")
        self.kb_val.set(f"{avg_kb:.1f}")
        self.q_val.set(str(q))
        self.reg_val.set(region_str)

    def _on_close(self):
        if self.streamer:
            self.streamer.stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    AirDisplayGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
