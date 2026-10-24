/*
  LD6002_LIB — library bring-up + first-bytes probe
  Radar: official HLK-LD6002 library parsing (no custom frame logic).
  Diagnostics only to see the very first bytes after radar power-up.
*/

#include <Arduino.h>
#include <LD6002.h>

static LD6002 radar(Serial1);

static uint32_t totalBytes = 0;
static uint32_t lastStat = 0;
static uint32_t bytesWindow = 0;

void setup() {
  Serial.begin(115200);
  Serial1.begin(115200, SERIAL_8N1, /*rxPin*/ 1, /*txPin*/ 0);
  Serial.println();
  Serial.println("== LD6002 @115200 alive; waiting for radar stream (power-cycle radar if silent) ==");
}

void loop() {
  int avail = Serial1.available();
  if (avail > 0) {
    totalBytes += (uint32_t)avail;
    bytesWindow += (uint32_t)avail;

    /* first 64 bytes of the stream, verbatim */
    static bool printed = false;
    static char hex[8 * 3 + 1];
    if (!printed) {
      int n = Serial1.available();
      if (n >= 64) {
        uint8_t b[64];
        for (int i = 0; i < 64; i++) b[i] = (uint8_t)Serial1.read();
        for (int i = 0; i < 64; i++) sprintf(hex + i * 3, "%02X ", b[i]);
        hex[64 * 3 - 1] = 0;
        Serial.printf("FIRST64: %s\n", hex);
        printed = true;
      } else {
        /* drop partial bytes; they were counted already */
        while (Serial1.available()) Serial1.read();
      }
    }
  }

  radar.update();

  if (radar.hasNewHeartRate()) {
    float h = radar.getHeartRate();
    if (h > 0) Serial.printf("HEART  %.1f bpm\n", h);
    radar.clearHeartRateFlag();
  }
  if (radar.hasNewBreathRate()) {
    float b = radar.getBreathRate();
    if (b > 0) Serial.printf("BREATH %.1f rpm\n", b);
    radar.clearBreathRateFlag();
  }
  if (radar.hasNewDistance()) {
    float d = radar.getDistance();
    if (d > 0) Serial.printf("DIST   %.1f cm\n", d);
    radar.clearDistanceFlag();
  }

  if (millis() - lastStat >= 3000) {
    lastStat = millis();
    Serial.printf("stat: bytesIn=%lu rate~%lu B/s\n",
                  (unsigned long)totalBytes,
                  (unsigned long)(bytesWindow / 3));
    bytesWindow = 0;
  }
}
