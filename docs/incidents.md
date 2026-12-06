# Failure tests and incidents (6 Dec 2026)

Alerts are evaluated by Prometheus every 1 minute. Email delivery is not set up yet; alerts are shown on the Prometheus Alerts page.

## 1. nginx stopped
- Action: `sudo systemctl stop nginx`
- Detection: `node_service_up{service="nginx"}` went to 0. NginxDown went Pending, then Firing after the 30s `for` window.
- Fix: `sudo systemctl start nginx`. Alert cleared on the next evaluation.

## 2. High CPU
- Action: 4 busy loops for 180s, started with `timeout`.
- Detection: HighCpu fired at 100%.
- Incident: CPU stayed at 100% after the planned end. `timeout` stopped only the parent shell; the 4 background loops kept running as orphans.
- Found by: the alert stayed Firing past the expected end time; a direct query confirmed CPU was still 100%.
- Fix: `pkill -f 'while :; do :; done'`. CPU dropped to about 5% and the alert cleared.
- Lesson: killing a parent process does not kill its background children. Use a process group, or a tool that manages its own workers (for example `stress-ng --timeout`).

## 3. High memory
- Action: Python process holding about 5 GB of the 8 GB RAM for 120s.
- Detection: memory reached about 83%; HighMemory went Pending, past the 75% threshold.
- Fix: process exited on its own and the memory was freed.

## 4. Room sensor unplugged
- Action: unplugged the Arduino's USB cable.
- Detection: `room_sensor_last_update_seconds` stopped changing. RoomSensorStale went Firing after about 3-4 minutes (2 min threshold, 1 min `for`, 1 min evaluation interval).
- Fix: plugged the cable back in. The bridge service retries every 5s and reconnected without manual action.
- Note: detection is slow by design, to avoid alerts on short USB glitches. Lower the threshold if faster detection is needed.
