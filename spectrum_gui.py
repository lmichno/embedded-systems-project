import threading
import time
import tkinter as tk
from tkinter import ttk

import numpy as np
import pyaudiowpatch as pyaudio
import serial
import serial.tools.list_ports

import spectrum

# --- Paleta kolorow (ciemny motyw audio) ---
BG       = "#13161b"
CARD     = "#1c2028"
CARD_BD  = "#2a303c"
TEXT     = "#f0f4f8"
MUTED    = "#8b95a5"
ACCENT   = "#ff4757"
GREEN    = "#2ed573"
LED_OFF  = "#241718"
LED_ON   = "#ff3b30"

# Domyslne wartosci zapamietane na start (do przycisku Reset)
DEFAULTS = {
    "F_MIN": spectrum.F_MIN,
    "F_MAX": spectrum.F_MAX,
    "DYNAMIC_RANGE": spectrum.DYNAMIC_RANGE,
    "SILENCE_DB": spectrum.SILENCE_DB,
    "PEAK_DECAY": spectrum.PEAK_DECAY,
    "TILT_DB": spectrum.TILT_DB,
    "SMOOTHING": spectrum.SMOOTHING,
    "RISE_SPEED": spectrum.RISE_SPEED,
    "FALL_SPEED": spectrum.FALL_SPEED,
    "MIN_BAR": spectrum.MIN_BAR,
    "SMOOTH_RISE": spectrum.SMOOTH_RISE,
    "FFT_SIZE": spectrum.FFT_SIZE,
    "CHUNK": spectrum.CHUNK,
}

# Sekcje suwakow: (zmienna, przyjazna_nazwa, jednostka, min, max, krok, opis)
SECTIONS = [
    ("Pasmo dźwięku", [
        ("F_MIN",   "Dolna granica",           "Hz", 20.0,   500.0,   5.0,   "Najniższa wyświetlana częstotliwość"),
        ("F_MAX",   "Górna granica",           "Hz", 1000.0, 16000.0, 100.0, "Najwyższa wyświetlana częstotliwość"),
        ("TILT_DB", "Podbicie wysokich tonów", "dB", -10.0,  30.0,    0.5,   "Równoważy mocne basy względem sopranu"),
    ]),
    ("Czułość i głośność", [
        ("DYNAMIC_RANGE", "Zakres dynamiki",       "dB", 10.0,   60.0,  1.0,  "Kontrast między cichym a głośnym dźwiękiem"),
        ("SILENCE_DB",    "Próg ciszy",            "dB", -100.0, -40.0, 1.0,  "Poniżej tego poziomu matryca gaśnie"),
        ("PEAK_DECAY",    "Reakcja na ściszanie",  "dB", 0.0,    2.0,   0.05, "Jak szybko poziom dopasowuje się po ściszeniu"),
    ]),
    ("Wygląd i animacja", [
        ("SMOOTHING",  "Wygładzanie kształtu", "%",    0.0, 0.8,   0.05, "Łagodzi ostre skoki między sąsiednimi słupkami"),
        ("RISE_SPEED", "Szybkość wznoszenia",  "px/s", 5.0, 150.0, 5.0,  "Tempo podnoszenia słupków w górę"),
        ("FALL_SPEED", "Szybkość opadania",    "px/s", 2.0, 50.0,  1.0,  "Tempo opadania słupków w dół"),
    ]),
]

FFT_LABELS = {
    "Niska (2048)": 2048,
    "Średnia (4096)": 4096,
    "Wysoka (8192)": 8192,
}

FPS_LABELS = {
    "12 FPS (wolno)":    4096,
    "23 FPS (standard)": 2048,
    "47 FPS (płynnie)":  1024,
    "62 FPS (szybko)":   768,
}


def format_value(val, unit):
    if unit == "%":
        return f"{int(round(val * 100))}%"
    if unit == "Hz":
        return f"{int(round(val))} Hz"
    return f"{val:g} {unit}"


class SpectrumGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Analizator Widma Audio")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        self.running = True
        self.ser = None
        self.ser_lock = threading.Lock()
        self.latest_heights = [0] * spectrum.NUM_BANDS
        self.vars = {}
        self.val_labels = {}
        self.units = {}

        self._setup_style()
        self._build_ui()
        self._refresh_ports()

        self.audio_thread = threading.Thread(target=self._audio_loop, daemon=True)
        self.audio_thread.start()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._update_preview()

    def _setup_style(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 13, "bold"))
        style.configure("Status.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("CardTitle.TLabel", background=CARD, foreground=TEXT, font=("Segoe UI", 10, "bold"))
        style.configure("CardText.TLabel", background=CARD, foreground=TEXT, font=("Segoe UI", 9))
        style.configure("CardHint.TLabel", background=CARD, foreground=MUTED, font=("Segoe UI", 8))
        style.configure("CardVal.TLabel", background=CARD, foreground=ACCENT, font=("Segoe UI", 9, "bold"))

        style.configure(
            "TButton", background="#272c36", foreground=TEXT,
            borderwidth=0, focusthickness=0, padding=(12, 6), font=("Segoe UI", 9)
        )
        style.map("TButton", background=[("active", "#343b48")])

        style.configure(
            "Accent.TButton", background=ACCENT, foreground="#ffffff",
            borderwidth=0, focusthickness=0, padding=(14, 6), font=("Segoe UI", 9, "bold")
        )
        style.map("Accent.TButton", background=[("active", "#ff6170")])

        style.configure(
            "Card.TCheckbutton", background=CARD, foreground=TEXT,
            font=("Segoe UI", 9), indicatorcolor="#2a303c", indicatorrelief="flat"
        )
        style.map(
            "Card.TCheckbutton",
            background=[("active", CARD)],
            indicatorcolor=[("selected", ACCENT)],
        )

        style.configure(
            "Horizontal.TScale", background=CARD, troughcolor="#2a303c",
            sliderthickness=14, borderwidth=0
        )
        style.map("Horizontal.TScale", background=[("active", CARD)])

        style.configure(
            "TCombobox", fieldbackground="#272c36", background="#272c36",
            foreground=TEXT, arrowcolor=TEXT, borderwidth=0, padding=4
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", "#272c36")],
            foreground=[("readonly", TEXT)],
            selectbackground=[("readonly", "#272c36")],
            selectforeground=[("readonly", TEXT)],
        )

    def _make_card(self, parent, title):
        outer = tk.Frame(parent, bg=CARD_BD, padx=1, pady=1)
        inner = ttk.Frame(outer, style="Card.TFrame", padding=(14, 10))
        inner.pack(fill="both", expand=True)
        ttk.Label(inner, text=title, style="CardTitle.TLabel").pack(anchor="w", pady=(0, 8))
        return outer, inner

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=16)
        main.pack(fill="both", expand=True)

        # --- Naglowek i polaczenie z Arduino ---
        header = ttk.Frame(main)
        header.pack(fill="x", pady=(0, 12))

        left_hdr = ttk.Frame(header)
        left_hdr.pack(side="left")
        ttk.Label(left_hdr, text="Analizator Widma Audio", style="Title.TLabel").pack(anchor="w")

        status_row = ttk.Frame(left_hdr)
        status_row.pack(anchor="w", pady=(2, 0))
        self.status_dot = tk.Label(status_row, text="●", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.status_dot.pack(side="left", padx=(0, 4))
        self.status_label = ttk.Label(status_row, text="Podgląd bez Arduino", style="Status.TLabel")
        self.status_label.pack(side="left")

        right_hdr = ttk.Frame(header)
        right_hdr.pack(side="right", anchor="center")
        self.port_var = tk.StringVar(value="(bez Arduino)")
        self.port_combo = ttk.Combobox(right_hdr, textvariable=self.port_var, width=24, state="readonly")
        self.port_combo.pack(side="left", padx=(0, 6))
        ttk.Button(right_hdr, text="Odśwież", command=self._refresh_ports).pack(side="left", padx=(0, 6))
        self.connect_btn = ttk.Button(right_hdr, text="Połącz", style="Accent.TButton", command=self._toggle_serial)
        self.connect_btn.pack(side="left")

        # --- Podglad matrycy LED 32x8 ---
        bezel = tk.Frame(main, bg=CARD_BD, padx=1, pady=1)
        bezel.pack(fill="x", pady=(0, 14))
        bezel_in = tk.Frame(bezel, bg="#0b0d11", padx=12, pady=12)
        bezel_in.pack(fill="x")

        self.cell = 18
        w = spectrum.NUM_BANDS * self.cell + 6
        h = 8 * self.cell + 4
        self.canvas = tk.Canvas(bezel_in, width=w, height=h, bg="#0b0d11", highlightthickness=0)
        self.canvas.pack()

        # Subtelne linie miedzy 4 modulami 8x8
        for mod in range(1, 4):
            mx = 3 + mod * 8 * self.cell
            self.canvas.create_line(mx, 2, mx, h - 2, fill="#1d222b", width=1)

        self.leds = []
        for x in range(spectrum.NUM_BANDS):
            col = []
            for y in range(8):
                cx = 3 + x * self.cell
                cy = 2 + (7 - y) * self.cell
                item = self.canvas.create_oval(
                    cx + 3, cy + 3, cx + self.cell - 3, cy + self.cell - 3,
                    fill=LED_OFF, outline=""
                )
                col.append(item)
            self.leds.append(col)

        # --- Dwie kolumny kart z ustawieniami ---
        cols = ttk.Frame(main)
        cols.pack(fill="both", expand=True)
        left_col = ttk.Frame(cols)
        left_col.pack(side="left", fill="both", expand=True, padx=(0, 7))
        right_col = ttk.Frame(cols)
        right_col.pack(side="left", fill="both", expand=True, padx=(7, 0))

        # Lewa kolumna: Pasmo dzwieku + Czulosc i glosnosc
        self._build_slider_card(left_col, *SECTIONS[0]).pack(fill="x", pady=(0, 12))
        self._build_slider_card(left_col, *SECTIONS[1]).pack(fill="x")

        # Prawa kolumna: Wyglad i animacja + Opcje dodatkowe
        self._build_slider_card(right_col, *SECTIONS[2]).pack(fill="x", pady=(0, 12))

        opts_outer, opts_in = self._make_card(right_col, "Opcje dodatkowe")
        opts_outer.pack(fill="x")

        min_bar_var = tk.IntVar(value=int(spectrum.MIN_BAR))
        self.vars["MIN_BAR"] = min_bar_var
        ttk.Checkbutton(
            opts_in, text="Dolna linia bazowa (min. 1 dioda gdy gra)",
            style="Card.TCheckbutton", variable=min_bar_var,
            command=lambda: setattr(spectrum, "MIN_BAR", min_bar_var.get())
        ).pack(anchor="w", pady=(0, 6))

        rise_var = tk.IntVar(value=int(spectrum.SMOOTH_RISE))
        self.vars["SMOOTH_RISE"] = rise_var
        ttk.Checkbutton(
            opts_in, text="Płynne wznoszenie słupków",
            style="Card.TCheckbutton", variable=rise_var,
            command=lambda: setattr(spectrum, "SMOOTH_RISE", rise_var.get())
        ).pack(anchor="w", pady=(0, 10))

        fft_row = ttk.Frame(opts_in, style="Card.TFrame")
        fft_row.pack(fill="x")
        ttk.Label(fft_row, text="Dokładność basów (FFT):", style="CardText.TLabel").pack(side="left")

        current_fft_label = next(
            (lbl for lbl, val in FFT_LABELS.items() if val == int(spectrum.FFT_SIZE)),
            "Wysoka (8192)",
        )
        self.fft_var = tk.StringVar(value=current_fft_label)
        fft_combo = ttk.Combobox(
            fft_row, textvariable=self.fft_var, values=list(FFT_LABELS.keys()),
            width=15, state="readonly"
        )
        fft_combo.pack(side="right")
        fft_combo.bind(
            "<<ComboboxSelected>>",
            lambda _e: setattr(spectrum, "FFT_SIZE", FFT_LABELS[self.fft_var.get()])
        )
        ttk.Label(
            opts_in, text="Wyższa wartość daje ostrzejsze basy kosztem minimalnego opóźnienia",
            style="CardHint.TLabel"
        ).pack(anchor="w", pady=(4, 10))

        fps_row = ttk.Frame(opts_in, style="Card.TFrame")
        fps_row.pack(fill="x")
        ttk.Label(fps_row, text="Odświeżanie (FPS):", style="CardText.TLabel").pack(side="left")

        current_fps_label = next(
            (lbl for lbl, val in FPS_LABELS.items() if val == int(spectrum.CHUNK)),
            "47 FPS (płynnie)",
        )
        self.fps_var = tk.StringVar(value=current_fps_label)
        fps_combo = ttk.Combobox(
            fps_row, textvariable=self.fps_var, values=list(FPS_LABELS.keys()),
            width=15, state="readonly"
        )
        fps_combo.pack(side="right")
        fps_combo.bind(
            "<<ComboboxSelected>>",
            lambda _e: setattr(spectrum, "CHUNK", FPS_LABELS[self.fps_var.get()])
        )
        ttk.Label(
            opts_in, text="Liczba klatek wysyłanych na sekundę do matrycy",
            style="CardHint.TLabel"
        ).pack(anchor="w", pady=(4, 0))

        # --- Dolny pasek przyciskow ---
        footer = ttk.Frame(main)
        footer.pack(fill="x", pady=(14, 0))
        ttk.Button(footer, text="Przywróć domyślne", command=self._reset_defaults).pack(side="left")
        ttk.Button(footer, text="Kopiuj ustawienia do schowka", command=self._copy_settings).pack(side="right")

    def _build_slider_card(self, parent, title, items):
        outer, inner = self._make_card(parent, title)

        for idx, (name, label, unit, lo, hi, step, hint) in enumerate(items):
            val = float(getattr(spectrum, name))
            var = tk.DoubleVar(value=val)
            self.vars[name] = var
            self.units[name] = unit

            row_top = ttk.Frame(inner, style="Card.TFrame")
            row_top.pack(fill="x", pady=(0 if idx == 0 else 8, 0))
            ttk.Label(row_top, text=label, style="CardText.TLabel").pack(side="left")
            val_lbl = ttk.Label(row_top, text=format_value(val, unit), style="CardVal.TLabel")
            val_lbl.pack(side="right")
            self.val_labels[name] = val_lbl

            def on_change(v, n=name, lbl=val_lbl, st=step, u=unit):
                v_num = round(round(float(v) / st) * st, 4)
                setattr(spectrum, n, v_num)
                lbl.config(text=format_value(v_num, u))

            scale = ttk.Scale(
                inner, from_=lo, to=hi, variable=var,
                orient="horizontal", length=250, command=on_change
            )
            scale.pack(fill="x", pady=(2, 0))
            ttk.Label(inner, text=hint, style="CardHint.TLabel").pack(anchor="w")

        return outer

    def _set_status(self, text, color=MUTED):
        self.status_label.config(text=text)
        self.status_dot.config(fg=color)

    def _refresh_ports(self):
        ports = [f"{p.device} - {p.description}" for p in serial.tools.list_ports.comports()]
        values = ["(bez Arduino)"] + ports
        self.port_combo["values"] = values
        if self.port_var.get() not in values:
            self.port_var.set(values[0])

    def _toggle_serial(self):
        with self.ser_lock:
            if self.ser is not None:
                try:
                    self.ser.write(("0" * spectrum.NUM_BANDS + "\n").encode("ascii"))
                    self.ser.close()
                except serial.SerialException:
                    pass
                self.ser = None
                self.connect_btn.config(text="Połącz")
                self._set_status("Rozłączono (podgląd na ekranie)", MUTED)
                return

        selected = self.port_var.get()
        if selected == "(bez Arduino)":
            self._set_status("Wybierz port COM z listy", ACCENT)
            return

        port = selected.split(" - ")[0]
        self._set_status(f"Łączenie z {port}...", "#ffa502")
        self.root.update_idletasks()

        try:
            s = serial.Serial(port, spectrum.BAUD_RATE, timeout=1)
            time.sleep(2.0)  # reset Arduino Uno po otwarciu portu
            with self.ser_lock:
                self.ser = s
            self.connect_btn.config(text="Rozłącz")
            self._set_status(f"Połączono z {port}", GREEN)
        except Exception as e:
            self._set_status(f"Błąd połączenia: {e}", ACCENT)

    def _reset_defaults(self):
        for name, val in DEFAULTS.items():
            setattr(spectrum, name, val)
            if name in self.vars:
                self.vars[name].set(val)
            if name in self.val_labels:
                self.val_labels[name].config(text=format_value(val, self.units[name]))
        for lbl, val in FFT_LABELS.items():
            if val == DEFAULTS["FFT_SIZE"]:
                self.fft_var.set(lbl)
        for lbl, val in FPS_LABELS.items():
            if val == DEFAULTS["CHUNK"]:
                self.fps_var.set(lbl)
        self._set_status("Przywrócono ustawienia domyślne", MUTED)

    def _copy_settings(self):
        lines = [f"{name:14s} = {getattr(spectrum, name)}" for name in DEFAULTS]
        text = "\n".join(lines)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        print("\n--- Aktualne ustawienia (skopiowano do schowka) ---\n" + text)
        self._set_status("Skopiowano ustawienia do schowka!", GREEN)

    def _audio_loop(self):
        p = pyaudio.PyAudio()
        stream = None
        try:
            loopback = p.get_default_wasapi_loopback()
            channels = int(loopback["maxInputChannels"])
            rate = int(loopback["defaultSampleRate"])

            chunk = int(spectrum.CHUNK)
            stream = p.open(
                format=pyaudio.paInt16,
                channels=channels,
                rate=rate,
                input=True,
                input_device_index=loopback["index"],
                frames_per_buffer=chunk,
            )

            fft_size = int(spectrum.FFT_SIZE)
            buf = np.zeros(fft_size, dtype=np.float32)
            freqs = np.fft.rfftfreq(fft_size, d=1.0 / rate)
            display_vals = [0.0] * spectrum.NUM_BANDS
            dt = chunk / rate
            peak_db = spectrum.SILENCE_DB

            while self.running:
                # Obsluga zmiany odswiezania (CHUNK) na zywo
                if int(spectrum.CHUNK) != chunk:
                    chunk = int(spectrum.CHUNK)
                    dt = chunk / rate
                    stream.stop_stream()
                    stream.close()
                    stream = p.open(
                        format=pyaudio.paInt16,
                        channels=channels,
                        rate=rate,
                        input=True,
                        input_device_index=loopback["index"],
                        frames_per_buffer=chunk,
                    )

                raw = stream.read(chunk, exception_on_overflow=False)
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                if channels > 1:
                    samples = samples.reshape(-1, channels).mean(axis=1)

                # Obsluga zmiany FFT_SIZE na zywo
                if int(spectrum.FFT_SIZE) != fft_size:
                    fft_size = int(spectrum.FFT_SIZE)
                    buf = np.zeros(fft_size, dtype=np.float32)
                    freqs = np.fft.rfftfreq(fft_size, d=1.0 / rate)

                if chunk >= fft_size:
                    buf[:] = samples[-fft_size:]
                else:
                    buf[:-chunk] = buf[chunk:]
                    buf[-chunk:] = samples

                f_max = min(spectrum.F_MAX, rate * 0.45)
                f_min = min(spectrum.F_MIN, f_max - 50.0)
                edges = np.geomspace(f_min, f_max, spectrum.NUM_BANDS + 1)

                target_vals, peak_db = spectrum.compute_bands(buf, freqs, edges, peak_db)
                heights = spectrum.animate_bars(display_vals, target_vals, dt)
                self.latest_heights = heights

                with self.ser_lock:
                    if self.ser is not None:
                        try:
                            line = "".join(str(h) for h in heights) + "\n"
                            self.ser.write(line.encode("ascii"))
                        except serial.SerialException:
                            pass
        finally:
            if stream is not None:
                stream.stop_stream()
                stream.close()
            p.terminate()

    def _update_preview(self):
        if not self.running:
            return
        heights = self.latest_heights
        for x in range(spectrum.NUM_BANDS):
            h = heights[x]
            for y in range(8):
                color = LED_ON if y < h else LED_OFF
                self.canvas.itemconfig(self.leds[x][y], fill=color)
        self.root.after(25, self._update_preview)

    def _on_close(self):
        self.running = False
        with self.ser_lock:
            if self.ser is not None:
                try:
                    self.ser.write(("0" * spectrum.NUM_BANDS + "\n").encode("ascii"))
                    self.ser.close()
                except serial.SerialException:
                    pass
                self.ser = None
        self.root.destroy()


def main():
    root = tk.Tk()
    SpectrumGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
