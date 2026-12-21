import sys
import time
import numpy as np
import pyaudiowpatch as pyaudio
import serial
import serial.tools.list_ports

# --- Konfiguracja ---
BAUD_RATE = 115200
NUM_BANDS = 32
CHUNK     = 2048      # rozmiar probki (~42 ms przy 48 kHz -> ~23 FPS)

F_MIN     = 60.0      # najnizsza czestotliwosc [Hz]
F_MAX     = 16000.0   # najwyzsza czestotliwosc [Hz]

# Zakres glosnosci w dB mapowany na slupki 0..8 (latwo dostroic na zajeciach)
DB_MIN    = -55.0
DB_MAX    = -15.0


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


def compute_bands(samples, freqs, edges):
    """Liczy FFT i zamienia 32 pasma logarytmiczne na wysokosci 0..8."""
    fft = np.abs(np.fft.rfft(samples)) / (len(samples) / 2.0)

    heights = []
    for i in range(NUM_BANDS):
        idx = np.where((freqs >= edges[i]) & (freqs < edges[i + 1]))[0]
        if len(idx) > 0:
            val = np.mean(fft[idx])
        else:
            # dla najnizszych pasm bierzemy najblizszy prazek FFT
            val = fft[np.argmin(np.abs(freqs - edges[i]))]

        db = 20.0 * np.log10(val + 1e-9)
        level = int(round((db - DB_MIN) / (DB_MAX - DB_MIN) * 8))
        heights.append(max(0, min(8, level)))

    return heights


def main():
    ser = open_serial()
    p = pyaudio.PyAudio()
    stream = None

    try:
        loopback = p.get_default_wasapi_loopback()
        channels = int(loopback["maxInputChannels"])
        rate = int(loopback["defaultSampleRate"])
        print(f"Zrodlo audio: {loopback['name']} ({rate} Hz, {channels} ch)")

        freqs = np.fft.rfftfreq(CHUNK, d=1.0 / rate)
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
        print("Dziala. Ctrl+C aby zatrzymac.")

        while True:
            raw = stream.read(CHUNK, exception_on_overflow=False)
            samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            if channels > 1:
                samples = samples.reshape(-1, channels).mean(axis=1)

            heights = compute_bands(samples, freqs, edges)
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
