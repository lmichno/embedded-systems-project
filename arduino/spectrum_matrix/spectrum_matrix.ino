#include <LedControl.h>

// DIN = 11, CLK = 13, CS = 10, liczba modulow = 4
LedControl lc = LedControl(11, 13, 10, 4);

const int N = 32;
const int INTENSITY = 2;            // niska jasnosc, zeby starczylo pradu z USB
const bool MIRROR_X = true;         // true = odbicie lustrzane kolumn w kazdym module 8x8
const bool REVERSE_MODULES = false; // true = zamiana kolejnosci 4 modulow (lewy <-> prawy)

int displayVals[N] = {0}; // aktualnie rysowane wysokosci (0..8)
int rxVals[N];            // bufor na przychodzaca linijke
int currentVal = 0;
bool frameValid = true;

void setup()
{
  Serial.begin(115200);

  for (int i = 0; i < 4; i++)
  {
    lc.shutdown(i, false);
    lc.setIntensity(i, INTENSITY);
    lc.clearDisplay(i);
  }
}

void applyFrame()
{
  for (int mod = 0; mod < 4; mod++)
  {
    int dev = REVERSE_MODULES ? (3 - mod) : mod;
    for (int y = 0; y < 8; y++)
    {
      byte rowByte = 0;
      for (int x = 0; x < 8; x++)
      {
        if (y < displayVals[mod * 8 + x])
        {
          int bitPos = MIRROR_X ? x : (7 - x);
          rowByte |= (1 << bitPos);
        }
      }
      lc.setRow(dev, y, rowByte);
    }
  }
}

bool readSerial()
{
  bool newFrame = false;

  while (Serial.available() > 0)
  {
    char c = Serial.read();
    if (c == '\r')
      continue;

    if (c == '\n')
    {
      if (frameValid && currentVal == N)
      {
        for (int i = 0; i < N; i++)
        {
          displayVals[i] = rxVals[i];
        }
        newFrame = true;
      }
      currentVal = 0;
      frameValid = true;
    }
    else if (c >= '0' && c <= '8')
    {
      if (currentVal < N)
      {
        rxVals[currentVal] = c - '0';
      }
      else
      {
        frameValid = false;
      }
      currentVal++;
    }
    else
    {
      frameValid = false;
    }
  }

  return newFrame;
}

void loop()
{
  if (readSerial())
  {
    applyFrame();
  }
}
