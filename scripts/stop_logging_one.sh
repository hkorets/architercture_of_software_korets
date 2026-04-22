#!/bin/bash
# Stop a single logging instance (default logging-service-1)
INSTANCE=${1:-logging-service-1}

echo "Stopping $INSTANCE"
docker stop "$INSTANCE" || true
