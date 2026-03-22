function Wait-For($url, $name) {
    Write-Host -NoNewline "Waiting for $name... "
    while ($true) {
        try {
            $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
            Write-Host "OK"
            break
        } catch {
            Write-Host -NoNewline "."
            Start-Sleep -Seconds 1
        }
    }
}

Wait-For http://localhost:5000/health "facade"
Wait-For http://localhost:5002/health "counter"
# logging-service-1 uses port 5001 locally
Wait-For http://localhost:5001/health "logging-service-1"
Write-Host "All required services are up."
