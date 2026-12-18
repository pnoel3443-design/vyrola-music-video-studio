# Installation isolée et épinglée de l'environnement d'entraînement LoRA (Windows 11 + NVIDIA >= 24 Go VRAM).
# NE LANCE AUCUN TÉLÉCHARGEMENT DE POIDS NI ENTRAÎNEMENT AUTOMATIQUE.
param(
  [ValidateSet("musubi", "aitoolkit")]
  [string]$Tool = "musubi"
)
$ErrorActionPreference = "Stop"
$BaseDir = Join-Path $env:USERPROFILE "vyrola-engines\lora-$Tool"
Write-Host ">>> Preparation venv isole dans : $BaseDir"
New-Item -ItemType Directory -Force -Path $BaseDir | Out-Null
python -m venv (Join-Path $BaseDir ".venv")
& (Join-Path $BaseDir ".venv\Scripts\Activate.ps1")
pip install --upgrade pip

if ($Tool -eq "musubi") {
  Write-Host ">>> Installation kohya-ss/musubi-tuner v0.3.6 (Apache-2.0 pour wan/)"
  git clone --depth 1 --branch v0.3.6 https://github.com/kohya-ss/musubi-tuner.git (Join-Path $BaseDir "musubi-tuner")
  Set-Location (Join-Path $BaseDir "musubi-tuner")
  pip install -e . bitsandbytes==0.45.3 accelerate==1.3.0 safetensors==0.5.2
} else {
  Write-Host ">>> Installation ostris/ai-toolkit (MIT - Wan 2.2 TI2V-5B)"
  git clone --depth 1 https://github.com/ostris/ai-toolkit.git (Join-Path $BaseDir "ai-toolkit")
  Set-Location (Join-Path $BaseDir "ai-toolkit")
  pip install -r requirements.txt
}
Write-Host ">>> Termine. Aucun poids telecharge. Lancez d'abord : python tools\lora\train_wan_runpod.py --mode short-test --dry-run"
