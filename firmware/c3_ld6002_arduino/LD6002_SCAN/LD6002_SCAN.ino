/*
  LD6002_SCAN — self-configuring FTDI bridge for HLK-LD6002
  ---------------------------------------------------------
  Problem this solves: the radar's TX wire may be on ANY C3 pad
  (board silks vary between SuperMini clones), and the unit may run
  at 1382400 or 115200. Keep guessing wires wrong and we never find it.

  Scan phase (logged over the USB CDC console):
    for every candidate RX pin  {0,1,2,3,4,5,8,9,10,20,21}
      for baud in {1382400, 115200}
        listen 1.2 s -> byte count, byte signature, valid TinyFrame headers
    prints the sweep, keeps the best scoring (pin, baud).

  Lock phase:
    permanent silent passthrough radar<->CDC at the winner (pin, baud).
    If the winner scored 0 valid TF headers, sweep repeats forever.

  TX line stays on GPIO0 the whole time, so RadarGui/query frames
  always reach the radar.
*/

#include <Arduino.h>

static const uint32_t BAUDS[] = { 1382400UL, 115200UL };
static const int RX_CANDS[] = { 0, 1, 2, 3, 4, 5, 8, 9, 10, 20, 21 };
static const int N_RX = sizeof(RX_CANDS) / sizeof(RX_CANDS[0]);
static const int N_BAUD = sizeof(BAUDS) / sizeof(BAUDS[0]);

static uint8_t probe[256];

static int tf_hits(const uint8_t *b, size_t n) {
  int h = 0;
  for (size_t i = 0; i + 7 < n; i++) {
    if (b[i] != 0x01) continue;
    uint8_t  c = (uint8_t)~(b[i+1] ^ b[i+2] ^ b[i+3] ^ b[i+4] ^ b[i+5] ^ b[i+6]);
    uint16_t l = b[i+5] | (b[i+6] << 8);
    if (c == b[i+7] && l <= 120) h++;
  }
  return h;
}

static void sweep_once(int *bestPin, uint32_t *bestBaud, int *bestHits,
                       uint32_t *bestBytes) {
  Serial.println("== SWEEP begin ==");
  for (int bI = 0; bI < N_BAUD; bI++) {
    for (int i = 0; i < N_RX; i++) {
      Serial1.end();
      delay(20);
      Serial1.begin(BAUDS[bI], SERIAL_8N1, RX_CANDS[i], 0);
      delay(120);                    /* let rate settle */
      uint32_t total = 0;
      int hits = 0;
      uint8_t first[24] = {0};
      size_t firstN = 0;
      uint32_t t0 = millis();
      while (millis() - t0 < 1200) {
        size_t r = Serial1.read(probe, sizeof(probe));
        if (r > 0) {
          total += r;
          hits += tf_hits(probe, r);
          if (firstN < 24) {
            size_t c = r; if (c > 24 - firstN) c = 24 - firstN;
            memcpy(first + firstN, probe, c);
            firstN += c;
          }
        }
      }
      /* signature class: 0xFF flood = floating/pull-up; 0x00 flood = held low;
         mixed = real level transitions (signal or noise) */
      float ff = 0, zz = 0; for (size_t k = 0; k < firstN; k++)
        { if (first[k] == 0xFF) ff++; else if (first[k] == 0x00) zz++; }
      const char *cls = (firstN == 0) ? "quiet"
                        : (ff / firstN > 0.8f) ? "FLOATING(FF)"
                        : (zz / firstN > 0.8f) ? "LOW(00)"
                        : "ACTIVE";
      Serial.printf("rx=GPIO%-2u baud=%-7lu bytes=%-5lu TFhits=%-4d sig=%01.2f/0xFF %01.2f/0x00 %s [",
                    RX_CANDS[i], (unsigned long)BAUDS[bI], total, hits,
                    ff, zz, cls);
      for (size_t k = 0; k < firstN; k++) Serial.printf("%02X ", first[k]);
      Serial.println("]");
      if (hits > *bestHits || (hits == *bestHits && total > *bestBytes)) {
        *bestHits = hits; *bestBytes = total; *bestPin = RX_CANDS[i]; *bestBaud = BAUDS[bI];
      }
    }
  }
  Serial.println("== SWEEP end ==");
}

void setup() {
  Serial.begin(115200);            /* diagnostic console on the USB CDC */
  Serial1.begin(BAUDS[0], SERIAL_8N1, 0, 0);
}

void loop() {
  static int      bestPin = -1;  static int      bestHits = 0;
  static uint32_t bestBaud = 0;  static uint32_t bestBytes = 0;

  bestPin = -1; bestHits = 0; bestBaud = 0; bestBytes = 0;
  sweep_once(&bestPin, &bestBaud, &bestHits, &bestBytes);

  if (bestHits > 0) {
    Serial.printf("### LOCK: rx=GPIO%d baud=%lu TFhits=%d -> silent FTDI bridge on\n",
                  bestPin, (unsigned long)bestBaud, bestHits);
    Serial.println("### diagnostic chatter ends; CDC carries radar bytes only");
    Serial.flush();
    Serial1.end();
    Serial1.begin(bestBaud, SERIAL_8N1, bestPin, 0);
    uint8_t buf[512];
    for (;;) {                     /* rayar<->CDC passthrough, no logging */
      size_t r = Serial1.read(buf, sizeof(buf));
      if (r > 0) { Serial.write(buf, r); Serial.flush(); }
      while (Serial.available()) {
        uint8_t c = (uint8_t)Serial.read();
        Serial1.write(c);
      }
      /* delock: 10 s of complete silence -> leave bridge and resweep */
      uint32_t lastByte = millis();
      for (;;) {
        size_t r = Serial1.read(buf, sizeof(buf));
        if (r > 0) { lastByte = millis(); Serial.write(buf, r); Serial.flush(); }
        while (Serial.available()) {
          uint8_t c = (uint8_t)Serial.read();
          Serial1.write(c);
        }
        if (millis() - lastByte > 10000) break;
      }
    }
  } else {
    Serial.println("### no candidate produced a TF stream - resweeping in 5 s");
    Serial.flush();
    delay(5000);
  }
}
