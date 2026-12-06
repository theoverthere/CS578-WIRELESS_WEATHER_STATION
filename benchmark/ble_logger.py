"""
BLE packet-loss logger for the CS578 weather station.

Runs on a laptop (macOS / Windows / Linux) next to the Pi. It connects to the
station, subscribes to the live-weather characteristic and writes every packet
it receives to a CSV file, with the arrival time. Loss is worked out later from
the sequence numbers by analyze.py.

The existing Pi code isn't changed. Packet decoding and UUIDs are imported from
the repo's own packet.py and ble_config.py, so the logger stays in sync with them.

Usage:
    pip install bleak
    python3 benchmark/ble_logger.py --condition "5m-los" --rep 1 --duration 600
    python3 benchmark/ble_logger.py --simulate --drop 0.1 --interval 0.1 --duration 20   # no Pi needed
"""
import argparse
import asyncio
import csv
import os
import random
import sys
import time
from datetime import datetime

# Reuse the team's packet format and UUIDs from the repo root
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)
from packet import PACKET_SIZE, deserialize_packet, serialize_packet  # noqa: E402
from ble_config import DEVICE_NAME, LIVE_WEATHER_UUID, UPDATE_INTERVAL  # noqa: E402

FIELDS = ["condition", "rep", "event", "sequence", "pi_timestamp", "arrival_unix",
          "temperature", "humidity", "pressure", "flags"]


class RunLog:
    """Writes rows as they arrive (flushed each time, so a crash keeps the data) and prints live stats."""

    def __init__(self, path, condition, rep):
        self.condition, self.rep = condition, rep
        self.f = open(path, "w", newline="")
        self.w = csv.DictWriter(self.f, fieldnames=FIELDS)
        self.w.writeheader()
        self.received = 0
        self.first_seq = None
        self.last_seq = None
        self.wraps = 0

    def packet(self, data: bytes):
        arrival = time.time()
        if len(data) < PACKET_SIZE:
            self.event(f"short_packet_{len(data)}B")
            return
        p = deserialize_packet(bytes(data[:PACKET_SIZE]))
        self.w.writerow({
            "condition": self.condition, "rep": self.rep, "event": "packet",
            "sequence": p["sequence"], "pi_timestamp": p["timestamp"], "arrival_unix": f"{arrival:.4f}",
            "temperature": f"{p['temperature']:.2f}", "humidity": f"{p['humidity']:.2f}",
            "pressure": f"{p['pressure']:.2f}", "flags": p["flags"],
        })
        self.f.flush()
        # rough live progress (analyze.py does the real calculation)
        seq = p["sequence"]
        if self.last_seq is not None and seq < self.last_seq - 32768:
            self.wraps += 1
        self.last_seq = seq
        useq = seq + self.wraps * 65536
        self.first_seq = useq if self.first_seq is None else min(self.first_seq, useq)
        self.received += 1
        expected = useq - self.first_seq + 1
        loss = 100 * (expected - self.received) / expected if expected > 0 else 0
        print(f"\rseq {seq:5d}  received {self.received:5d}  expected ~{expected:5d}  loss ~{loss:5.1f}%", end="", flush=True)

    def event(self, name):
        self.w.writerow({"condition": self.condition, "rep": self.rep, "event": name,
                         "arrival_unix": f"{time.time():.4f}"})
        self.f.flush()
        print(f"\n[{datetime.now():%H:%M:%S}] {name}")

    def close(self):
        self.f.close()


async def run_ble(args, log: RunLog):
    try:
        from bleak import BleakClient, BleakScanner
    except ImportError:
        sys.exit("bleak is not installed: run  pip install bleak")

    deadline = time.time() + args.duration
    while time.time() < deadline:
        if args.address:
            device = args.address
        else:
            print(f"Scanning for '{args.name}'...")
            device = await BleakScanner.find_device_by_name(args.name, timeout=15)
            if device is None:
                log.event("scan_not_found")
                await asyncio.sleep(2)
                continue

        disconnected = asyncio.Event()
        try:
            async with BleakClient(device, disconnected_callback=lambda _c: disconnected.set()) as client:
                log.event("connected")
                await client.start_notify(LIVE_WEATHER_UUID, lambda _h, data: log.packet(data))
                remaining = deadline - time.time()
                try:
                    await asyncio.wait_for(disconnected.wait(), timeout=max(0, remaining))
                    log.event("disconnected")
                except asyncio.TimeoutError:
                    await client.stop_notify(LIVE_WEATHER_UUID)
                    log.event("run_complete")
                    return
        except Exception as e:  # connection failures are common at long range: log and retry
            log.event(f"connect_error:{type(e).__name__}")
            await asyncio.sleep(2)
        if not args.reconnect:
            return


async def run_simulated(args, log: RunLog):
    """Fake Pi: real serialize_packet bytes, random drops. For testing the pipeline without hardware."""
    log.event("connected")
    seq = 1
    end = time.time() + args.duration
    while time.time() < end:
        pkt = serialize_packet(seq % 65536, int(time.time()), 21.0 + random.random(), 45.0, 0.0)
        if random.random() >= args.drop:
            log.packet(pkt)
        seq += 1
        await asyncio.sleep(args.interval)
    log.event("run_complete")


def main():
    ap = argparse.ArgumentParser(description="Log weather-station BLE packets for packet-loss benchmarking.")
    ap.add_argument("--condition", default="test", help='test condition, e.g. "5m-los", "5m-1wall"')
    ap.add_argument("--rep", type=int, default=1, help="repeat number for this condition")
    ap.add_argument("--duration", type=float, default=600, help="run length in seconds (default 600)")
    ap.add_argument("--name", default=DEVICE_NAME, help=f"BLE name to scan for (default {DEVICE_NAME})")
    ap.add_argument("--address", help="connect to this address/UUID directly instead of scanning")
    ap.add_argument("--no-reconnect", dest="reconnect", action="store_false",
                    help="end the run on disconnect instead of reconnecting")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "results"))
    ap.add_argument("--simulate", action="store_true", help="no Pi: generate packets locally")
    ap.add_argument("--drop", type=float, default=0.05, help="simulated drop probability")
    ap.add_argument("--interval", type=float, default=UPDATE_INTERVAL, help="simulated send interval (s)")
    args = ap.parse_args()

    if not args.simulate:
        try:
            import bleak  # noqa: F401
        except ImportError:
            sys.exit("bleak is not installed: run  pip install bleak")

    os.makedirs(args.out, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in args.condition)
    prefix = "sim_" if args.simulate else ""
    path = os.path.join(args.out, f"{prefix}{safe}_rep{args.rep}_{datetime.now():%Y%m%d-%H%M%S}.csv")
    log = RunLog(path, args.condition, args.rep)
    print(f"Logging to {path}  (Pi sends every {UPDATE_INTERVAL}s per ble_config.py)")
    try:
        asyncio.run(run_simulated(args, log) if args.simulate else run_ble(args, log))
    except KeyboardInterrupt:
        log.event("stopped_by_user")
    finally:
        log.close()
        print(f"\nSaved {log.received} packets to {path}")


if __name__ == "__main__":
    main()
