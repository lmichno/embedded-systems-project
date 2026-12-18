# Analizator widma audio (Arduino + MAX7219)

Projekt na przedmiot Systemy Wbudowane. Wyświetlanie widma częstotliwości muzyki puszczanej z komputera (Windows) na matrycy LED 32x8 podpiętej do Arduino.

## Sprzęt

- DFRduino UNO V3.0 (klon Arduino Uno R3) z nakładką rozszerzeń (shield z wyprowadzeniami SPI, I2C, UART i pinów cyfrowych)
- Matryca LED 32x8 złożona z 4 modułów 8x8 na sterownikach MAX7219 (jednokolorowa)
- Przewody połączeniowe (5 sztuk do wersji podstawowej)

## Założenia (MVP)

Wersja podstawowa ma być możliwie prosta i z minimum zależności:

- komputer (Windows) przechwytuje dźwięk systemowy przez WASAPI loopback, liczy FFT i dzieli widmo na 32 pasma częstotliwości (w skali logarytmicznej)
- każde pasmo jest mapowane na wysokość słupka od 0 do 8
- Python wysyła co ok. 30 ms (ok. 30 FPS) po porcie szeregowym (USB, 115200 baud) jedną linijkę tekstu złożoną z 32 cyfr `0`-`8` zakończoną znakiem nowej linii, np.:
  ```text
  24687543211234567865432100123421
  ```
- Arduino odbiera linijkę, zamienia ją na bitmapę 8x4 bajty i wysyła po SPI do matrycy
- na Arduino dodatkowo robimy efekt opadających czubków (peak hold), czyli najwyższa zapalona dioda w kolumnie zostaje chwilę na górze i powoli opada

### Zależności

- Arduino: brak zewnętrznych bibliotek, samo wbudowane `<SPI.h>` i `Serial`
- Python: `PyAudioWPatch`, `numpy`, `pyserial`

Taki format komunikacji (zwykły tekst zamiast ramek binarnych) pozwala też przetestować samo Arduino z Serial Monitora bez uruchamiania skryptu w Pythonie.

## Dokumentacja

- [Plan działania i propozycje dodatków](docs/plan.md)
- [Podłączenie sprzętu](docs/podlaczenie.md)
