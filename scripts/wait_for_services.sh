#!/bin/bash
set -e

wait_for() {
  local url="$1"
  local name="$2"
  echo -n "Waiting for $name..."
  until curl -s "$url" >/dev/null; do
    echo -n '.'
    sleep 1
  done
  echo " OK"
}

wait_for http://localhost:18500/v1/status/leader consul
wait_for http://localhost:18002/health counter
wait_for http://localhost:18000/health facade

echo "All required services are up."
