# PowerShell: build and start all services detached
Write-Host "Building and starting services..."
docker-compose up --build -d

Write-Host "Waiting 12s for services to initialize..."
Start-Sleep -Seconds 12

docker-compose ps
Write-Host "To view logs run: docker-compose logs -f facade-service logging-service-1 logging-service-2 logging-service-3 counter-service postgres hazelcast-1 hazelcast-2 hazelcast-3"
