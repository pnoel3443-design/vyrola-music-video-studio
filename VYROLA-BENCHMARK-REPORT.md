# VYROLA — Rapport de benchmark (Phase 20 — 17 décembre 2026)

> **Règle d'honnêteté** : aucun chiffre ci-dessous n'est inventé. Les mesures VYROLA
> proviennent exclusivement de la machine sandbox exécutée. Les chiffres éditeurs
> (FastVideo / FastMetal) sont indiqués séparément et **ne constituent pas** une
> validation VYROLA.

## 1. Corrections mathématiques (`8c80615`)

- **`mmv/vyrola/benchmark.py`** : `_estimate()` divisait `video_seconds` directement par `measured_fps` (images/seconde) sans multiplier par `output_fps` (**sous-estimation ×24** corrigée). Le moteur demandé est désormais respecté (plus de `FFmpegMotionEngine() if ... else FFmpegMotionEngine()`). Les étapes sont mesurées séparément (`detect`, `render`, `montage`, `export`, `peak_rss_mb`, `wall_clock`) avec projections sur **5, 15, 30, 60 et 180 s**.
- **`mmv/vyrola/estimates.py`** : les tarifs `CATALOG` WaveSpeed/Seedance/Wan 2.6 sont **par seconde de sortie** (cf. `seedance.py::cost_for`), et non par plan de 4 s (**sous-estimation ×4** corrigée : ex. `seedance_2_5` 1080p 60 s = `54,00` au lieu de `13,50`).

## 2. Mesures réelles VYROLA (sandbox Arena — `Validé réellement`)

- **Machine** : Linux x86_64 (`6.1.158+`), Intel Xeon @ 2,60 GHz (2 threads), 3,8 Go RAM (3,51 Go libres), **aucun GPU**, FFmpeg `imageio-ffmpeg` (`ffmpeg-linux-x86_64-v9.0.2`), Python 3.11.2.
- **Test** : `ffmpeg_motion` (`is_ai_video: false`, **animation caméra, pas vidéo IA**), 5,0 s, `1280×720` @ 24 fps, image PNG unie.

| Étape mesurée | Valeur réelle |
|---|---|
| Détection moteur (`detect_seconds`) | **0,039 s** |
| Rendu clip 5 s 720p (`render_seconds`) | **1,770 s** (67,8 fps · facteur temps réel 0,354) |
| Montage + générique (`montage_seconds`) | **1,106 s** |
| Export 16:9 720p `veryfast` (`export_seconds`) | **0,624 s** |
| Total mur (`wall_clock_seconds`) | **3,542 s** |
| Mémoire RSS pic processus Python (`peak_rss_mb`) | **31,9 Mio** |

- **Projections FFmpeg (`±40 %`, extrapolation linéaire — PAS une garantie)** :
  - 5 s : `1,3–2,9 s` (médiane 1,8 s)
  - 15 s : `3,8–8,8 s` (médiane 5,3 s)
  - 30 s : `7,6–17,7 s` (médiane 10,6 s)
  - 60 s : `15,2–35,4 s` (médiane 21,2 s)
  - 180 s : `45,5–106,2 s` (médiane 63,7 s)

- **Détection registre unifié (`mmv.nexora.engine.aggregate_status`)** : `0,064 s` à froid · `0,001 s` en cache (contre 576 sondes non cachées avant Phase 6).

## 3. Benchmarks IA non exécutés ici (`Implémenté mais non testé`)

À exécuter sur matériel réel via `tools/validate-local-mac.sh` (Mac Apple Silicon) et `tools/validate-local-windows.ps1` (Windows) :
- **FastMetal-QAD** (1.3B / 5B / 14B) sur M1/M2/M3/M4 (5/15/30/60/180 s)
- **FastWan / FastWan-QAD FP8** sur RTX 30xx/40xx/50xx Linux/WSL2
- **Phosphene LTX-2.5** (macOS) & **WanGP** (Windows NVIDIA/AMD)
- **Voix TTS** (`say`, Windows SAPI, Piper, Kokoro-ONNX) & **upscale 4K**
