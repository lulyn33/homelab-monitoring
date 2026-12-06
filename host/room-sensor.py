#!/usr/bin/env python3
"""Read T=..,H=.. lines from the Arduino and write Prometheus metrics."""
import os
import re
import tempfile
import time

import serial

PORT = os.environ.get("ROOM_SENSOR_PORT", "/dev/ttyUSB0")
BAUD = 9600
OUT_DIR = "/var/lib/node_exporter/textfile"
OUT_FILE = os.path.join(OUT_DIR, "room.prom")
LINE_RE = re.compile(r"^T=(-?\d+(?:\.\d+)?),H=(\d+(?:\.\d+)?)$")


def write_metrics(temp, hum):
    body = (
        "# HELP room_temperature_celsius Room temperature from the AM2320 sensor\n"
        "# TYPE room_temperature_celsius gauge\n"
        f"room_temperature_celsius {temp}\n"
        "# HELP room_humidity_percent Room relative humidity from the AM2320 sensor\n"
        "# TYPE room_humidity_percent gauge\n"
        f"room_humidity_percent {hum}\n"
        "# HELP room_sensor_last_update_seconds Unix time of the last good reading\n"
        "# TYPE room_sensor_last_update_seconds gauge\n"
        f"room_sensor_last_update_seconds {time.time():.0f}\n"
    )
    fd, tmp = tempfile.mkstemp(dir=OUT_DIR, prefix=".room.")
    with os.fdopen(fd, "w") as f:
        f.write(body)
    os.chmod(tmp, 0o644)
    os.replace(tmp, OUT_FILE)


def main():
    while True:
        try:
            with serial.Serial(PORT, BAUD, timeout=5) as ser:
                print(f"Connected to {PORT}", flush=True)
                while True:
                    raw = ser.readline().decode("ascii", errors="ignore").strip()
                    if not raw:
                        continue
                    m = LINE_RE.match(raw)
                    if not m:
                        print(f"Ignored line: {raw!r}", flush=True)
                        continue
                    temp, hum = float(m.group(1)), float(m.group(2))
                    if not (-40 <= temp <= 80 and 0 <= hum <= 100):
                        print(f"Out of range: {raw!r}", flush=True)
                        continue
                    write_metrics(temp, hum)
        except (serial.SerialException, OSError) as e:
            print(f"Serial error: {e}; retrying in 5s", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
