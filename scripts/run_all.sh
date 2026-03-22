#!/bin/bash
set -e

# Build and start all services detached
docker-compose up --build -d

echo "Waiting 12s for services to initialize..."
sleep 12

docker-compose ps

echo "To view logs: docker-compose logs -f facade-service logging-service-1 logging-service-2 logging-service-3 counter-service postgres hazelcast-1 hazelcast-2 hazelcast-3" 
