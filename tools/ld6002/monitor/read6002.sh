#!/usr/bin/env bash
# LD6002 FTDI passthrough viewer — WS-side
# usage: ./read6002.sh [duration_s] [hex|text]
#   text mode prints printable frames-style lines (default)
#   hex mode prints od-style raw hex (LIMIT 200 lines)
DUR=${1:-10}
MODE=${2:-text}

if [ ! -e /dev/ttyACM0 ]; then
  echo "ERROR: /dev/ttyACM0 missing — run: usbipd attach --wsl --busid 1-4  (Windows, admin not needed)"
  exit 1
fi
# stty: baud ignored by CDC but harmless; raw mode, no echo
stty -F /dev/ttyACM0 raw -echo 2>/dev/null

timeout "$DUR" cat /dev/ttyACM0 > /tmp/ftdi_capture.bin 2>/dev/null
N=$(wc -c < /tmp/ftdi_capture.bin)
echo "== captured $N bytes in ${DUR}s =="

if [ "$MODE" = "hex" ]; then
  head -c 2000 /tmp/ftdi_capture.bin | od -A d -t x1
else
  # printable view: strip non-printables, show runs 'aLinA' style  ("cat -v")
  cat -v /tmp/ftdi_capture.bin | tr -d '\000' | head -60
fi
