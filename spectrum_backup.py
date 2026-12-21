import sys
import time
import threading

import numpy as np
import pyaudiowpatch as pyaudio
import serial
import serial.tools.list_ports

# --- Konfiguracja ---
BAUD_RATE        = 115200
NUM_BANDS        = 32
FFT_SIZE         = 4096    # przy 48 kHz -> rozdzielczość ~11.7 Hz/bin
CHUNK_SIZE       = 1024    # ~21 ms na callback przy 48 kHz
FRAME_INTERVAL   = 0.030   # 30 ms (~33 FPS)

F_MIN            = 60.0    # dolna granica analizy [Hz]
F_MAX            = 16000.0 # górna granica analizy [Hz]

DYNAMIC_RANGE_DB = 36.0    # ile dB pokrywa skala 0..8
MIN_CEIL_DB      = -32.0   # podłoga dla auto-gain (żeby cisza nie pompowała szumu)
CEIL_DECAY_DB    = 0.15    # szybkość opadania sufitu [dB / ramkę]
SILENCE_TIMEOUT  = 0.15    # po tylu sekundach bez callbacka z WASAPI -> cisza

DEBUG_PRINT      = False   # True, żeby wypisywać wysyłane linijki w konsoli


def find_serial_port() -> str:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        return args[0]

    ports = list(serial.tools.list_ports.comports())
    if not ports:
        raise RuntimeError("Nie wykryto żadnych portów COM.")

    keywords = ("arduino", "ch340", "cp210", "usb serial", "usb-serial")
    for port in ports:
        desc = (port.description or "").lower()
        if any(kw in desc for kw in keywords):
            return port.device

    if len(ports) == 1:
        return ports[0].device

    available = ", ".join(f"{p.device} ({p.description})" for p in ports)
    raise RuntimeError(
        f"Podaj port ręcznie jako argument (np. python spectrum.py COM3). Dostępne: {available}"
    )


def find_loopback_device(p: pyaudio.PyAudio) -> dict:
    wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    default_out = p.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
    if default_out.get("isLoopbackDevice", False):
        return default_out

    for loopback in p.get_loopback_device_info_generator():
        if default_out["name"] in loopback["name"]:
            return loopback

    raise RuntimeError("Nie znaleziono urządzenia WASAPI loopback dla domyślnego wyjścia audio.")

def build_log_bands(sample_rate: int):
    f_max = min(F_MAX, sample_rate * 0.45)
    edges = np.geomspace(F_MIN, f_max, NUM_BANDS + 1)
    freqs = np.fft.rfftfreq(FFT_SIZE, d=1.0 / sample_rate)

    bands = []
    for i in range(NUM_BANDS):
        idx = np.where((freqs >= edges[i]) & (freqs < edges[i + 1]))[0]
        center = 0.5 * (edges[i] + edges[i + 1])
        bands.append((idx, center))
    return freqs, bands


def main():
    dry_run = "--dry-run" in sys.argv[1:]
    if dry_run:
        ser = None
        print("Tryb --dry-run (bez portu COM).")
    else:
        port = find_serial_port()
        print(f"Łączenie z Arduino na {port} ({BAUD_RATE} baud)...")
        ser = serial.Serial(port, BAUD_RATE, timeout=1, write_timeout=1)
        # Otwarcie portu COM resetuje ATmega328P (linia DTR) -> czekamy na bootloader
        time.sleep(2.0)

    p = pyaudio.PyAudio()
    stream = None

    try:
        loopback = find_loopback_device(p)
        channels = max(1, int(loopback["maxInputChannels"]))
        sample_rate = int(loopback["defaultSampleRate"])
        print(f"Źródło audio: {loopback['name']} ({sample_rate} Hz, {channels} ch)")

        freqs, band_bins = build_log_bands(sample_rate)
        window = np.hanning(FFT_SIZE).astype(np.float32)
        # Lekka kompensacja nachylenia widma muzyki (~3 dB/oktawę),
        # żeby basy nie siedziały stale na 8, a wysokie tony na 0–1
        tilt_db = np.linspace(-3.0, 12.0, NUM_BANDS, dtype=np.float32)

        ring_buf = np.zeros(FFT_SIZE, dtype=np.float32)
        buf_lock = threading.Lock()
        last_audio_ts = 0.0

        def audio_callback(in_data, frame_count, time_info, status):
            nonlocal last_audio_ts
            if frame_count == 0 or not in_data:
                return (None, pyaudio.paContinue)

            samples = np.frombuffer(in_data, dtype=np.int16).astype(np.float32) / 32768.0
            if channels > 1:
                samples = samples.reshape(-1, channels).mean(axis=1)

            n = samples.shape[0]
            if n == 0:
                return (None, pyaudio.paContinue)

            with buf_lock:
                if n >= FFT_SIZE:
                    ring_buf[:] = samples[-FFT_SIZE:]
                else:
                    ring_buf[:-n] = ring_buf[n:]
                    ring_buf[-n:] = samples
                last_audio_ts = time.monotonic()

            return (None, pyaudio.paContinue)

        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=sample_rate,
            frames_per_buffer=CHUNK_SIZE,
            input=True,
            input_device_index=loopback["index"],
            stream_callback=audio_callback,
        )
        stream.start_stream()
        print("Działa. Ctrl+C aby zatrzymać.")

        smooth = np.zeros(NUM_BANDS, dtype=np.float32)
        gain_ceil = MIN_CEIL_DB
        next_frame = time.monotonic()
        chars = " .:-=+*#@"

        while True:
            with buf_lock:
                is_silent = (time.monotonic() - last_audio_ts) > SILENCE_TIMEOUT
                samples = np.zeros(FFT_SIZE, dtype=np.float32) if is_silent else ring_buf.copy()

            # FFT i normalizacja amplitudy okna Hanna
            mag = np.abs(np.fft.rfft(samples * window)) * (4.0 / FFT_SIZE)

            # Agregacja na 32 pasma logarytmiczne (RMS w paśmie; interpolacja dla najniższych)
            bands = np.empty(NUM_BANDS, dtype=np.float32)
            for i, (idx, center) in enumerate(band_bins):
                if idx.size > 0:
                    bands[i] = np.sqrt(np.mean(mag[idx] ** 2))
                else:
                    bands[i] = np.interp(center, freqs, mag)

            bands_db = 20.0 * np.log10(np.maximum(bands, 1e-9)) + tilt_db

            # Auto-gain z dolnym limitem sufitu
            frame_max = float(np.max(bands_db))
            gain_ceil = max(frame_max, gain_ceil - CEIL_DECAY_DB, MIN_CEIL_DB)

            norm = np.clip(
                (bands_db - (gain_ceil - DYNAMIC_RANGE_DB)) / DYNAMIC_RANGE_DB,
                0.0,
                1.0,
            )

            # Szybki atak, wolniejsze opadanie (płynniejsze słupki, żywe uderzenia perkusji)
            alpha = np.where(norm > smooth, 0.75, 0.35)
            smooth = alpha * norm + (1.0 - alpha) * smooth

            heights = np.clip(np.round(smooth * 8), 0, 8).astype(int)
            line = "".join(str(h) for h in heights) + "\n"

            if ser is not None:
                ser.write(line.encode("ascii"))

            if dry_run or DEBUG_PRINT:
                visual = "".join(chars[h] for h in heights)
                print(f"\r[{visual}]  {line.strip()}", end="", flush=True)

            next_frame += FRAME_INTERVAL
            sleep_for = next_frame - time.monotonic()
            if sleep_for > 0:
                time.sleep(sleep_for)
            else:
                next_frame = time.monotonic()

    except KeyboardInterrupt:
        print("\nZatrzymywanie...")
    finally:
        if stream is not None:
            stream.stop_stream()
            stream.close()
        p.terminate()
        if ser is not None:
            try:
                ser.write(("0" * NUM_BANDS + "\n").encode("ascii"))
            except serial.SerialException:
                pass
            ser.close()


if __name__ == "__main__":
    main()