#!/bin/bash
DIR=/var/lib/node_exporter/textfile
TMP=$(mktemp "$DIR/.services.XXXXXX")
{
  echo "# HELP node_service_up 1 if the systemd service is active, 0 otherwise"
  echo "# TYPE node_service_up gauge"
  for s in nginx ssh docker; do
    if systemctl is-active --quiet "$s"; then v=1; else v=0; fi
    echo "node_service_up{service=\"$s\"} $v"
  done
} > "$TMP"
chmod 644 "$TMP"
mv "$TMP" "$DIR/services.prom"
