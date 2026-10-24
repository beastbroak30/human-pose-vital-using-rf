/*
  LD6002_FTDI — ESP32-C3 acts as a plain USB-UART bridge ("FTDI mode")
  for the HLK-LD6002 vitals radar so its native PC software
  (RadarGui.exe) can drive it directly over the COM port.

  Topology (first config):
    C3 GPIO0 (TX) -> LD6002 RXD
    C3 GPIO1 (RX) <- LD6002 TXD
    CDC "Serial"  <-> Serial1 passthrough, every byte, both directions,
    no filtering, no gating — the COM port behaves like an FTDI dongle.

  Upload flags: ESP32-C3 board, "USB CDC On Boot" = enabled.
*/

static const unsigned long RADAR_BAUD = 115200UL;   /* VERIFIED on this unit: 115200 (V1.1 firmware default) */

static uint8_t buf[512];

void setup() {
  Serial1.begin(RADAR_BAUD, SERIAL_8N1, /*rxPin*/ 1, /*txPin*/ 0);
  /* Serial = hardware USB-Serial/JTAG CDC (CDCOnBoot=cdc), no begin() needed */
}

void loop() {
  /* radar -> PC (bulk reads keep up with ~13.8 kB/s stream) */
  size_t r = Serial1.read(buf, sizeof(buf));
  if (r > 0) {
    Serial.write(buf, r);
    Serial.flush();
  } else if (Serial1.available()) {
    /* fallback single byte (bulk read returned 0 spuriously) */
    Serial.write((uint8_t)Serial1.read());
  }

  /* PC -> radar */
  while (Serial.available()) {
    uint8_t c = (uint8_t)Serial.read();
    Serial1.write(c);
  }
}
