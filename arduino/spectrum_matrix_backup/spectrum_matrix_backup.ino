#include <SPI.h>

const uint8_t CS_PIN     = 10;
const uint8_t BRIGHTNESS = 0x03; // 0x00..0x0F 

// Dopasowanie orientacji pod konkretny wariant PCB matrycy 4x8x8
const bool FLIP_X    = false; // lustrzane odbicie lewo-prawo wewnątrz modułu
const bool FLIP_Y    = false; // góra-dół 
const bool REVERSE_M = false; // odwrócenie kolejności modułów 0..3
const bool TRANSPOSE = false; // true, jeśli słupki leżą bokiem 

// Parametry efektu peak hold
const uint32_t PEAK_TICK_MS    = 40; // interwał aktualizacji czubków [ms]
const uint8_t  PEAK_HOLD_TICKS = 10; // czas zawieszenia = 10 * 40 ms = 400 ms
const uint8_t  PEAK_FALL_TICKS = 2;  // opad o 1 LED co 2 * 40 ms = 80 ms

uint8_t bars[32];
uint8_t peaks[32];
uint8_t peakWait[32];

uint8_t rxBuf[32];
uint8_t lineIdx   = 0;
bool    lineValid = true;

uint8_t  frame[8][4];
uint32_t lastTickMs = 0;
bool     dirty      = false;

void maxSendRow(uint8_t reg, const uint8_t data[4]) {

  // 4 MHz bezpieczne dla przewodów Dupont, a całą ramkę 8x4 wysyła w ~130 us
  SPI.beginTransaction(SPISettings(4000000, MSBFIRST, SPI_MODE0));
  digitalWrite(CS_PIN, LOW);
  for (uint8_t m = 0; m < 4; m++) {
    SPI.transfer(reg);
    SPI.transfer(data[m]);
  }
  digitalWrite(CS_PIN, HIGH);
  SPI.endTransaction();
}

void maxWriteAll(uint8_t reg, uint8_t val) {
  uint8_t data[4] = {val, val, val, val};
  maxSendRow(reg, data);
}

void applyBars() {
  for (uint8_t x = 0; x < 32; x++) {
    bars[x] = rxBuf[x];
    if (bars[x] >= peaks[x]) {
      peaks[x] = bars[x];
      peakWait[x] = PEAK_HOLD_TICKS;
    }
  }
  dirty = true;
}

void render() {
  memset(frame, 0, sizeof(frame));

  for (uint8_t x = 0; x < 32; x++) {
    uint8_t m  = REVERSE_M ? (3 - (x / 8)) : (x / 8);
    uint8_t lx = x % 8;

    for (uint8_t y = 0; y < 8; y++) {
      bool on = (y < bars[x]) || (peaks[x] > 0 && y == peaks[x] - 1);
      if (!on) continue;

      if (!TRANSPOSE) {
        uint8_t row = FLIP_Y ? y : (7 - y);
        uint8_t bit = FLIP_X ? lx : (7 - lx);
        frame[row][m] |= (1 << bit);
      } else {
        uint8_t col = FLIP_X ? (7 - lx) : lx;
        uint8_t bit = FLIP_Y ? (7 - y) : y;
        frame[col][m] |= (1 << bit);
      }
    }
  }

  for (uint8_t r = 0; r < 8; r++) {
    maxSendRow(0x01 + r, frame[r]);
  }
}

void setup() {
  pinMode(CS_PIN, OUTPUT);
  digitalWrite(CS_PIN, HIGH);

  SPI.begin();
  Serial.begin(115200);

  // Inicjalizacja rejestrów MAX7219
  maxWriteAll(0x0F, 0x00);       // Display test: off
  maxWriteAll(0x0C, 0x00);       // Shutdown: reset stanu
  maxWriteAll(0x0B, 0x07);       // Scan limit: wiersze 0..7
  maxWriteAll(0x09, 0x00);       // Decode mode: brak 
  maxWriteAll(0x0A, BRIGHTNESS); // Intensity
  maxWriteAll(0x0C, 0x01);       // Wyjście ze shutdown 

  render(); // wyczyszczenie ewentualnych śmieci w rejestrach po włączeniu zasilania
}

void loop() {
  // Nieblokujący odbiór linii z portu szeregowego
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;

    if (c == '\n') {
      if (lineIdx == 32 && lineValid) {
        applyBars();
      }
      lineIdx   = 0;
      lineValid = true;
    } else if (c >= '0' && c <= '8') {
      if (lineIdx < 32) {
        rxBuf[lineIdx++] = (uint8_t)(c - '0');
      } else {
        lineValid = false;
      }
    } else {
      lineValid = false;
    }
  }

  // Aktualizacja opadających czubków (niezależnie od tempa odbioru Serial)
  uint32_t now = millis();
  if (now - lastTickMs >= PEAK_TICK_MS) {
    lastTickMs = now;
    for (uint8_t x = 0; x < 32; x++) {
      if (peaks[x] > bars[x]) {
        if (peakWait[x] > 0) {
          peakWait[x]--;
        } else {
          peaks[x]--;
          peakWait[x] = PEAK_FALL_TICKS;
        }
        dirty = true;
      }
    }
  }

  // Wysyłka ramki po SPI tylko gdy coś się zmieniło
  if (dirty) {
    dirty = false;
    render();
  }
}