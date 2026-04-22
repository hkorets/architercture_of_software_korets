# PowerShell script: post 10 transactions
for ($i=1; $i -le 10; $i++) {
  $body = "{\"user_id\":\"alice\",\"amount\":$i}"
  Write-Host "POST transaction $i"
  Invoke-RestMethod -Method Post -Uri http://localhost:5000/transaction -ContentType 'application/json' -Body $body | ConvertTo-Json
}
