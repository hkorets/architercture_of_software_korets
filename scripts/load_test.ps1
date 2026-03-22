# PowerShell: install client deps and run load_test.py
Write-Host "Installing client requirements..."
python -m pip install -r client\requirements.txt

Write-Host "Starting client load test..."
python client\load_test.py
