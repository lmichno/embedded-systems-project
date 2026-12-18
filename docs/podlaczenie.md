# Podłączenie sprzętu (MVP)

Do podstawowej wersji potrzebne jest tylko 5 przewodów łączących matrycę 32x8 z niebieską nakładką na DFRduino UNO. Płytka stykowa i rezystory nie są potrzebne.

## Matryca 32x8 (MAX7219) -> DFRduino UNO

Kable wpinamy po stronie `IN` matrycy (ta strona, z której wystaje 5 pinów). Na niebieskim shieldzie w lewym górnym rogu jest złącze `SPI` (`J1`) z opisanymi pinami męskimi.

| Pin na matrycy (`IN`) | Złącze `SPI` na shieldzie (kable F-F) | Zwykłe gniazda Uno (kable M-F) | Funkcja |
| --- | --- | --- | --- |
| `VCC` | `VCC` | `5V` | Zasilanie +5V |
| `GND` | `GND` | `GND` | Masa |
| `DIN` | `MOSI` | `11` | Dane (Data In) |
| `CS` | `SS` | `10` | Wybór układu / zatrzask |
| `CLK` | `SCK` | `13` | Zegar SPI |

Pin `MISO` w złączu `SPI` zostaje niepodłączony (matryca tylko odbiera dane).

## Na co uważać przed wpięciem USB

- Zawsze sprawdzić dwa razy, czy `VCC` idzie do `VCC`/`5V`, a `GND` do `GND`. Odwrotne podłączenie zasilania może uszkodzić układy MAX7219.
- Kable muszą być podpięte do strony `IN` matrycy (`DIN`), a nie `OUT` (`DOUT`).
- Jeśli później będziemy podpinać przyciski albo diody, nie używamy pinów `0` (`RX`) i `1` (`TX`), bo korzysta z nich komunikacja USB z komputerem.
- Jasność w kodzie trzymamy na niskim/średnim poziomie (np. 3 z 15), żeby przy wszystkich zapalonych słupkach nie przeciążyć portu USB.
