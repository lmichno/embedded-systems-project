# Plan działania

## Etap 1 - przygotowanie przed wtorkowymi zajęciami (w domu)

Nie mamy fizycznego sprzętu w domu, więc trzeba przygotować kod tak, żeby dało się go wstępnie sprawdzić bez płytki:

1. Konfiguracja symulacji w Wokwi (`wokwi/diagram.json`) - Arduino Uno + 4 moduły MAX7219 spięte dokładnie na tych samych pinach co na zajęciach.
2. Kod na Arduino (`arduino/spectrum_analyzer/spectrum_analyzer.ino`):
   - inicjalizacja 4 kaskadowych układów MAX7219 przez `<SPI.h>` (z niską domyślną jasnością, żeby nie przeciążać zasilania z USB)
   - funkcja rysująca 32 słupki z uwzględnieniem orientacji matrycy (proste stałe do odwrócenia osi X/Y na wypadek, gdyby matryca na zajęciach była obrócona)
   - odbieranie 32-znakowej linijki przez `Serial`
   - efekt peak hold (opadające czubki na `millis()`, bez blokującego `delay()`)
3. Test kodu Arduino w Wokwi poprzez ręczne wysyłanie testowych linijek w Serial Monitorze.
4. Skrypt w Pythonie (`pc/visualizer.py`):
   - przechwytywanie dźwięku systemowego na Windowsie (`PyAudioWPatch`)
   - FFT (`numpy.fft.rfft`) i podział na 32 pasma logarytmiczne
   - proste wygładzanie i skalowanie do przedziału `0..8`
   - tryb podglądu w terminalu (`--preview`), żeby sprawdzić działanie na zwykłej muzyce jeszcze przed zajęciami
   - wysyłanie danych na wybrany port COM przez `pyserial`

## Etap 2 - zajęcia we wtorek (testy na sprzęcie)

1. Podłączenie matrycy do shielda wg [schematu](podlaczenie.md) i sprawdzenie zasilania przed wpięciem USB.
2. Wgranie szkicu na DFRduino UNO przez Arduino IDE.
3. Sprawdzenie orientacji słupków (wysyłając ręcznie np. `12345678000000000000000000000000` z Serial Monitora) i ewentualna poprawka stałych obrotu.
4. Uruchomienie skryptu Pythona z prawdziwą muzyką i dopasowanie czułości / tempa opadania czubków.

## Etap 3 - szlify przed oddaniem (po świętach)

1. Wybór i ewentualne dorzucenie 1-2 dodatków z listy poniżej (jeśli MVP będzie już działać stabilnie).
2. Porządek w kodzie i przygotowanie się do pytań prowadzącego (jak działa SPI w MAX7219, dlaczego FFT liczy PC a nie ATmega328P, jak działa komunikacja po UART, jak ograniczamy pobór prądu matrycy).

---

## Propozycje dodatków (po zrobieniu MVP)

Poniżej rzeczy, które można dorzucić później, jeśli będzie czas i chęci. Żadna z nich nie jest wymagana w MVP:

1. **Przyciski do regulacji czułości albo jasności**
   Dwa zwykłe przyciski na płytce stykowej podpięte pod `D2`, `D3` i `GND` (z `INPUT_PULLUP`, więc bez dodatkowych rezystorów). Pozwalają z poziomu płytki rozjaśniać/ściemniać matrycę albo podbijać skalę słupków.

2. **Przyciski do zmiany głośności w Windowsie**
   Komunikacja w drugą stronę po tym samym porcie USB: po wciśnięciu przycisku Arduino wysyła np. `+` lub `-`, a skrypt w Pythonie zmienia głośność systemu (wymagałoby dołożenia dodatkowej paczki, np. `pycaw`).

3. **Przełączanie trybów wyświetlania**
   Np. 32 cienkie słupki / 16 grubszych słupków / lustrzane odbicie od środka, przełączane przyciskiem na płytce albo klawiszem w skrypcie.

4. **Zewnętrzne diody LED (zielona / żółta / czerwona)**
   Ponieważ sama matryca jest jednokolorowa, można dopiąć na płytce stykowej 3 osobne diody z rezystorami jako prosty wskaźnik ogólnego poziomu głośności lub przesterowania.

5. **Tryb awaryjny w skrypcie (`--demo` / `--mic`)**
   Generowanie sztucznego sygnału testowego albo zbieranie dźwięku z mikrofonu na wypadek problemów z przechwytywaniem dźwięku systemowego na komputerze w sali.
