# Packet-loss benchmark

Measures how reliably the Pi's live-weather notifications reach a client over BLE, under different conditions (distance, walls, and so on).
It adds new files only: the Pi code is unchanged, and the packet format and UUIDs are imported from `packet.py` / `ble_config.py`.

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
1. On the Pi: `python3 main.py` (unchanged).
2. **Close the Android app** so it isn't connected at the same time.
3. Put the laptop at the test position and run:
   ```
   python3 benchmark/ble_logger.py --condition "5m-los" --rep 1 --duration 600
   ```
   Each run saves a CSV to `benchmark/results/`. Ctrl+C ends a run early and keeps the data.
4. After all runs: `python3 benchmark/analyze.py` → `results/summary/` (tables + chart).

If the connection drops at long range, the logger reconnects and records the disconnect. Use `--no-reconnect` to end the run instead.

## Test plan
At the current send rate (one packet every 10 s, `UPDATE_INTERVAL` in `ble_config.py`), a 10-minute run is about 60 packets, so one lost packet ≈ 1.7%. Use 3 reps per condition.

| Condition label | Setup |
|---|---|
| `1m-los` | 1 m, line of sight |
| `5m-los` | 5 m, line of sight |
| `10m-los` | 10 m, line of sight |
| `20m-los` | 20 m, line of sight |
| `5m-1wall` | 5 m, one interior wall |
| `5m-2wall` | 5 m, two walls |

**Possible later change (needs team agreement):** let `UPDATE_INTERVAL` be set from an environment variable and use `GLib.timeout_add` (milliseconds) so tests can send several packets per second. With more packets per run the results are more precise, and send rate becomes something to test. The default behaviour wouldn't change.

## Metrics
- **Loss %** = (expected − received) / expected, where expected comes from the span of sequence numbers. Losses before the first or after the last received packet aren't counted.
- **Longest loss burst**: the most consecutive packets missed.
- **Mean interval / jitter / max gap**: timing of arrivals at the laptop.
- **Duplicates, out-of-order, disconnects**.
