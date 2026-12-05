import random
import time


def read_sensors():
    return {
        "timestamp": int(time.time()),
        "temperature": round(random.uniform(20.0, 30.0), 2),
        "humidity": round(random.uniform(40.0, 70.0), 2),
        "pressure": round(random.uniform(1000.0, 1025.0), 2)
    }

if __name__ == "__main__":
    for i in range(5):
        print(read_sensors())
        time.sleep(1)