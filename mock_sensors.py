import threading
import time

import board
import adafruit_dht


dht = adafruit_dht.DHT11(
    board.D4,
    use_pulseio=False
)

READ_INTERVAL = 10.0

lock = threading.Lock()
consecutive_failures = 0

last_good_reading = {
    "timestamp": 0,
    "temperature": 0.0,
    "humidity": 0.0,
    "pressure": 0.0
}


def read_once():
    global last_good_reading
    global consecutive_failures

    try:
        temperature = dht.temperature
        humidity = dht.humidity

        if temperature is None or humidity is None:
            raise RuntimeError("No reading returned")

        with lock:
            last_good_reading = {
                "timestamp": int(time.time()),
                "temperature": float(temperature),
                "humidity": float(humidity),
                "pressure": 0.0
            }

        if consecutive_failures > 0:
            print("DHT11 recovered.")

        consecutive_failures = 0

        print(
            f"DHT11: {temperature:.1f} C, "
            f"{humidity:.1f}% humidity"
        )

    except RuntimeError as error:
        consecutive_failures += 1

        # Avoid flooding the terminal
        if consecutive_failures == 1 or consecutive_failures % 6 == 0:
            print(
                f"DHT11 unavailable; using last valid reading: {error}"
            )


def sensor_worker():
    while True:
        read_once()
        time.sleep(READ_INTERVAL)


def read_sensors():
    with lock:
        return dict(last_good_reading)


# Start one background sensor reader
sensor_thread = threading.Thread(
    target=sensor_worker,
    daemon=True
)

sensor_thread.start()
