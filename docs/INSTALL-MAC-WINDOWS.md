# Installation & validation — Mac Apple Silicon et Windows 11 + NVIDIA

VYROLA fonctionne **100 % en local par défaut** et **ne télécharge aucun modèle automatiquement**. Chaque moteur est isolé dans son propre module derrière `engine_select.py` et `engine_matrix.py`.

---

## 1. Mac Apple Silicon (ex. MacBook Air M2 16 Go)

1. Installez Python 3.11+ et FFmpeg (ex. `brew install python@3.11 ffmpeg`).
2. Créez l'environnement et installez VYROLA :
   ```bash
   python3.11 -m venv .venv && source .venv/bin/activate
   pip install -e ".[test]"
   ```
3. Moteurs IA recommandés sur Mac :
   - **Image :** `mflux` `0.24.0` + `FLUX.2-klein-4B-mflux-4bit` *(réutilisé depuis `~/AI-ENGINES/models/mflux/` si présent)*.
   - **Vidéo T2V :** `FastMetal-QAD` (MLX, `1.3B` ou `5B`, worker persistant + repli Lot A).
   - **Vidéo I2V (optionnel) :** `stable-diffusion.cpp` (`sd-cli`, `FastWan2.2-TI2V-5B-Q6_K.gguf`, ~9,7 Go).
   - **Encodage matériel :** `h264_videotoolbox` / `hevc_videotoolbox` *(vérifié à l'exécution, repli `libx264`)*.
4. Validation & benchmark A/B sur Mac :
   ```bash
   ./tools/validate-local-mac.sh
   python tools/bench-speed.py --engine fastmetal --runs 3 --out bench-results/bench-speed-mac.json
   ```

---

## 2. Windows 11 + NVIDIA : natif vs WSL2

| Critère | **Windows natif** (`sd.cpp` / `WanGP`) | **WSL2 Ubuntu** (`FastWan` / `FastVideo`) |
|---|---|---|
| Complexité | Simple (PowerShell, pas de VM Linux) | Moyenne (activer WSL2 + Ubuntu + CUDA Toolkit) |
| Moteurs recommandés | `sd.cpp` (CUDA/Vulkan, **MIT**), `WanGP` *(externe, licence Community 2.0 — **usage perso uniquement, pas de service payant**)* | `FastWan` / `FastVideo` (**Apache-2.0**, `1.3B`/`5B`, FP8/NVFP4) |
| Entraînement LoRA | `musubi-tuner` / `ai-toolkit` (VRAM `>= 24 Go`) | `musubi-tuner` / `ai-toolkit` / `DiffSynth-Studio` (plus fluide) |
| Encodage matériel | `h264_nvenc` / `hevc_nvenc` *(repli `libx264`)* | `h264_nvenc` *(si FFmpeg WSL compilé CUDA)* ou `libx264` |

### Prérequis Windows 11 (natif)
- Pilote NVIDIA à jour (vérifier `nvidia-smi` dans PowerShell — VRAM, pilote et version CUDA affichés).
  - `< 8 Go` VRAM ou pas de GPU NVIDIA → VYROLA bascule proprement en **mode FFmpeg sans IA** (aucun crash silencieux).
  - `sm >= 89` (RTX 40xx/50xx/L40S) → précision auto **FP8** ; `sm >= 80` (RTX 30xx/A100) → **BF16** ; sinon **FP16**.
- **Chemins longs, espaces & accents :** installez de préférence VYROLA et les modèles dans un chemin court ASCII (ex. `C:\vyrola\`), ou activez `LongPathsEnabled` (PowerShell admin) :
  ```powershell
  New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name "LongPathsEnabled" -Value 1 -PropertyType DWORD -Force
  ```
- Installation & validation Windows :
  ```powershell
  py -3.11 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -e ".[test]"
  .\tools\validate-local-windows.ps1
  python tools\bench-speed.py --engine auto --runs 3 --out bench-results\bench-speed-windows.json
  ```

### WSL2 (optionnel pour FastWan / FastVideo)
```powershell
wsl --install -d Ubuntu-24.04
```
Puis dans Ubuntu WSL2 : vérifiez `nvidia-smi` *(doit fonctionner via le pilote Windows, ne pas installer de pilote Linux dans WSL2)*, puis suivez les instructions `FastWanEngine.install_instructions()` (venv isolé `~/vyrola-engines/fastvideo/.venv`).

---

## 3. Tableau de compatibilité honnête (`fonction × plateforme × statut`)

*(Également affiché dans **Paramètres** via `/api/vyrola/platform/compatibility`.)*

| Fonction | Mac M2 16 Go | Windows 11 + NVIDIA | Bac à sable Linux CPU |
|---|---|---|---|
| Interface Web & 12 langues (RTL arabe) | `non testé` | `non testé` | `testé` |
| Animation caméra FFmpeg (sans IA) & montage `-c copy` | `non testé` | `non testé` | `testé` |
| Upscale Lanczos passe unique (FFmpeg) | `non testé` | `non testé` | `testé` |
| Encodage matériel VideoToolbox (macOS) | `non testé` | `non applicable` | `non applicable` |
| Encodage matériel NVENC (`h264`/`hevc`) | `non applicable` | `non testé` | `non applicable` |
| Vidéo IA FastMetal-QAD (MLX, worker persistant) | `non testé` | `non applicable` | `simulé` |
| Vidéo IA FastWan / FastVideo (CUDA / WSL2) | `non applicable` | `non testé` | `simulé` |
| Vidéo IA WanGP (natif Windows, bridge JSON) | `non applicable` | `non testé` | `simulé` |
| Vidéo IA `sd.cpp` (FastWan 2.2 TI2V-5B I2V) | `non testé` | `non testé` | `simulé` |
| Vidéo IA LightX2V (CUDA optionnel) | `non applicable` | `non testé` | `simulé` |
| Profil `TURBO` / garde `--compile` / FPS réduit + RIFE | `non testé` | `non testé` | `testé` |
| Découpe scènes `> 3 s` & extraction dernière frame | `non testé` | `non testé` | `testé` |
| Bench A/B `tools/bench-speed.py` (JSON + HTML) | `non testé` | `non testé` | `testé` |
| LoRA : préparation dataset, QC, manifeste `DROITS` | `non testé` | `non testé` | `testé` |
| LoRA : inférence `.safetensors` (`sd_cpp`/`fastwan`/`wangp`) | `non testé` | `non testé` | `simulé` |
| LoRA : inférence sur FastMetal-QAD MLX | `non applicable` | `non applicable` | `non applicable` |
| Rendu cloud optionnel RunPod (désactivé par défaut) | `non testé` | `non testé` | `simulé` |
