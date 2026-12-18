# Chantier 0 — Rapport d'audit initial & plan d'action

**Date :** 17 décembre 2026  
**Commit de départ :** `a67ae82` · **Tag de sauvegarde :** `pre-speed-lora-a67ae82`  
**Branche :** `arena/339e66be-vyrola-music-video-studio` *(remarque : Arena fixe chaque session à une seule branche active ; la séparation par chantier est assurée par des commits atomiques réversibles et des tags `chantier-0..4` plutôt que de nouvelles branches)*.  
**Machines renseignées :** placeholders `[modèle + RAM]` et `[GPU + VRAM + RAM]` laissés vides *(contexte connu : MacBook Air M2 16 Go ; PC Windows non précisé)*.  
**Environnement d'exécution de l'audit :** Linux `x86_64`, Python `3.11.2`, **~4 Go RAM, CPU uniquement**, `ffmpeg-linux-x86_64-v9.0.2`. **Aucun Mac Apple Silicon ni PC Windows / GPU NVIDIA n'est présent ici.**

---

## 1. Suite de tests avant modification

- `pytest tests/test_vyrola*.py -n 0 -q -k "not (test_phase4_magic_engine_universal or test_phase5_no_regression or test_phase3_24_checks)"` : **`166 passed, 3 deselected, 4 warnings in 37.96s`**.
- `bench-results/baseline-linux-cpu-sandbox.json` : généré sur 3 runs (`cold`, `warm`, `successive`), scène 5 s `832×480` 24 fps, `ffmpeg_motion` (`gpu_executed: false`).
- **Mac 16 Go :** **non mesuré dans le bac à sable** *(référence utilisateur fournie : 5 s `832×480` RIFE 2× export 720p ≈ `4 min 15`, rendu `4 min 09`, pré-encodage `5 s`)*.
- **Windows 11 + NVIDIA :** **non mesuré**.

---

## 2. Inventaire des moteurs & modèles par plateforme

| Moteur | Plateforme | Modèles supportés | Format | Câblé ? | Statut réel | Charge un LoRA ? |
|---|---|---|---|---|---|---|
| `fastmetal` (+ worker) | **Mac** (MLX) | `FastMetal-1.3B / 5B / 14B-QAD` | MLX quantifié QAD, distillé 3 étapes | **Oui** *(worker + repli Lot A)* | `non testé` ici *(testé user Mac)* | **Non** *(0 flag `--lora` dans `fastmetal.py`)* |
| `mlx_video` | **Mac** (MLX) | `Wan 2.2 TI2V-5B`, `LTX-2` | MLX | Expérimental *(bug mineur d'attributs `GenerationRequest` détecté)* | `non testé` | **Non** |
| `phosphene` | **Mac** (MLX) | `LTX-2.5` *(externe HTTP)* | MLX 4-bit (~27,5 Go) | **Oui** *(externe)* | `non testé` ici *(ref user 9m08s)* | Géré côté Phosphene |
| `sd_cpp` | **Mac** (Metal) & **Win** (CUDA/Vulkan) | `FastWan 2.2 TI2V-5B`, `Wan 2.2 TI2V-5B`, `A14B` | GGUF / safetensors | **Oui** | `simulé` (stub CLI) / GPU `non testé` | **Non câblé** *(supporté amont par `sd-cli` → à câbler)* |
| `fastwan` | **Win WSL2** / Linux (CUDA) | `FastWan 2.1 1.3B`, `QAD FP8`, `FastWan 2.2 5B` | PyTorch BF16/FP8/NVFP4, distillé | **Oui** | `non testé` | **Non câblé** *(à câbler si flag supporté)* |
| `wangp` (+ bridge) | **Win natif** (NVIDIA/AMD) | Multi-modèles externes (`Wan 2.1/2.2`, etc.) | int8/fp8/GGUF/NVFP4 | **Oui** *(externe, bridge JSON)* | `non testé` | **Non câblé** *(`activated_loras` supporté amont → à câbler)* |
| `lightx2v` | **Win/Linux** (CUDA) | `Wan 2.2` *(optionnel 1B)* | FP8/INT8/NVFP4 | **Oui** *(optionnel)* | `non testé` | **Non câblé** |
| `ffmpeg_motion` | **Mac + Win + Linux** | Animatique caméra *(PAS IA)* | N/A | **Oui** | **`testé réellement`** *(CPU)* | Non (pas d'IA) |
| `mflux` *(image)* | **Mac** (MLX) | `FLUX.2-klein-4B` (4-bit) | MLX 4-bit safetensors | **Oui** *(worker IPC)* | `non testé` ici *(ref user 39,66 s)* | Oui amont *(non câblé vidéo)* |

---

## 3. Constats & écarts clés

1. **Chantier 1 (Vitesse) :** `plan_fastmetal_run()` gère déjà 1.3B/640×352 en `turbo`, TAEHV, RIFE (`already_interpolated`) et `--compile`. Il manque :
   - profil `turbo` + FPS réduit (12 fps / 6 fps → RIFE 2×/4×) **optionnel**, garde `--compile` sur `scene_count >= 2` **optionnelle** (`compile_only_multi_scene`, défaut `False` pour préserver les tests existants et `PREMIUM`/`CINEMA`),
   - **segmentation 2–3 s** pour scènes `> 3 s` (optionnelle, continuité par dernière frame si I2V sinon fondu court, `-c copy` si compatible),
   - choix UI upscaler **« Rapide (Lanczos) » / « Qualité (IA) »** (Real-ESRGAN ncnn externe, MIT/BSD-3),
   - parité **`fastwan.py`** (mode `turbo`, `parse_fastwan_stage_timings`, détection `driver_version` / `cuda_version`, `fp8`/`fp16`),
   - panneau UI **« Où part le temps »** après rendu + estimation honnête avant lancement (via `perf_profile.py`) + alerte swap Mac,
   - **`tools/bench-speed.py`** (A/B strict config actuelle vs `TURBO`, 3 runs, JSON + HTML côte à côte avec vignettes FFmpeg).
2. **Chantier 2 (LoRA) :**
   - `kohya-ss/musubi-tuner` `v0.3.6` (Apache-2.0 `wan/`) ne supporte **que Wan 2.1 (1.3B/14B) et Wan 2.2 A14B** — **pas `Wan 2.2 TI2V-5B`**. Pour `TI2V-5B`, utiliser `ostris/ai-toolkit` (MIT) ou `modelscope/DiffSynth-Studio` (Apache-2.0).
   - Aucun outil `tools/lora/` ni registre LoRA ni sélecteur UI **« Style Vyrola »** n'existe encore.
3. **Chantier 3 (Windows + NVIDIA) :**
   - `diagnostics.py` lit `name, memory.total, memory.free` mais pas `driver_version`, `compute_cap` ni `cuda_version`, et ne vérifie pas les chemins Windows longs (`> 240` caractères), espaces/accents ou WSL2 vs natif.
   - `engine_matrix.py` est daté (manquent `FastMetal`, `FastWan`, `WanGP`, `sd_cpp`, `LightX2V`, `TurboDiffusion` et le statut explicite `exclu UE` pour H3).
   - `tools/validate-local-windows.ps1` et `tools/validate-local-mac.sh` doivent aussi lancer les nouveaux tests (`universal`, `speed`, `lora`, `windows`, `cloud`) et la vérif `nvenc`/`videotoolbox` et chemins longs/accents.
4. **Chantier 4 (Cloud optionnel, DÉSACTIVÉ par défaut) :**
   - `docs/RUNPOD.md` et `docs/GPU_CLOUD.md` existent, mais aucun module `mmv/vyrola/cloud_render.py` dédié au mode hybride *(aperçu TURBO local → rendu final PREMIUM sur RunPod, reprise DAG, estimation + consentement explicite, clés masquées/jamais journalisées)* ni `docs/HOSTING_READINESS.md` n'existe.
5. **Bug mineur repéré :** `mlx_video.py` lit `request.options` / `request.output_path` et renvoie `GenerationResult(output_path=...)` au lieu de `engine_options` / `output` / `outputs=[...]` (corrigé chirurgicalement en Chantier 1).

---

## 4. Plan d'exécution court (aucun blocage — poursuite directe)

1. **Chantier 0 (ce commit `chantier-0-audit`) :** tag `pre-speed-lora-a67ae82`, `docs/LICENSES_AUDIT.md`, `docs/AUDIT_CHANTIER_0.md`, `bench-results/baseline-linux-cpu-sandbox.json`, `.gitignore` (`lora-datasets/`), `.env.example`.
2. **Chantier 1 (`chantier-1-speed`) :** `fastmetal.py`, `fastwan.py`, `mlx_video.py`, `mmv/vyrola/speed_segments.py` (segmentation 2–3 s + extend dernière frame), `upscale.py` / `export.py`, `vyrola_routes.py`, `webapp/index.html` + `webapp/js/home.js` (upscaler, compile multi-scènes, « Où part le temps », alerte swap), 12 `locales/*.json`, `tools/bench-speed.py`, tests.
3. **Chantier 2 (`chantier-2-lora`) :** `tools/lora/{prepare_dataset.py,caption_local.py,eval_lora.py,train_wan_runpod.py,requirements-pinned.txt,config_wan21_musubi.toml,config_wan22_5b_aitoolkit.yaml}`, `docs/LORA_DATASET_GUIDE.md`, registre LoRA dans `models_registry.py`, câblage LoRA (`sd_cpp.py`, `fastwan.py`, `wangp.py`), sélecteur **« Style Vyrola »** + curseur force dans la modale *Modèles et styles* (`home.js`), 12 locales, tests.
4. **Chantier 3 (`chantier-3-windows`) :** `diagnostics.py` (driver/CUDA/compute_cap/chemins Windows), `mmv/vyrola/platform_compat.py` + `engine_matrix.py`, `docs/INSTALL-MAC-WINDOWS.md`, `tools/validate-local-windows.ps1` & `tools/validate-local-mac.sh`, table de compatibilité dans *Paramètres* (`home.js`), 12 locales, tests.
5. **Chantier 4 (`chantier-4-cloud`) :** `mmv/vyrola/cloud_render.py` (RunPod optionnel, **désactivé par défaut**, estimation + consentement + redaction clés + reprise DAG), `vyrola_routes.py`, section *Rendu cloud (optionnel)* dans *Paramètres* (`home.js`), `docs/HOSTING_READINESS.md`, `VYROLA-SPEED-AND-LORA-REPORT.md`, 12 locales, tests, rebuild ZIP & push.

*Risques surveillés :* préserver les contrats `tests/test_vyrola_ultimate_v2.py` (`832×480` calme auto, `compile_dit=True` par défaut 36 Go Premium), le bloc `#nx-studio` (`132453` / `7e3cac9447d36284`), tous les IDs HTML existants, et l'égalité exacte des clés des 12 `locales/*.json`.
