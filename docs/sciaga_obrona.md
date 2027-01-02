# Ściąga na obronę (pytania o kod i audio)

Krótkie odpowiedzi po 1-2 zdania na rzeczy, o które prowadzący może zapytać przy prezentacji projektu.

---

## 1. Dlaczego FFT liczy komputer, a nie Arduino?

ATmega328P w Arduino Uno ma tylko 2 KB pamięci RAM, 8-bitowy procesor 16 MHz bez sprzętowego FPU i nie ma wejścia audio line-in bez dodatkowego układu analogowego. Dlatego ciężkie obliczenia (przechwytywanie dźwięku i FFT na 8192 próbkach) robi komputer, a Arduino działa jako lekki sterownik wyświetlacza w czasie rzeczywistym.

---

## 2. Część audio / DSP (`spectrum.py`)

**Skąd bierzemy dźwięk z Windowsa?**
Przez **WASAPI Loopback** (`PyAudioWPatch`) — pozwala przechwycić dokładnie ten dźwięk, który system wysyła na wyjście audio (np. Spotify/YouTube), bez mikrofonu i bez wirtualnych kabli. Stereo uśredniamy do mono.

**Po co przesuwany bufor (`CHUNK = 1024`, `FFT_SIZE = 8192`)?**
Rozdzielczość częstotliwościowa FFT to `sample_rate / FFT_SIZE`. Przy 48 kHz i 8192 próbkach dostajemy ok. **5.9 Hz na jeden prążek**, co pozwala dobrze rozróżniać niskie basy. Gdybyśmy jednak czekali na całe nowe 8192 próbek, ekran odświeżałby się tylko ~6 razy na sekundę. Dlatego doklejamy co **1024 próbki** (~21 ms -> ~47 FPS) do przesuwanego bufora i liczymy FFT z ostatnich 8192 próbek.

**Po co usuwamy składową stałą (`samples - np.mean(samples)`) i mnożymy przez okno Hanna (`np.hanning`)?**
Usunięcie średniej likwiduje ewentualny offset DC (pik na 0 Hz). Okno Hanna wygasza sygnał na końcach bufora do zera, co ogranicza **przeciek widma** (*spectral leakage*) — bez okna pojedyncza częstotliwość „rozlewa się” na sąsiednie słupki.

**Dlaczego podział na 32 pasma jest logarytmiczny (`np.geomspace`), a nie liniowy?**
Ludzki słuch odbiera wysokość dźwięku logarytmicznie (każda kolejna oktawa to podwojenie częstotliwości, np. 100->200 Hz brzmi jak taki sam skok jak 1000->2000 Hz). Przy podziale liniowym cały bas i średnica zmieściłyby się w pierwszych 2-3 słupkach.

**Dlaczego skala decybelowa (`20 * log10`) i `TILT_DB`?**
Głośność też słyszymy logarytmicznie, więc skala w dB wygląda naturalniej niż liniowa amplituda. Natomiast muzyka ma naturalnie znacznie więcej energii w basie niż w wysokich częstotliwościach (widmo spada mniej więcej jak szum różowy, ok. 3 dB na oktawę). `TILT_DB` lekko podbija wyższe pasma, żeby prawa strona matrycy nie leżała ciągle na zerze.

**Jak działa auto-gain (`peak_db`, `DYNAMIC_RANGE`, `SILENCE_DB`)?**
Śledzimy maksymalny poziom sygnału `peak_db`: gdy muzyka jest głośniejsza, sufit skali od razu podnosi się w górę, a gdy ucicha — powoli opada (`PEAK_DECAY`). Dzięki temu słupki zajmują pełną wysokość 0..8 niezależnie od tego, na ile procent jest ustawiona głośność w Windowsie. Poniżej `SILENCE_DB` uznajemy, że jest cisza i zerujemy słupki.

**Co robi `SMOOTHING` i `FALL_SPEED`?**
- `SMOOTHING` delikatnie uśrednia każdy słupek z lewym i prawym sąsiadem, żeby pojedynczy ostry pik nie tworzył „szpilki”.
- `FALL_SPEED` (w pikselach na sekundę) sprawia, że słupki skaczą w górę natychmiast na uderzenie, ale opadają płynnie z równą prędkością niezależnie od FPS (`FALL_SPEED * dt`).

---

## 3. Komunikacja PC -> Arduino (UART / USB Serial)

**Jaki jest format ramki i czy 115200 baud wystarczy?**
Python wysyła zwykłą linijkę tekstu: **32 cyfry `'0'`..`'8'` + `'\n'`** (33 bajty).
Przy `115200 baud` przepustowość to ok. `11520 B/s` (10 bitów na bajt: start + 8 danych + stop). Przy ~47 FPS wysyłamy `33 * 47 ≈ 1550 B/s`, więc zostaje ogromny zapas. Dodatkowo format tekstowy pozwala testować samo Arduino z Serial Monitora bez Pythona.

**Jak zabezpieczamy się przed uciętymi ramkami?**
Znaki z `Serial` trafiają najpierw do bufora `rxVals[32]`. Dopiero gdy przyjdzie `\n` i dokładnie 32 poprawne cyfry `'0'..'8'`, kopiujemy je do `displayVals` i odświeżamy ekran. Znak `\r` ignorujemy.

---

## 4. Sprzęt i kod Arduino (`spectrum_matrix.ino`)

**Jak sterujemy 256 diodami z zaledwie 3 pinów cyfrowych?**
Matryca ma 4 układy **MAX7219** połączone szeregowo w łańcuch (`DIN -> DOUT`). Biblioteka `LedControl` przesyła dane po 3 liniach: `DIN` (dane), `CLK` (zegar), `CS` (zatrzask ramki). Każdy MAX7219 sam obsługuje multipleksowanie swoich 8 wierszy diod i pamięta obraz do następnej zmiany.

**Dlaczego używamy `lc.setRow()`, a nie `lc.setLed()`?**
`lc.setRow()` wysyła naraz cały 8-bitowy wiersz (32 wywołania na pełną klatkę zamiast 256 przy `setLed()`), dzięki czemu Arduino bez problemu nadąża za ~47 FPS z Pythona i nie przepełnia 64-bajtowego bufora `Serial`.

**Po co `MIRROR_X = true` i niska jasność `INTENSITY = 2`?**
- W naszym fizycznym module 4-w-1 (FC-16) kolejność bitów w wierszu była odbita lustrzanie, więc `MIRROR_X = true` odwraca numer bitu (`1 << x` zamiast `1 << (7 - x)`).
- Port USB daje bezpiecznie max ~500 mA. Ponieważ MAX7219 multipleksuje wiersze (naraz świeci max 1 wiersz = 32 diody), a jasność jest ustawiona na `2/15`, pobór prądu jest bardzo mały i nie grozi resetem płytki przy wszystkich zapalonych słupkach.
