#!/bin/bash
set -e

# Wait until HTTP health endpoints respond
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

wait_for http://localhost:5000/health facade
wait_for http://localhost:5002/health counter
# Wait for at least one logging instance
wait_for http://localhost:5001/health logging-service-1

echo "All required services are up."
