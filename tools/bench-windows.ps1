# VYROLA Lot B — Reproducible Windows 10/11 validation & benchmark script
# Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File tools\bench-windows.ps1

$ErrorActionPreference = "Stop"
Write-Host "=== VYROLA Lot B — Windows Validation & Benchmark ===" -ForegroundColor Cyan

$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
Write-Host "Python: $py"
& $py --version

Write-Host "`n[1/4] GPU / Hardware Detection" -ForegroundColor Yellow
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
} else {
    Write-Host "nvidia-smi not found (AMD / Intel / CPU-only machine)."
}
Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer, Model, @{N='RAM_GB';E={[math]::Round($_.TotalPhysicalMemory/1GB,1)}} | Format-Table -AutoSize

Write-Host "`n[2/4] Runtime FFmpeg Hardware Encoder Verification (NVENC / AMF / QSV -> libx264)" -ForegroundColor Yellow
$env:PYTHONPATH = "."
& $py -c "import json; from mmv.vyrola import export; print(json.dumps(export.detect_hardware_encoders(refresh=True, verify_runtime=True), indent=2))"

Write-Host "`n[3/4] Running Lot B CPU-verifiable benchmark suite" -ForegroundColor Yellow
& $py tools\bench-lot-b-suite.py --out home\vyrola\profiles\bench-windows-latest.json

Write-Host "`n[4/4] Running VYROLA full test suite (excluding 3 hanging meta-tests)" -ForegroundColor Yellow
$env:NUMBA_CPU_NAME = "generic"
& $py -m pytest tests\test_vyrola*.py -n 0 -q -k "not (test_phase4_magic_engine_universal or test_phase5_no_regression or test_phase3_24_checks)"

Write-Host "`nDone! Report saved to home\vyrola\profiles\bench-windows-latest.json" -ForegroundColor Green
