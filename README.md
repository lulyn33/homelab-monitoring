# homelab-monitoring

A self-hosted monitoring platform running on an old Dell laptop, with an Arduino sensor node feeding live room data into the same dashboards.

It collects system metrics, service status, and logs, evaluates alert rules, and survives reboots without anyone logging in. Everything is defined in this repository and runs with Docker Compose.

## Architecture

```mermaid
flowchart LR
    subgraph Hardware
        S[AM2320 sensor] -- I2C --> A[Arduino UNO]
    end

    subgraph Host["Dell laptop · Ubuntu 26.10"]
        A -- USB serial --> B[room-sensor.py<br/>systemd service]
        T[service-status.sh<br/>systemd timer] --> F[(textfile<br/>directory)]
        B --> F
        F --> NE[node_exporter]
        L[nginx logs<br/>systemd journal] --> AL[Alloy]
    end

    subgraph Docker
        NE --> P[Prometheus<br/>+ alert rules]
        BB[blackbox_exporter] --> P
        AL --> LK[Loki]
        P --> G[Grafana]
        LK --> G
    end

    G -- Tailscale --> U[Laptop / phone<br/>anywhere]
    BB -- HTTPS probe --> W[Portfolio site<br/>public, via Tailscale Funnel]
```

| Component | Role |
|---|---|
| Prometheus | Stores metrics for 30 days and evaluates the alert rules |
| node_exporter | Host metrics (CPU, memory, disk, network) and the textfile collector |
| Grafana | Dashboards, provisioned from this repo |
| blackbox_exporter | Checks the public portfolio site over HTTPS every 15 seconds, the same path a visitor uses |
| Loki + Alloy | Centralized logs: nginx access and error logs, auth, kernel and service logs from the systemd journal |
| `service-status.sh` | systemd timer, writes the status of nginx, ssh, and docker every 15 seconds |
| `room-sensor.py` | Reads the Arduino over USB serial and writes temperature and humidity metrics |
| Arduino UNO + AM2320 | Reads temperature and humidity over I2C every 2 seconds, non-blocking (`millis()`, no `delay()`) |
| Tailscale | Private remote access, with no ports opened on the home router |

## What it monitors

- CPU, memory, disk space, disk I/O, network traffic, uptime
- Status of nginx, ssh, and docker
- nginx access and error logs, authentication (including failed `sudo`), kernel messages
- Room temperature and humidity, and whether the sensor is still sending data
- The public portfolio site: up or down, response time, HTTP status, certificate expiry

## Alert rules

Defined in [`prometheus/alerts.yml`](prometheus/alerts.yml).

| Alert | Condition |
|---|---|
| NginxDown | nginx not active for 30 seconds |
| HighCpu | CPU above 75% for 1 minute |
| HighMemory | Memory above 75% for 1 minute |
| LowDiskSpace | Less than 15% free on `/` for 1 minute |
| RoomSensorStale | No sensor reading for over 2 minutes |
| PortfolioDown | Public portfolio check failing for 2 minutes |
| PortfolioProbeMissing | The portfolio check itself is not running for 5 minutes |
| PortfolioCertExpiringSoon | Portfolio HTTPS certificate expires in under 7 days |

The portfolio rules have unit tests: `promtool test rules prometheus/tests/portfolio_test.yml`.

## Failure testing

Every rule except LowDiskSpace was triggered on purpose and recovered. The details, including one real incident found during testing, are in [`docs/incidents.md`](docs/incidents.md).

| nginx stopped | CPU at 100% |
|---|---|
| ![NginxDown firing](docs/images/alert-nginx-down.jpg) | ![HighCpu firing](docs/images/alert-high-cpu.jpg) |

Highlights:
- **Orphaned processes.** The CPU load test kept running after its planned end, because `timeout` only killed the parent shell. The alert staying red is what revealed it.
- **Sensor unplugged.** The bridge service retries every 5 seconds and reconnected by itself when the cable came back.
- **Reboot without login.** After a reboot, all containers, timers, and the sensor service came back, and the server was reachable over WiFi before anyone logged in.

## Design decisions

- **Service status through a textfile collector, not the systemd collector.** node_exporter's systemd collector needs D-Bus access. Inside a container that failed with `Sender is not authorized`, and the workaround would have meant giving the container systemd's private socket, which can control every service on the host. A small root script on a systemd timer writes the same information to a file that node_exporter reads, without extra container privileges.
- **The Arduino bridge reuses the same textfile directory.** No extra container, exporter, or message broker was needed for one sensor. The script validates each line and its value ranges, writes files atomically, and records the time of the last good reading so stale data can be detected.
- **Tailscale instead of port forwarding.** Grafana and SSH are reachable from anywhere without exposing anything to the internet.
- **Secrets stay out of Git.** The Grafana admin password is in `.env`, which is ignored.
- **Containers that run as root.** Alloy runs as root to read `/var/log` and the journal. Both mounts are read-only.

## Running it

Requirements: Linux with Docker and Docker Compose, Python 3 with `pyserial`.

```bash
git clone https://github.com/lulyn33/homelab-monitoring.git
cd homelab-monitoring

# Grafana admin password
read -s -p "Grafana admin password: " GP; echo
printf 'GRAFANA_ADMIN_PASSWORD=%s\n' "$GP" > .env; unset GP; chmod 600 .env

# Host scripts
sudo mkdir -p /var/lib/node_exporter/textfile
sudo chgrp "$USER" /var/lib/node_exporter/textfile
sudo chmod 775 /var/lib/node_exporter/textfile
sudo install -m 755 host/service-status.sh /usr/local/bin/
sudo install -m 755 host/room-sensor.py /usr/local/bin/
sudo install -m 644 host/*.service host/*.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now service-status.timer room-sensor

docker compose up -d
```

The portfolio check needs the Dell's Funnel address. Replace `luu-homelab.TAILNET.ts.net` in `prometheus/prometheus.yml` with the address that `tailscale funnel status` shows, then run `docker compose restart prometheus`.

`room-sensor.service` runs as the user `luu`. Change `User=` to your own username first.

Then open:
- Grafana: `http://<host>:3000` (dashboards are in the **Homelab** folder, including **Portfolio site**)
- Prometheus alerts: `http://<host>:9090/alerts`

## Known limitations

- Alerts are visible in Prometheus but not delivered by email or chat yet. Alertmanager is the next step.
- No off-site backups. Configuration and dashboards are in Git; metric and log history are not backed up.
- The laptop runs without a battery, so a power cut stops it instantly. The BIOS is set to power on when AC returns.
- One monitored host so far.
