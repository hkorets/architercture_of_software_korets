# PowerShell: stop and remove compose services
Write-Host "Stopping all services..."
docker-compose down
Write-Host "Stopped."
