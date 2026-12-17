# VYROLA — Intégration FastWan & FastMetal (Phase 20 — 17 décembre 2026)

Source officielle vérifiée le 17/12/2026 : `https://github.com/hao-ai-lab/FastVideo` (v0.2.1, Apache-2.0).

## 1. FastWan (`mmv/vyrola/video_engines/fastwan.py`)

- **Statut** : `Implémenté mais non testé` (aucun GPU NVIDIA dans la sandbox Arena ; commande CLI et détection testées unitairement).
- **Plateformes réelles** (vérifiées dans `docs/getting_started/installation/gpu.md`) : **Linux ou Windows WSL2**, Python 3.10–3.12, CUDA 12.6 ou 13.0. **Windows natif nu n'est pas supporté** (l'adaptateur renvoie `incompatible` et oriente vers WSL2 ou WanGP).
- **Venv isolé obligatoire** : FastVideo épingle `torch==2.12.0` et `transformers>=5.15.0` ; jamais installé dans le venv principal de VYROLA. Variables supportées : `VYROLA_FASTVIDEO_VENV`, `VYROLA_FASTVIDEO_MODELS`, `VYROLA_FASTWAN_MODEL`, `VYROLA_TAEHV_PATH`.
- **Modèles supportés** : `FastWan2.1-T2V-1.3B-Diffusers` (480p), `FastWan2.2-TI2V-5B-FullAttn-Diffusers` (704p), `FastWan-QAD-FP8-1.3B` (sm89+, repli bf16, `SAGE_ATTN`), `FastWan-QAD-1.3B` (Blackwell NVFP4, `ATTN_QAT_INFER`), décodeur `TAEHV` optionnel (`--taehv-checkpoint`).
- **Exclus pour raisons de licence** : `FastH3` (MiniMax H3, exclu UE) et `Lucy Edit Dev` (non commercial).
- **Performances annoncées par les auteurs (⚠️ NON validées par VYROLA)** : 5 s 480p en 1,8 s (RTX 5090, NVFP4) / 3,4 s (RTX 4090, FP8). À mesurer sur matériel réel.

## 2. FastMetal-QAD (`mmv/vyrola/video_engines/fastmetal.py`)

- **Statut** : `Implémenté mais non testé` (aucun Mac Apple Silicon dans la sandbox Arena ; commandes CLI, garde-fou CUDA et sélection RAM testés unitairement).
- **Plateformes réelles** (vérifiées dans `docs/getting_started/installation/mlx.md`) : **macOS 14+ Apple Silicon (arm64)** natif via Metal / MLX, Python 3.12, `ffmpeg`.
- **Installation éditable obligatoire** : le paquet PyPI `fastvideo[mlx]` ne fournit pas les scripts d'exemple ; il faut cloner `FastVideo` et exécuter `uv pip install -e ".[mlx]"` dans un venv isolé.
- **Limitation importante (T2V uniquement)** : les scripts MLX officiels (`mlx_wan_prompt_to_video.py`, `mlx_wan22_generate.py`) ne gèrent que le texte-vers-vidéo. Si `start_image` est fourni, l'adaptateur refuse proprement et oriente vers Phosphene ou FFmpeg. Les checkpoints CUDA `FastWan-QAD` sont explicitement refusés.
- **Modèles & RAM unifiée** :
  - `FastMetal-1.3B-QAD` (~1,4 Go DiT, 480×832, 3 étapes, 16 Go+) — `mlx_wan_prompt_to_video.py`
  - `FastMetal-5B-QAD` (~4,9 Go DiT, 704×1280, 24 fps, 16 Go+, option `--fast-factor` RIFE) — `mlx_wan22_generate.py`
  - `FastMetal-14B-QAD` (~14 Go DiT, 480×832, **36 Go+ requis**, refusé sur 16 Go) — `mlx_wan_prompt_to_video.py`
- **Performances annoncées par les auteurs sur M4 Max 36 Go (⚠️ NON validées par VYROLA)** : 1.3B = 110 s (3,87 GiB), 5B = 151 s / ~47 s fast (9,34 GiB), 14B = 602 s (21,68 GiB).
- **Licences** : code FastVideo Apache-2.0, MLX/TAEHV/RIFE MIT ; `Licence à vérifier` sur chaque carte HF des poids avant distribution commerciale.
