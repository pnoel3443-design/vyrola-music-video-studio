#!/usr/bin/env bash
# Installation isolée et épinglée de l'environnement d'entraînement LoRA (Linux / WSL2 / RunPod).
# NE LANCE AUCUN TÉLÉCHARGEMENT DE POIDS NI ENTRAÎNEMENT AUTOMATIQUE.
set -euo pipefail

TOOL="${1:-musubi}"   # musubi (Wan 2.1 / 2.2 A14B) | aitoolkit (Wan 2.2 TI2V-5B)
BASE_DIR="${HOME}/vyrola-engines/lora-${TOOL}"
echo ">>> Préparation venv isolé dans : ${BASE_DIR}"
mkdir -p "${BASE_DIR}"
python3 -m venv "${BASE_DIR}/.venv"
# shellcheck disable=SC1091
source "${BASE_DIR}/.venv/bin/activate"
pip install --upgrade pip

if [ "${TOOL}" = "musubi" ]; then
  echo ">>> Installation kohya-ss/musubi-tuner v0.3.6 (Apache-2.0 pour wan/)"
  git clone --depth 1 --branch v0.3.6 https://github.com/kohya-ss/musubi-tuner.git "${BASE_DIR}/musubi-tuner"
  cd "${BASE_DIR}/musubi-tuner"
  pip install -e . "bitsandbytes==0.45.3" "accelerate==1.3.0" "safetensors==0.5.2"
elif [ "${TOOL}" = "aitoolkit" ]; then
  echo ">>> Installation ostris/ai-toolkit (MIT — supporte Wan 2.2 TI2V-5B)"
  echo "Note : vérifiez le commit exact sur https://github.com/ostris/ai-toolkit avant déploiement."
  git clone --depth 1 https://github.com/ostris/ai-toolkit.git "${BASE_DIR}/ai-toolkit"
  cd "${BASE_DIR}/ai-toolkit"
  pip install -r requirements.txt
else
  echo "Outil inconnu : ${TOOL} (attendu : musubi ou aitoolkit)" >&2
  exit 1
fi
echo ">>> Terminé. Aucun poids téléchargé. Lancez d'abord : python tools/lora/train_wan_runpod.py --mode short-test --dry-run"
