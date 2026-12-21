# Analizator widma audio (Arduino + MAX7219)

Projekt na przedmiot Systemy Wbudowane. Wyświetlanie widma częstotliwości muzyki puszczanej z komputera (Windows) na matrycy LED 32x8 podpiętej do Arduino.

## Sprzęt

- DFRduino UNO V3.0 (klon Arduino Uno R3) z nakładką rozszerzeń (shield z wyprowadzeniami SPI, I2C, UART i pinów cyfrowych)
- Matryca LED 32x8 złożona z 4 modułów 8x8 na sterownikach MAX7219 (jednokolorowa)
- Przewody połączeniowe (5 sztuk do wersji podstawowej)

## Jak to działa (MVP)

- komputer (Windows) przechwytuje dźwięk systemowy przez WASAPI loopback, liczy FFT i dzieli widmo na 32 pasma częstotliwości (w skali logarytmicznej)
- każde pasmo jest mapowane na wysokość słupka od 0 do 8
- Python wysyła na bieżąco (ok. 20-25 razy na sekundę) po porcie szeregowym (USB, 115200 baud) jedną linijkę tekstu złożoną z 32 cyfr `0`-`8` zakończoną znakiem nowej linii, np.:
  ```text
  24687543211234567865432100123421
  ```
- Arduino odbiera linijkę i rysuje 32 słupki na matrycy za pomocą biblioteki `LedControl`
- gdy głośność w danym paśmie rośnie, słupek podnosi się od razu; gdy spada, obniża się stopniowo o 1 piksel co 100 ms

Taki format komunikacji (zwykły tekst zamiast ramek binarnych) pozwala też przetestować samo Arduino z Serial Monitora bez uruchamiania skryptu w Pythonie.

## Zależności

- Arduino: biblioteka `LedControl` (do zainstalowania w Library Manager w Arduino IDE; w `arduino/spectrum_matrix_backup/` jest też starsza wersja na samym `<SPI.h>` bez zewnętrznych bibliotek)
- Python: `PyAudioWPatch`, `numpy`, `pyserial` (w `requirements.txt`)

## Uruchomienie

1. Wgraj `arduino/spectrum_matrix/spectrum_matrix.ino` na płytkę (płytka: `Arduino Uno`).
2. Zainstaluj paczki Pythona:
   ```bash
   pip install -r requirements.txt
   ```
3. Uruchom skrypt z podanym portem COM (albo w trybie podglądu w konsoli bez płytki):
   ```bash
   python spectrum.py COM3
   python spectrum.py --dry-run
   ```

## Dokumentacja

- [Plan działania i propozycje dodatków](docs/plan.md)
- [Podłączenie sprzętu](docs/podlaczenie.md)
