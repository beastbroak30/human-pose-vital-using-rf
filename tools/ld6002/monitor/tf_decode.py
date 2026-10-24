#!/usr/bin/env python3
# TF health-decoder for LD6002@1382400 (from WSL)
# Real frame layout (per vendor python demo):
#   SOF(01) | ID(2,BE) | LEN(2,BE) | TYPE(2,BE) | HCK | payload[LEN] | PCK
# Prints per-frame stats; stderr shows total bytes/s at the end.
import sys, time, struct, collections

SOF = b'\x01'
data = sys.stdin.buffer.read()
count = collections.Counter()
i = 0
frames = 0

while i < len(data):
    j = data.find(SOF, i)
    if j < 0 or j + 7 > len(data):
        break
    fid, length, ftype = struct.unpack('>HHH', data[j+1:j+7])
    hck = data[j+7]
    hdr = data[j:j+7]
    calc_hck = 0
    for b in hdr:
        calc_hck ^= b
    calc_hck ^= 0xFF
    end = j + 8 + length + 1
    if end > len(data) or calc_hck != hck:
        i = j + 1
        continue
    payload = data[j+8:end-1]
    pck = data[end-1]
    tp = 0
    for b in payload:
        tp ^= b
    tp ^= 0xFF
    ok = 'OK ' if tp == pck else 'BAD'
    count[(ftype, length)] += 1
    frames += 1
    if frames <= 25:
        print(f'{ok} TYPE=0x{ftype:04X} LEN={length:3d} ID={fid:04X} '
              f'abs={j:5d} payload[:16]={payload[:16].hex(" ")}')
    i = end

print(f'\n== frames={frames}, distinct (TYPE,LEN):')
for (ftype, length), n in count.most_common(15):
    print(f'   TYPE=0x{ftype:04X} LEN={length:3d}  x{n}')
print(f'== total bytes fed: {len(data)}  ({len(data)/ max(1,int(time.monotonic() or 1)):.0f} rate unknown; run with timeout 10 cat ... | ./tf_decode.py)')
