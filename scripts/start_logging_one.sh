#!/bin/bash
# Start a single logging instance (default logging-service-1)
INSTANCE=${1:-logging-service-1}

echo "Starting $INSTANCE"
docker start "$INSTANCE" || true
