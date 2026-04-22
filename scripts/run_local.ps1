<#
PowerShell helper to run the full system locally (no Docker)
- Downloads Hazelcast server jar (if missing)
- Writes 3 Hazelcast XML configs for ports 5701-5703
- Starts 3 Hazelcast members in new PowerShell windows
- Creates venvs and starts logging-service (3 instances), counter-service, and facade-service in new windows

Notes:
- Requires Java 11+ and Python 3.11+ installed and on PATH
- Requires PostgreSQL running locally with database/user/password as configured below
- This script opens multiple PowerShell windows; close them to stop services
#>

param()

function Check-Command($name) {
    $err = $false
    try {
        Get-Command $name -ErrorAction Stop | Out-Null
    } catch {
        Write-Error "$name not found in PATH. Please install and ensure it's available."
        $err = $true
    }
    return -not $err
}

if (-not (Check-Command java)) { return }
if (-not (Check-Command python)) { return }

$root = Split-Path -Parent $MyInvocation.MyCommand.Definition
Push-Location $root

# Hazelcast artifacts
$hzDir = Join-Path $root "hazelcast"
New-Item -ItemType Directory -Force -Path $hzDir | Out-Null
$hzJar = Join-Path $hzDir "hazelcast-5.2.1.jar"
$hzUrl = 'https://repo1.maven.org/maven2/com/hazelcast/hazelcast/5.2.1/hazelcast-5.2.1.jar'

if (-not (Test-Path $hzJar)) {
    Write-Host "Downloading Hazelcast server jar..."
    Invoke-WebRequest -Uri $hzUrl -OutFile $hzJar
}

# Create simple Hazelcast XML configs (tcp-ip join)
for ($i=1; $i -le 3; $i++) {
    $port = 5700 + $i
    $cfgPath = Join-Path $hzDir "hazelcast-$i.xml"
    $xml = @"
<hazelcast xmlns="http://www.hazelcast.com/schema/config"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xsi:schemaLocation="http://www.hazelcast.com/schema/config
    http://www.hazelcast.com/schema/config/hazelcast-config-5.2.xsd">
    <cluster-name>dev</cluster-name>
    <network>
        <port-auto-increment>false</port-auto-increment>
        <port>${port}</port>
        <join>
            <multicast enabled="false"/>
            <tcp-ip enabled="true">
                <member>127.0.0.1:5701</member>
                <member>127.0.0.1:5702</member>
                <member>127.0.0.1:5703</member>
            </tcp-ip>
        </join>
    </network>
</hazelcast>
"@
    $xml | Out-File -FilePath $cfgPath -Encoding UTF8
}

# Start Hazelcast members in new PowerShell windows
for ($i=1; $i -le 3; $i++) {
    $cfg = Join-Path $hzDir "hazelcast-$i.xml"
    $title = "Hazelcast-$i"
    $arg = "-NoExit -Command \"Write-Host 'Starting $title'; java -cp '$hzJar' com.hazelcast.core.server.StartServer '$cfg';\""
    Start-Process -FilePath powershell -ArgumentList $arg -WindowStyle Normal -WorkingDirectory $hzDir
    Start-Sleep -Milliseconds 300
}

Write-Host "Started Hazelcast members (ports 5701-5703)."

# Helper to start a Python service in a new window with venv and env vars
function Start-PythonService($servicePath, $envVars, $port) {
    $abs = Resolve-Path $servicePath
    $venv = Join-Path $servicePath ".venv"
    $pipCmd = "python -m pip install -r requirements.txt"
    $envSetup = $envVars | ForEach-Object { "`$env:$($_.Key)='${($_.Value)}';" } -join ' '

    if (-not (Test-Path $venv)) {
        Write-Host "Creating venv for $servicePath"
        Push-Location $servicePath
        python -m venv .venv
        & .\.venv\Scripts\pip.exe install -r requirements.txt
        Pop-Location
    }

    $cmd = "-NoExit -Command \"Set-Location '$servicePath'; $envSetup `$env:PORT=$port; . .\.venv\Scripts\Activate.ps1; python app.py;\""
    Start-Process -FilePath powershell -ArgumentList $cmd -WindowStyle Normal -WorkingDirectory $servicePath
}

# Start logging service instances on ports 5001,5003,5005
$hzMembers = '127.0.0.1:5701,127.0.0.1:5702,127.0.0.1:5703'
Start-PythonService (Join-Path $root 'logging-service') @{ SERVICE_INSTANCE_NAME='logging-service-1'; HAZELCAST_MEMBERS=$hzMembers } 5001
Start-Sleep -Seconds 1
Start-PythonService (Join-Path $root 'logging-service') @{ SERVICE_INSTANCE_NAME='logging-service-2'; HAZELCAST_MEMBERS=$hzMembers } 5003
Start-Sleep -Seconds 1
Start-PythonService (Join-Path $root 'logging-service') @{ SERVICE_INSTANCE_NAME='logging-service-3'; HAZELCAST_MEMBERS=$hzMembers } 5005

# Start counter-service (ensure Postgres is running locally)
$pgHost = Read-Host 'Enter Postgres host (default localhost)'
if ([string]::IsNullOrWhiteSpace($pgHost)) { $pgHost = 'localhost' }
$pgPort = Read-Host 'Enter Postgres port (default 5432)'
if ([string]::IsNullOrWhiteSpace($pgPort)) { $pgPort = '5432' }
$pgDb = Read-Host 'Enter Postgres DB (default appdb)'
if ([string]::IsNullOrWhiteSpace($pgDb)) { $pgDb = 'appdb' }
$pgUser = Read-Host 'Enter Postgres user (default appuser)'
if ([string]::IsNullOrWhiteSpace($pgUser)) { $pgUser = 'appuser' }
$pgPass = Read-Host 'Enter Postgres password (default apppassword)'
if ([string]::IsNullOrWhiteSpace($pgPass)) { $pgPass = 'apppassword' }

Start-PythonService (Join-Path $root 'counter-service') @{ POSTGRES_HOST=$pgHost; POSTGRES_PORT=$pgPort; POSTGRES_DB=$pgDb; POSTGRES_USER=$pgUser; POSTGRES_PASSWORD=$pgPass } 5002
Start-Sleep -Seconds 2

# Start facade
$loggingEndpoints = 'http://localhost:5001,http://localhost:5003,http://localhost:5005'
Start-PythonService (Join-Path $root 'facade-service') @{ LOGGING_SERVICE_ENDPOINTS=$loggingEndpoints; COUNTER_SERVICE_URL='http://localhost:5002'} 5000

Write-Host "All services started in separate windows. Use the opened windows to observe logs."

Pop-Location
