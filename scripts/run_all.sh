#!/bin/bash
set -e

# Build and start all services detached
docker-compose up --build -d

echo "Waiting 15s for services to initialize..."
sleep 15

docker-compose ps

echo "To view logs: docker-compose logs -f config-server facade-service counter-service logging-service-1 logging-service-2 logging-service-3 postgres hazelcast-1 hazelcast-2 hazelcast-3"
