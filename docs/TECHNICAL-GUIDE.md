# VYROLA ULTIMATE — Guide technique & architecture

## Modules clés ajoutés / durcis (MISSION FINALE)
- `mmv/vyrola/video_engines/fastmetal.py` : adaptateur FastMetal-QAD MLX aligné sur `hao-ai-lab/FastVideo` (`mlx_wan22_generate.py` pour 5B, `mlx_wan_prompt_to_video.py` pour 1.3B/14B). Vérification des poids, `~/AI-ENGINES` auto-détecté, `HF_HUB_OFFLINE=1`, grille multiple de 32, `num_frames % 4 == 1`, filtrage des warnings macOS ObjC OpenCV/PyAV.
- `mmv/vyrola/video_engines/fastmetal_preencode.py` : pré-encodage batch UMT5-XXL en un seul chargement dans le venv isolé FastVideo via `fastvideo.mlx_runtime.prompt_cache` (`~/.cache/fastvideo/prompt_embeds/`).
- `mmv/vyrola/video_engines/ffmpeg_motion.py` : animation caméra FFmpeg sans `-loop 1` (évite l'explosion de frames avec `zoompan=d=N`) et avec `:s={width}x{height}:fps={fps}` explicite.
- `mmv/vyrola/perf_profile.py` : profil de performances persistant (`perf-profile.json`), séparant `new_prompt` et `cached_prompt`, médiane/min/max, `peak_mlx_gib` vs `peak_rss_mb`.
- `mmv/vyrola/image_gen.py` : détection/CLI `mflux` (`FLUX.2-klein-4B` et `Z-Image-Turbo`, Apache-2.0 uniquement) + ComfyUI HTTP. Exclusion des variantes non commerciales (`klein-9b`, `flux.1-dev`, etc.).
- `mmv/vyrola/hybrid_video.py` : planificateur 7 stratégies **MAGIC SMART IMAGE-TO-VIDEO** (`existing_clip`, `imported_image_i2v`, `t2i_to_i2v`, `t2v`, `v2v`, `cinematic_image_animation`, `hybrid_montage`).
- `mmv/vyrola/brand_text.py` : protection orthographique exacte (`extract_protected_terms`, `enforce_exact_terms`, `check_brand_accuracy`), assainissement de prompts vidéo, overlays PNG RGBA nets, mockups perspective pure Python/Pillow, composition FFmpeg.
- `mmv/vyrola/demo_sitevoryx.py` : générateur du projet démo `SITEVORYX` (5 scènes, 4 formats, SRT, overlays, mockups).
- `mmv/protected_scheme.py` : **jamais modifié** (`mmv/engine/`, `mmv/lipsync.py`, `mmv/quality.py` strictement intacts).

## Endpoints API ajoutés
- `POST /api/vyrola/engines/fastmetal/preencode`
- `GET /api/vyrola/engines/fastmetal/cache`
- `GET /api/vyrola/performance/profile`
- `GET /api/vyrola/image-gen/status`
- `POST /api/vyrola/image-gen/generate`
- `POST /api/vyrola/hybrid/plan`
- `POST /api/vyrola/brand-text/check`
- `POST /api/vyrola/brand-text/overlay`
- `POST /api/vyrola/demo/sitevoryx`
- `POST /api/vyrola/install/repair`
