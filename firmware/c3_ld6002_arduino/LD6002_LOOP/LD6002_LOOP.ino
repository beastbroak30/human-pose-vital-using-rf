/*
  LD6002_LOOP — two independent hardware probes over the USB CDC console
  ------------------------------------------------------------------------
  Probe A (CDC echo): every byte the PC sends is echoed back unchanged.
      => verifies the PC -> firmware read path (HWCDC).

  Probe B (UART1 self-ping): every 1 s the sketch transmits a 16-byte
      marker out GPIO0 and counts everything received on GPIO1.
      With the GPIO0<->GPIO1 jumper in place, the count MUST climb
      ~1 per second. => verifies UART1 TX/RX routing on pads 0 and 1.
*/

#include <Arduino.h>

static uint8_t ping[16];
static uint32_t nRx = 0;
static uint32_t lastPing = 0, lastReport = 0;
static uint8_t lastSeen[16] = {0};

void setup() {
  for (int i = 0; i < 16; i++) ping[i] = 0x50 + i;  /* P Q R S T U ... */

  Serial.begin(115200);
  Serial1.begin(115200, SERIAL_8N1, /*rxPin*/ 1, /*txPin*/ 0);
  Serial.println();
  Serial.println("== LD6002_LOOP: expect 'uart1rx' counter +1/s with GPIO0<->GPIO1 jumper; PC bytes echo back ==");
}

void loop() {
  /* Probe A: CDC echo */
  while (Serial.available()) {
    uint8_t c = (uint8_t)Serial.read();
    Serial.write(c);
  }

  /* Probe B capture */
  while (Serial1.available()) {
    lastSeen[0] = lastSeen[1];
    for (int i = 0; i < 15; i++) lastSeen[i] = lastSeen[i + 1];
    lastSeen[15] = (uint8_t)Serial1.read();
    nRx++;
  }

  if (millis() - lastPing >= 1000) {
    lastPing = millis();
    Serial1.write(ping, 16);
  }

  if (millis() - lastReport >= 2000) {
    lastReport = millis();
    char hex[50];
    for (int i = 0; i < 16; i++) sprintf(hex + i * 3, "%02X ", lastSeen[i]);
    hex[48] = 0;
    Serial.printf("uart1rx n=%lu last16: %s\n", (unsigned long)nRx, hex);
  }
}
