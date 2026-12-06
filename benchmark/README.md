# Packet-loss benchmark

Measures how reliably the Pi's live-weather notifications reach a client over BLE, under different conditions (distance, walls, and so on).
The packet format and UUIDs are imported from `packet.py` / `ble_config.py`, so the benchmark stays in sync with the Pi code.

## Setup (laptop)
```
pip install bleak matplotlib
```
`bleak` works on macOS, Windows and Linux. The laptop acts as the client in place of the Android app.

## Try it without the Pi
```
python3 benchmark/ble_logger.py --simulate --drop 0.1 --interval 0.1 --duration 20 --condition sim-10pct
python3 benchmark/analyze.py
```
The analysis should report roughly 10% loss.

## Running a real test
1. On the Pi, start the server at the send rate for the test:
   ```
   WEATHER_INTERVAL=0.2 python3 main.py     # 5 packets/s
   ```
   `WEATHER_INTERVAL` is in seconds. Without it, the Pi uses the normal 10-second interval.
2. **Close the Android app** so it isn't connected at the same time.
3. Put the laptop at the test position and run:
   ```
   python3 benchmark/ble_logger.py --condition "5m-los" --rep 1 --duration 600
   ```
   Each run saves a CSV to `benchmark/results/`. Ctrl+C ends a run early and keeps the data.
4. After all runs: `python3 benchmark/analyze.py` → `results/summary/` (tables + chart).

If the connection drops at long range, the logger reconnects and records the disconnect. Use `--no-reconnect` to end the run instead.

## Test plan
Unless stated, use `WEATHER_INTERVAL=0.2` (5 packets/s) and `--duration 120`: about 600 packets per run, so one lost packet ≈ 0.17%. Use 3 reps per condition.

| Condition label | Setup |
|---|---|
| `1m-los` | 1 m, line of sight |
| `5m-los` | 5 m, line of sight |
| `10m-los` | 10 m, line of sight |
| `20m-los` | 20 m, line of sight |
| `5m-1wall` | 5 m, one interior wall |
| `5m-2wall` | 5 m, two walls |
| `5m-1hz` / `5m-5hz` / `5m-10hz` | 5 m, line of sight, `WEATHER_INTERVAL` = 1 / 0.2 / 0.1 |

The sensor itself is still read every 10 s, so at fast send rates many packets carry the same reading. That doesn't affect loss: every packet still gets its own sequence number.

When `WEATHER_INTERVAL` is set on the Pi, pass the same value to the logger with `--interval` only in `--simulate` mode. The real logger just records whatever arrives.

## Metrics
- **Loss %** = (expected − received) / expected, where expected comes from the span of sequence numbers. Losses before the first or after the last received packet aren't counted.
- **Longest loss burst**: the most consecutive packets missed.
- **Mean interval / jitter / max gap**: timing of arrivals at the laptop.
- **Duplicates, out-of-order, disconnects**.
