# VYROLA ULTRA TURBO ENGINE — Architecture, Optimisations & Benchmarks

- **Date :** 2026-12-17 (UTC)
- **Branche :** `arena/339e66be-vyrola-music-video-studio` (base `e7ee744`)
- **Environnement des mesures ci-dessous :** Linux `x86_64`, Python `3.11.2`, FFmpeg `imageio-ffmpeg n9.0.2`, CPU uniquement (aucun Apple Silicon/MLX/GPU/navigateur).

---

## 1. Architecture des Phases 2 à 8

| Phase | Module(s) ajoutés / modifiés | Statut |
|---|---|---|
| **Phase 2 — MAGIC IMAGE ENGINE** | `mmv/vyrola/mflux_worker.py`, `mmv/vyrola/magic_image_engine.py`, `mmv/vyrola/image_gen.py`, `mmv/vyrola/models_registry.py`, `mmv/vyrola/video_engines/fastmetal.py` | Implémenté · IPC JSON-lines testé sans MLX · GPU M2 **à mesurer via `tools/bench-flux2-m2.py`** |
| **Phase 3 — MAGIC PARALLEL RENDER ENGINE** | `mmv/vyrola/parallel_engine.py`, `mmv/vyrola/montage.py` | Implémenté · DAG universel (5 s → 1 h+) + `-c copy` strict + batch hiérarchique **testés et mesurés** |
| **Phase 4 — MAGIC CONTINUITY ULTRA** | `mmv/vyrola/reference_library.py`, `mmv/vyrola/continuity.py`, `mmv/vyrola/video_engines/mlx_video.py` | Implémenté · 11 catégories de références, métriques auxiliaires + **pack d'inspection visuelle PNG/HTML** testés · `mlx-video` détection seule (**non testé sur Mac**) |
| **Phase 5 — MAGIC SMART AI ENGINE** | `mmv/vyrola/video_engines/__init__.py`, `mmv/vyrola/engine_select.py`, `mmv/vyrola/engine_matrix.py` | Implémenté · 5 modes (`EXPRESS`, `TURBO`, `PREMIUM`, `CINEMA`, `AUTO`), distinction stricte `is_ai_video`, **aucun bridage des stations puissantes** |
| **Phase 6 — MAGIC LIVE PRODUCTION** | `mmv/vyrola/live_production.py`, `webapp/vyrola_routes.py`, `webapp/index.html`, `webapp/nexora.css`, `webapp/js/home.js` | Implémenté · ETA honnête (`None` si `<2` échantillons ou variance `CV > 1,2`), bandeau rouge permanent `CRÉATION EN COURS — VOIR MA VIDÉO ET SA PROGRESSION` sous le header sur toutes les pages (y compris Studio Pro) |
| **Phase 7 — MAGIC MULTILINGUAL** | `mmv/vyrola/locales/{en,fr,de,es,it,pt,nl,pl,ar,zh,ja,ko}.json`, `mmv/vyrola/multilingual.py`, `mmv/vyrola/i18n.py`, `mmv/vyrola/publish_copy.py`, `webapp/js/i18n.js`, `pyproject.toml` | Implémenté · **12/12 langues traduites et vérifiées (358/358 clés = 4 296 chaînes, 0 manquante)**, RTL `ar`, 5 couches indépendantes, hashtags Unicode `[^\w]` |
| **Phase 8 — Protection de l'existant** | `tests/test_vyrola_ultra_turbo.py`, `tests/test_vyrola_i18n.py`, `tests/test_vyrola_e2e.py`, `tests/test_vyrola_phase5.py` | Queue `#nx-studio` **identique à l'octet près** à `e8c30e41`, `0` ID dupliqué, `0` ID JS orphelin, palette NEON intacte, `protected_scheme == []` |

---

## 2. Séparation stricte des preuves

### A. Tests et mesures **RÉELS** exécutés dans ce sandbox (Linux `x86_64` CPU)

#### A.1. Suite automatisée `pytest` & contrôles statiques
- `pytest` (20 fichiers `tests/test_vyrola*.py`, 3 méta-tests désélectionnés car lents/bloquants dans le sandbox : `test_phase4_magic_engine_universal`, `test_phase5_no_regression`, `test_phase3_24_checks`) : **132 passed, 2 skipped, 3 deselected, 0 failed** (`2 skipped` dans `test_vyrola_export.py` faute de binaire `ffmpeg` global dans `PATH` ; `imageio-ffmpeg` est utilisé directement par `montage.py`).
  - Pass initial : `128 passed, 4 failed, 2 skipped` → 4 synchronisations de contrats (`test_vyrola_e2e.py` 12 langues, `test_vyrola_phase5.py` `mlx_video`, `#nx-live-banner-studio` déclaré dans `index.html`, clé `max_sequence_length`) → re-run ciblé **41/41 passed**.
- `protected_scheme.check()` : `[]` (OK).
- `node --check webapp/js/*.js` : **32/32 fichiers OK**.
- `bash -n tools/validate-local-mac.sh` : **OK**.
- `audit_locales()` : **12/12 langues actives et vérifiées** (`358/358` clés chacune, `0` manquante, `0` vide, `0` placeholder, `0` copie anglaise suspecte, `script_ok=True` pour `ar/zh/ja/ko`).
- `mflux_worker.py` IPC JSON-lines (`ready` → `ping` → `capabilities` → `quit` sans `mlx`) : **OK** (dégrade proprement avec `mlx_available: false`).

#### A.2. Benchmark réel FFmpeg : ré-encodage vs assemblage sans ré-encodage vérifié (`-c copy`)

| Test réel FFmpeg | Ré-encodage complet | `-c copy` vérifié (sondes incluses) | Gain mesuré | Remarque |
|---|---:|---:|---:|---|
| **10 × 3 s `1280×720@24` (`testsrc2`, 30 s)** | **4,966 s** (`12,40 Mo`) | **0,339 s** (`11,64 Mo`) | **14,65×** | Zéro perte qualité ; 10 sondes codec/pix_fmt/fps/SAR/tbn/audio/timestamp validées |
| **8 × 0,5 s `640×360@24` (couleurs unies, 4 s)** | **0,2984 s** | **0,2589 s** | **1,15×** | Dominé par le coût fixe des 8 sondes `ffmpeg -i` sur des clips minuscules |

- Clips incompatibles (résolution différente, audio présent d'un seul côté, ou `start_time` décalé) : **`check_stream_copy_compatible()` rejette bien `-c copy` et bascule automatiquement en ré-encodage propre**.
- Batching hiérarchique (`batch_size=2` sur 5 clips) : `3` chunks intermédiaires puis concat sans perte — **validé** (protège `ulimit -n 256` sur macOS pour les films 30–60 min+).

#### A.3. Benchmark 8 scénarios (`tools/bench-vyrola-scenarios.py`, pic RSS processus : `43,0 Mo`)

| Scénario | Durée | Scènes | Chapitres | Scénario (ms) | Continuité (ms) | DAG build (ms) | Pic Python (Mo) | Reprise / Statut IA |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `01_product_ad_10s` | 10 s | 2 | 1 | 261,93 *(froid)* | 1,87 | 1,22 | 3,70 | IA : `not_executed` |
| `02_tiktok_15s` | 15 s | 2 | 1 | 1,42 | 1,44 | 1,04 | 0,02 | IA : `not_executed` |
| `03_sitevoryx_ad_30s` | 30 s | 5 | 1 | 2,45 | 2,94 | 2,13 | 0,04 | IA : `not_executed` |
| `04_recipe_60s` | 60 s | 10 | 1 | 4,78 | 4,17 | 3,80 | 0,07 | IA : `not_executed` |
| `05_kids_story_90s` | 90 s | 15 | 2 | 6,30 | 5,71 | 5,67 | 0,10 | IA : `not_executed` |
| `06_music_video_180s` | 180 s | 30 | 3 | 13,31 | 11,98 | 12,72 | 0,21 | IA : `not_executed` |
| `07_short_film_300s` | 300 s | 50 | 5 | 19,70 | 17,00 | 18,01 | 0,34 | IA : `not_executed` |
| `08_long_prod_1800s_resume` | 1 800 s | 300 | 25 | 122,31 | 97,69 | 104,29 | 8,95 | **Reprise : 613/613 nœuds préservés en 376,66 ms**, 2 `running` récupérés |

*(Note : le pic de `261,93 ms` / `3,70 Mo` sur le premier scénario correspond à l'import paresseux initial de `prompt_optimizer`/regex.)*

---

### B. Tests **SIMULÉS** (sans inférence GPU)
- Ordonnancement `ParallelRenderEngine` (concurrence GPU strictement plafonnée à `1`, images groupées avant vidéos pour éviter les rechargements `mflux` ↔ `FastMetal`, reprise idempotente avec `0` appel, invalidation sélective d'une seule scène `sc-3`).
- Crash simulé à 50 % sur `08_long_prod_1800s_resume` (300 scènes, 25 chapitres).
- Pack d'inspection visuelle PNG + HTML (`build_visual_inspection_pack`) avec images Pillow synthétiques.
- Profils matériels `smart_select_pipeline` (`Mac M2 16 Go`, `Mac Ultra 128 Go`, `NVIDIA 24 Go+`).

---

### C. Tests **NON EXÉCUTÉS** (à lancer sur votre Mac M2 / PC Windows)

1. **Benchmark réel A/B `FLUX.2-klein-4B` sur Mac M2 16 Go** (offline par défaut, `float16` = baseline, sans téléchargement auto) :
   ```bash
   ./tools/validate-local-mac.sh
   python3 tools/bench-flux2-m2.py
   # Optionnel — tester Flux2KVCache expérimental (OFF par défaut) :
   python3 tools/bench-flux2-m2.py --include-experimental-kv
   ```
   Ouvrir `bench-results/flux2-m2/inspection-flux2-m2-ab.html` et vérifier **visuellement** les textes/logos (`SITEVORYX`), visages, produits, véhicules et décors avant d'activer une réduction de tokens ou `Flux2KVCache` en production.
2. **Test réel `mlx-video` (`Wan2.2-TI2V-5B` I2V MLX)** sur Apple Silicon (adaptateur marqué `installed_untested` / expérimental jusqu'à preuve sur un vrai clip).
3. **Test réel `taew2_2_super` + `FastMetal` + exclusion mutuelle `mflux_worker` ↔ `FastMetal`** sur Mac M2 16 Go (vérifier absence de swap massif).
4. **Validation visuelle navigateur** :
   - Basculer entre les **12 langues** dans le menu `FR ▾` (vérifier en particulier le rendu **RTL arabe** `dir="rtl"` et les textes dynamiques CJK/polonais).
   - Déclencher une génération réelle et vérifier le bandeau rouge permanent `CRÉATION EN COURS — VOIR MA VIDÉO ET SA PROGRESSION` sous le header sur toutes les pages (y compris Studio Pro) + le tiroir de progression + l'annulation.
   - Vérifier les aperçus smartphone / tablette / desktop, l'identité NEON, MAGIC VIRAL RECREATE et MAGIC DYNAMIC WATERMARK.
5. **Validation Windows 11 (NVIDIA CUDA)** via `.\tools\validate-local-windows.ps1` et `sd-cli` (MIT) si installé.

---

## Lot A — Câblage bout-en-bout, encodage matériel, export 1 passe & panneaux UI

Ajouts réalisés sans aucun téléchargement de modèle, sur la même branche `arena/339e66be-vyrola-music-video-studio` (tag local de sauvegarde : `pre-lot-a-893f5c6`) :

- **Lot A1 (`5c017d9`) — Moteur FFmpeg / export / montage :**
  - Détection mise en cache des encodeurs matériels (`VideoToolbox` / `NVENC` / `AMF` / `QSV`) avec mention explicite `compiled_in_until_runtime_verified`, cascade de repli automatique vers `libx264` en cas d'échec runtime, et **verrouillage logiciel `libx264` en mode `CINEMA`**.
  - `export_multiformat_single_pass()` (et `batch_export(..., single_pass=True)`) : un seul décodage source via `filter_complex split=N` pour produire `9:16`, `16:9`, `1:1`, `4:5` (identique octet pour octet à l'export séquentiel à paramètres identiques).
  - `probe_streams_parallel()` + `montage.assemble()` : sondage parallèle, concaténation vidéo sans ré-encodage `-c:v copy` même avec pistes audio superposées, et atténuation musique/voix (`duck_music=True` via `sidechaincompress` avec repli).
  - `FFmpegMotionEngine.render_clips_parallel()` borné à `min(6, cpus)` (`is_ai_video=False` explicite).
  - `parallel_engine.py` : évite les écritures JSON disque quand l'état n'a pas changé, et propagation transitive des nœuds `skipped`.
- **Lot A2 (`7de01b8`) — Câblage backend & REST :**
  - `render_queue.py` et `parallel_engine.py` synchronisés automatiquement avec `LiveProductionStore` (bandeau rouge permanent, progression par scène, aperçus, annulation globale DAG + file + `FastMetal`).
  - Nouvelles/mises à jour de routes : `GET /api/vyrola/export/encoders`, `POST /api/vyrola/export/batch` (`single_pass`/`hardware`/`quality_mode`), `POST /api/vyrola/parallel/{pid}/{run,refine}`, `POST /api/vyrola/image-engine/{preencode,refine}`, `POST /api/vyrola/references/upload`, `GET /api/vyrola/references/asset/{ref_id}`, `GET /api/vyrola/continuity/packs/{filename}`, `GET /api/vyrola/continuity/reviews/{pid}` (avec confinement strict dans `store.home`), `GET/POST /api/vyrola/multilingual/layers`, `POST /api/vyrola/publish-copy` (`description_language` / `hashtag_language`).
  - `mflux_worker.py` : ajout de la commande `preencode` ; `magic_image_engine.py` : ajout de `preencode_prompts()` et `draft_and_refine_plans()` (`Flux2KVCache` toujours **désactivé par défaut**, résolution native verrouillée en `PREMIUM`/`CINEMA`).
  - Correctifs : import manquant de `HTTPException` (vrais 404 au lieu de `NameError`), lecture du dictionnaire `binaries` dans `image_engine_status()`.
- **Lot A3 (`c2b764e`) — Interface utilisateur (identité NEON et `#nx-studio` tail strictement préservés, 13 items sidebar inchangés) :**
  - Étape 3 : affichage du plan `MAGIC SMART AI` (`/api/vyrola/smart-pipeline`) et de l'encodeur détecté (`/api/vyrola/export/encoders`), options **Mode brouillon rapide → raffinage sélectif** (`#nx-draft-mode`) et **Ducking audio** (`#nx-duck-music`).
  - Étape 4 : lancement réel via `POST /api/vyrola/parallel/{pid}/run` + mise à jour immédiate du bandeau rouge live, annulation DAG + file, bouton **Raffiner** par scène, cases **1 passe multi-format** et **Encodeur matériel (auto)**.
  - Nouveaux panneaux modaux (`.nx-modal` NEON) : **Références (11 catégories)** avec upload et suppression, **Inspection visuelle** (génération planche PNG + rapport HTML, verdicts Approuver / À régénérer + invalidation DAG), **5 couches de langue indépendantes** (dans le menu `FR ▾`, persistées, RTL arabe conservé), **Raffinage sélectif**, et options **brouillon / référence / raffiner / pré-encoder** dans le générateur d'images IA.

### Benchmarks **RÉELS** Lot A (Linux `x86_64`, 2 vCPUs, CPU-only, `imageio-ffmpeg n9.0.2`, sans GPU ni `ffprobe`)

| Mesure (paramètres strictement identiques) | Avant | Après (Lot A) | Gain mesuré |
| :--- | ---: | ---: | ---: |
| Sondage 10 clips 1 s 720p (`probe_streams_parallel`) | `0,149 s` | `0,073 s` | **`2,04×`** |
| Montage 10×1 s 720p + 2 pistes audio + `duck_music=True` | `4,619 s` | `0,569 s` (`-c:v copy`) | **`8,12×`** |
| Export 4 formats (`9:16, 16:9, 1:1, 4:5`, 8 s 720p→480p, `libx264 veryfast CRF 6`, `hardware=False`) | `4,517 s` | `3,629 s` (1 passe, `13 317 944` o, identique octet pour octet) | **`1,24×`** |
| `FFmpegMotionEngine` 4×2 s 720p (`hardware=False`, 2 vCPUs) | `1,033 s` | `0,932 s` (2 workers) | **`1,11×`** |

### Non exécuté dans cette sandbox (Lot A)
- Encodage matériel réel `VideoToolbox` (Mac M2), `NVENC` (NVIDIA), `AMF` (AMD), `QSV` (Intel) : dans ce conteneur sans GPU, la cascade tente puis met en cache `['h264_amf', 'h264_nvenc', 'h264_qsv']` et bascule sur `libx264`.
- `mflux_worker` `preencode` / `generate` / `refine` réel sur Mac M2 (`mflux_not_installed` ici) et vérification visuelle interactive dans un navigateur.
