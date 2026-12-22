import sys
import time
import numpy as np
import pyaudiowpatch as pyaudio
import serial
import serial.tools.list_ports

# --- Konfiguracja ---
BAUD_RATE = 115200
NUM_BANDS = 32
CHUNK     = 1024      # co ile probek odswiezamy (~21 ms przy 48 kHz -> ~47 FPS)
FFT_SIZE  = 8192      # dlugosc okna FFT (przy 48 kHz -> ~5.9 Hz/prazek, ostre basy)

F_MIN     = 40.0      # najnizsza czestotliwosc [Hz] (ponizej ~50 Hz FFT ma za mala rozdzielczosc)
F_MAX     = 4000.0   # najwyzsza czestotliwosc [Hz]

# Auto-gain (niezalezne od glosnosci w systemie) i wyrownanie basow wzgledem wysokich tonow
DYNAMIC_RANGE = 30.0  # ile dB rozpietosci mapujemy na slupki 0..8
SILENCE_DB    = -80.0 # ponizej tego poziomu traktujemy sygnal jako cisze
PEAK_DECAY    = 0.25  # jak szybko auto-gain dopasowuje sie przy sciszeniu [dB/ramke]
TILT_DB       = 15.0  # podbicie wyzszych pasm [dB], zeby basy nie dominowaly
MIN_BAR       = 1     # minimalna wysokosc slupka gdy gra dzwiek (linia bazowa; 0 = wylaczone)
SMOOTHING     = 0.25  # wygladzanie pikow z sasiadami (0.0 = wylaczone, 0.2-0.5 = coraz bardziej gladkie)

# Animacja slupkow (w pikselach na sekunde -> niezalezna od FPS)
SMOOTH_RISE   = 1     # 0 = natychmiastowy skok w gore, 1 = plynne szybkie wznoszenie
RISE_SPEED    = 65.0  # predkosc wznoszenia [px/s] (gdy SMOOTH_RISE = 1)
FALL_SPEED    = 12.0  # predkosc opadania [px/s]


def open_serial():
    """Otwiera port COM podany w argumencie albo wypisuje dostepne porty."""
    if "--dry-run" in sys.argv[1:]:
        print("Tryb --dry-run (bez Arduino, podglad w konsoli).")
        return None

    if len(sys.argv) < 2:
        ports = [f"{p.device} ({p.description})" for p in serial.tools.list_ports.comports()]
        print("Uzycie: python spectrum.py COM3   (albo: python spectrum.py --dry-run)")
        print("Dostepne porty:", ", ".join(ports) if ports else "brak")
        sys.exit(1)

    port = sys.argv[1]
    print(f"Laczenie z {port} ({BAUD_RATE} baud)...")
    ser = serial.Serial(port, BAUD_RATE, timeout=1)
    time.sleep(2.0)  # Arduino Uno resetuje sie po otwarciu portu
    return ser


def compute_bands(samples, freqs, edges, peak_db):
    """Liczy FFT i zamienia 32 pasma logarytmiczne na wysokosci 0..8."""
    # Usuniecie skladowej stalej (DC) i okno Hanna -> brak "rozlewania" sie piku na sasiednie pasma
    samples = samples - np.mean(samples)
    window = np.hanning(len(samples))
    fft = np.abs(np.fft.rfft(samples * window)) / (len(samples) / 4.0)

    dbs = []
    for i in range(NUM_BANDS):
        idx = np.where((freqs >= edges[i]) & (freqs < edges[i + 1]))[0]
        if len(idx) > 0:
            val = np.mean(fft[idx])
        else:
            # dla najnizszych pasm bierzemy najblizszy prazek FFT
            val = fft[np.argmin(np.abs(freqs - edges[i]))]

        # Lekkie podbicie wyzszych czestotliwosci, bo muzyka ma naturalnie mocniejszy bas
        tilt = (i / (NUM_BANDS - 1)) * TILT_DB
        dbs.append(20.0 * np.log10(val + 1e-9) + tilt)

    frame_max = max(dbs)
    if frame_max < SILENCE_DB:
        return [0.0] * NUM_BANDS, max(SILENCE_DB, peak_db - PEAK_DECAY)

    # Auto-gain: sufit podnosi sie od razu do glosniejszego dzwieku, a przy sciszeniu powoli opada
    peak_db = max(frame_max, peak_db - PEAK_DECAY)
    db_min = peak_db - DYNAMIC_RANGE

    vals = [
        max(float(MIN_BAR), min(8.0, (db - db_min) / DYNAMIC_RANGE * 8.0))
        for db in dbs
    ]

    if SMOOTHING > 0.0:
        smoothed = []
        for i in range(NUM_BANDS):
            left = vals[i - 1] if i > 0 else vals[i]
            right = vals[i + 1] if i < NUM_BANDS - 1 else vals[i]
            smoothed.append((1.0 - SMOOTHING) * vals[i] + SMOOTHING * 0.5 * (left + right))
        vals = smoothed

    return vals, peak_db


def animate_bars(display_vals, target_vals, dt):
    """Plynne wznoszenie i opadanie slupkow (w pikselach na sekunde)."""
    for i in range(NUM_BANDS):
        if target_vals[i] > display_vals[i]:
            if SMOOTH_RISE:
                display_vals[i] = min(target_vals[i], display_vals[i] + RISE_SPEED * dt)
            else:
                display_vals[i] = target_vals[i]
        else:
            display_vals[i] = max(target_vals[i], display_vals[i] - FALL_SPEED * dt)
    return [max(0, min(8, int(round(v)))) for v in display_vals]


def main():
    ser = open_serial()
    p = pyaudio.PyAudio()
    stream = None

    try:
        loopback = p.get_default_wasapi_loopback()
        channels = int(loopback["maxInputChannels"])
        rate = int(loopback["defaultSampleRate"])
        print(f"Zrodlo audio: {loopback['name']} ({rate} Hz, {channels} ch)")

        freqs = np.fft.rfftfreq(FFT_SIZE, d=1.0 / rate)
        edges = np.geomspace(F_MIN, min(F_MAX, rate * 0.45), NUM_BANDS + 1)

        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=loopback["index"],
            frames_per_buffer=CHUNK,
        )

        chars = " .:-=+*#@"
        buf = np.zeros(FFT_SIZE, dtype=np.float32)
        display_vals = [0.0] * NUM_BANDS
        dt = CHUNK / rate
        peak_db = SILENCE_DB
        print("Dziala. Ctrl+C aby zatrzymac.")

        while True:
            raw = stream.read(CHUNK, exception_on_overflow=False)
            samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            if channels > 1:
                samples = samples.reshape(-1, channels).mean(axis=1)

            # Przesuwany bufor: odswiezamy co CHUNK, ale FFT liczymy z dluzszego okna FFT_SIZE
            buf[:-CHUNK] = buf[CHUNK:]
            buf[-CHUNK:] = samples

            target_vals, peak_db = compute_bands(buf, freqs, edges, peak_db)
            heights = animate_bars(display_vals, target_vals, dt)
            line = "".join(str(h) for h in heights) + "\n"

            if ser is not None:
                ser.write(line.encode("ascii"))
            else:
                visual = "".join(chars[h] for h in heights)
                print(f"\r[{visual}] {line.strip()}", end="", flush=True)

    except KeyboardInterrupt:
        print("\nZatrzymywanie...")
    finally:
        if stream is not None:
            stream.stop_stream()
            stream.close()
        p.terminate()
        if ser is not None:
            ser.write(("0" * NUM_BANDS + "\n").encode("ascii"))
            ser.close()


if __name__ == "__main__":
    main()
