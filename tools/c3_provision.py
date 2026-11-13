"""Provision the C3 LD2450 node over its USB-CDC console.

Sends the `cfg set ...` commands the firmware understands, verifies the replies,
saves to NVS and reboots. Never prints the Wi-Fi password.

    uv run python tools/c3_provision.py --port COM9 \
        --ssid Ruview --password-file "$env:USERPROFILE\\wifi.txt" \
        --target-ip 192.168.1.39 --target-port 5005 --node 1 \
        --static-ip 192.168.1.50 --netmask 255.255.255.0 --gw 192.168.1.1

Without --static-ip the node stays on DHCP.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import serial


def read_until(ser: serial.Serial, needle: str, timeout: float) -> str:
    buf = ""
    deadline = time.time() + timeout
    while time.time() < deadline:
        chunk = ser.read(256)
        if chunk:
            buf += chunk.decode("utf-8", "replace")
            if needle in buf:
                return buf
    return buf


def send(ser: serial.Serial, line: str, wait: float = 0.4) -> str:
    ser.write((line + "\r\n").encode())
    ser.flush()
    time.sleep(wait)
    return ser.read(512).decode("utf-8", "replace").strip()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Provision a C3 LD2450 node over USB CDC")
    ap.add_argument("--port", required=True)
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--ssid")
    ap.add_argument("--password")
    ap.add_argument("--password-file", type=Path)
    ap.add_argument("--target-ip")
    ap.add_argument("--target-port", type=int)
    ap.add_argument("--node", type=int)
    ap.add_argument("--static-ip")
    ap.add_argument("--netmask", default="255.255.255.0")
    ap.add_argument("--gw")
    ap.add_argument("--dns")
    ap.add_argument("--dhcp", action="store_true", help="force DHCP mode")
    ap.add_argument("--no-reboot", action="store_true")
    ap.add_argument("--timeout", type=float, default=10.0)
    args = ap.parse_args()

    password = args.password
    if args.password_file:
        password = args.password_file.read_text(encoding="utf-8").rstrip("\r\n")
    if password is not None and args.ssid is None:
        ap.error("--password needs --ssid")

    with serial.Serial(args.port, args.baud, timeout=0.2) as ser:
        ser.dtr = False
        ser.rts = False
        banner = read_until(ser, "rv-ld2450", args.timeout)
        if "rv-ld2450" not in banner:
            print("no banner yet, continuing anyway")
        print(banner.strip())

        commands: list[str] = []
        if args.ssid is not None:
            commands.append(f"cfg set ssid {args.ssid}")
        if password is not None:
            commands.append(f"cfg set pass {password}")
        if args.target_ip:
            commands.append(f"cfg set ip {args.target_ip}")
        if args.target_port is not None:
            commands.append(f"cfg set port {args.target_port}")
        if args.node is not None:
            commands.append(f"cfg set node {args.node}")
        if args.dhcp:
            commands.append("cfg set mode dhcp")
        else:
            if args.static_ip:
                commands.append("cfg set mode static")
                commands.append(f"cfg set staticip {args.static_ip}")
                commands.append(f"cfg set netmask {args.netmask}")
                if args.gw:
                    commands.append(f"cfg set gw {args.gw}")
                if args.dns:
                    commands.append(f"cfg set dns {args.dns}")
        commands.append("cfg wifi on")
        commands.append("cfg save")

        for cmd in commands:
            reply = send(ser, cmd)
            shown = "# password updated" if cmd.startswith("cfg set pass") else reply
            print(f"> {' '.join(cmd.split(' ')[:3])}  ->  {shown}")
            if "unknown command" in reply.lower():
                print("ERROR: firmware rejected the command (old build?)")
                return 2

        show = send(ser, "cfg show", 0.6)
        print(show)
        if args.ssid and args.ssid not in show:
            print("ERROR: ssid did not persist")
            return 3
        if args.static_ip and args.static_ip not in show:
            print("ERROR: static ip did not persist")
            return 4

        if not args.no_reboot:
            print(send(ser, "reboot", 0.6))
            boot = read_until(ser, "rv-ld2450", args.timeout)
            print(boot.strip())
            print(send(ser, "cfg show", 0.6))
    print("OK: provisioned")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
