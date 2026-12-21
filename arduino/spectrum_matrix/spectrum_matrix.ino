#include <LedControl.h>

// DIN = 11, CLK = 13, CS = 10, liczba modulow = 4
LedControl lc = LedControl(11, 13, 10, 4);

const int N = 32;
const int INTENSITY = 4;                     // niska jasnosc, zeby starczylo pradu z USB
const unsigned long FALL_INTERVAL_MS = 100;  // co ile ms slupek spada o 1 piksel

int targetVals[N] = {0};   // ostatnie poprawne wartosci z Pythona (0..8)
int displayVals[N] = {0};  // aktualnie rysowane wysokosci (0..8)

int rxVals[N];             // bufor na przychodzaca linijke
int currentVal = 0;
bool frameValid = true;

unsigned long lastFallTime = 0;

void setup() {
  Serial.begin(115200);

  for (int i = 0; i < 4; i++) {
    lc.shutdown(i, false);
    lc.setIntensity(i, INTENSITY);
    lc.clearDisplay(i);
  }
}

void applyFrame() {
  for (int mod = 0; mod < 4; mod++) {
    for (int y = 0; y < 8; y++) {
      byte rowByte = 0;
      for (int x = 0; x < 8; x++) {
        if (y < displayVals[mod * 8 + x]) {
          rowByte |= (1 << (7 - x));
        }
      }
      lc.setRow(mod, y, rowByte);
    }
  }
}

bool updateDecay() {
  unsigned long now = millis();
  if (now - lastFallTime < FALL_INTERVAL_MS) return false;
  lastFallTime = now;

  bool changed = false;
  for (int i = 0; i < N; i++) {
    if (displayVals[i] > targetVals[i]) {
      displayVals[i]--;
      changed = true;
    }
  }
  return changed;
}

bool readSerial() {
  bool newFrame = false;

  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\r') continue;

    if (c == '\n') {
      if (frameValid && currentVal == N) {
        for (int i = 0; i < N; i++) {
          targetVals[i] = rxVals[i];
          // Szybki atak: jesli dzwiek skoczyl w gore, od razu podnies slupek
          if (targetVals[i] > displayVals[i]) {
            displayVals[i] = targetVals[i];
          }
        }
        newFrame = true;
      }
      currentVal = 0;
      frameValid = true;
    } else if (c >= '0' && c <= '8') {
      if (currentVal < N) {
        rxVals[currentVal] = c - '0';
      } else {
        frameValid = false;
      }
      currentVal++;
    } else {
      frameValid = false;
    }
  }

  return newFrame;
}

void loop() {
  bool dirty = false;

  if (readSerial()) {
    dirty = true;
  }

  if (updateDecay()) {
    dirty = true;
  }

  if (dirty) {
    applyFrame();
  }
}
