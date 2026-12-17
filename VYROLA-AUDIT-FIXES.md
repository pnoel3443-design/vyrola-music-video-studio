# VYROLA — Suivi des correctifs d'audit (Phase 20 — 17 décembre 2026)

- **Baseline** : `836ea0e826d265fab24d678713d9032771125d42` (tag `pre-ultimate-audit-836ea0e`)
- **Branche** : `arena/339e66be-vyrola-music-video-studio` (non mergée dans `main`, non déployée)
- **Protected Scheme Mondo (23 fichiers, 7 textes, 3 comportements)** : `Validé réellement` (`mmv.protected_scheme.check() == []`)

## Matrice des 39 constats d'audit (`AUD-01` à `AUD-39`)

| ID | Constat | Phase | Commit | Statut honnête |
|---|---|---|---|---|
| AUD-01 | Balise `<header>` manquante / `</header>` orpheline | 2 | `dc9db5b` | `Validé réellement` |
| AUD-02 | `#notice` hors scope / masqué dans `#nx-studio` | 2 | `dc9db5b` | `Validé réellement` |
| AUD-03 | Retour depuis Studio Pro vers `#nx-app` | 2 | `dc9db5b` | `Validé réellement` |
| AUD-04 | `.nx-win-controls` factices remplacés par langue/plein écran | 2 | `dc9db5b` | `Validé réellement` |
| AUD-05 | Mapping des catégories `#nx-cats` | 2 | `dc9db5b` | `Validé réellement` |
| AUD-06 | Réglages ignorés (mode, qualité, cadrage, médias) | 2 | `dc9db5b` | `Validé réellement` |
| AUD-07 | Clés `data-i18n` manquantes (`nx.*`, `export.fit`) | 18 | `67ab3df` | `Validé réellement` (273/273, 0 manquante) |
| AUD-08 | Flux concurrents non unifiés + bouton download MP4 | 2 | `dc9db5b` | `Validé réellement` |
| AUD-09 | `project_id` non sécurisé dans `ProjectStore` | 3 | `184709e` | `Validé réellement` |
| AUD-10 | Écritures JSON non atomiques dans `ProjectStore` | 3 | `184709e` | `Validé réellement` |
| AUD-11 | Alias `"config"` vs `"configuration"` + `history.is_dir()` | 3 | `184709e` | `Validé réellement` |
| AUD-12 | `undoRedo` détruisait la pile redo + doublons d'historique | 3 | `184709e` | `Validé réellement` |
| AUD-13 | Imports images Windows (`\` et caractères spéciaux) | 3 | `184709e` | `Validé réellement` (Windows natif : `Implémenté mais non testé`) |
| AUD-14 | `uncastSinger()` ne supprimait pas le casting côté serveur | 2 | `dc9db5b` | `Validé réellement` |
| AUD-15 | `magic.js` (`style_id`, backend, `pollProgress`, `timeupdate`, waveform) | 3 | `184709e` | `Validé réellement` (rendu Mondo réel : `Implémenté mais non testé`) |
| AUD-16 | `/scenario/simple` produisait des prompts de clip musical | 4 | `6add8e6` | `Validé réellement` |
| AUD-17 | `_pick()` palier énergie `0.85+` inatteignable + `edit_scene`/`swap` | 4 | `6add8e6` | `Validé réellement` |
| AUD-18 | `ollama.py` timeout `3s`, clé `installed`, `temperature` | 4 | `6add8e6` | `Validé réellement` (serveur Ollama réel : `Implémenté mais non testé`) |
| AUD-19 | `safety.py` faux positifs FR (`traite`, `pieds nus`) + `ROMANTIC_CONTEXT` | 4 | `6add8e6` | `Validé réellement` |
| AUD-20 | `_safety_guard` & `identifier()` manquants sur plusieurs routes + `timeout` trim | 4 | `6add8e6` | `Validé réellement` |
| AUD-21 | Contournement attestation `ai_generated: false` + Prompt Optimizer absent | 4 | `6add8e6` | `Validé réellement` |
| AUD-22 | Séparation `exports/` vs `vyrola/exports/` | 5 | `2a6967e` | `Validé réellement` |
| AUD-23 | `/exports/sources` ignorait montages/rendus + pas de `?download=true` | 5 | `2a6967e` | `Validé réellement` |
| AUD-24 | `vyrola.js` sans lien direct MP4 | 5 | `2a6967e` | `Validé réellement` |
| AUD-25 | `export.py` sans fallback `imageio-ffmpeg`, `mute=True`, `source=None`, 480p/720p | 5 | `2a6967e` | `Validé réellement` |
| AUD-26 | `montage.py` `credits_text`, `-shortest`, `adelay`, `xfade`, normalisation, chemins Win | 5 | `2a6967e` | `Validé réellement` (Windows natif : `Implémenté mais non testé`) |
| AUD-27 | 3 systèmes de détection concurrents + 576 sondes sur `/nexora` | 6 | `306571e` | `Validé réellement` (0,064s / 0,001s caché) |
| AUD-28 | `scene/render` codait `FFmpegMotionEngine` en dur | 6 | `306571e` | `Validé réellement` |
| AUD-29 | `phosphene.py` 72 sondes non cachées + champs `engine`/`end_image`/`audio` | 6 | `306571e` | `Implémenté mais non testé` (pas de Mac/Phosphene) |
| AUD-30 | `wangp.py` Python système + `json.loads()` brut | 6 | `306571e` | `Implémenté mais non testé` (pas de Windows/WanGP) |
| AUD-31 | `loras/` compté entièrement comme `comfy_lipsync` | 6 | `306571e` | `Validé réellement` |
| AUD-32 | `diagnostics.py` sans AMD/Intel/VRAM/WSL2/RAM libre + home codé en dur | 8 | `234448a` | `Validé réellement` (Linux) / `Implémenté mais non testé` (Mac/Win) |
| AUD-33 | `resources.py` `os.statvfs` (cassé Windows) + `ram<=0` | 8 | `234448a` | `Validé réellement` |
| AUD-34 | `render_queue.py` sans worker réel + conservation des scènes supprimées | 12 | `6910c9f` | `Validé réellement` |
| AUD-35 | `voice.py` Piper sans `--model`, `say` sans `mkdir`/WAVE, Piper masqué, pas de GET | 14 | `2a7db6a` | `Validé réellement` (logique/mocks) / `Implémenté mais non testé` (OS TTS réel) |
| AUD-36 | `continuity.py` texte anglais dans `detail_fr` | 15 | `822da76` | `Validé réellement` |
| AUD-37 | Undo/Redo absent dans `#nx-pane-2` + bouton timeline branché | 18 | `67ab3df` | `Validé réellement` (DOM/JS ; navigateur réel non exécuté) |
| AUD-38 | `benchmark.py` ×24 trop bas + `estimates.py` ×4 trop bas | 19 | `8c80615` | `Validé réellement` |
| AUD-39 | `assets/vyrola/*.webp` absents du packaging, `start.ps1` sans `PYTHONPATH`, `install.bat` absent | 20 | Phase 20 | `Validé réellement` (fichiers) / `Implémenté mais non testé` (Windows natif) |

---

## Audit MISSION FINALE — État initial du commit `379e58e` (17 décembre 2026)

- **Baseline** : `379e58eb08d44b856b53f3dcd466c99a24095d29` (tag `pre-mission-finale-379e58e`, sur `arena/339e66be-vyrola-music-video-studio`).
- **Branche `main`** : intacte (`936e5a0da04205f8736eb259719f8a056da212d5`).
- **Protected Scheme Mondo** : `23/23` fichiers sous `mmv/engine/`, `7` textes, `3` comportements — non touchés (`check() == []`).
- **Matériel de référence utilisateur** : MacBook Air M2, 16 Go RAM unifiée, ARM64, macOS 26.5.1, `~/AI-ENGINES/FastVideo`, `FastMetal-1.3B-QAD` (13,40 Go), `FastMetal-5B-QAD` (19,52 Go), FFmpeg 9.0.2, Ollama local, MLX opérationnel.
- **Limites du sandbox Arena** : Linux x86_64, 3,8 GiB RAM, 20 Go disque libre, Python 3.11.2, FFmpeg 9.0.2 (`imageio-ffmpeg`), Node 22.22.3 ; **sans** macOS/MLX, **sans** Windows, **sans** GPU NVIDIA/AMD, **sans** Chromium/Playwright.

| ID | Fichier(s) | Constat réel vérifié dans `379e58e` | Gravité | Phase cible |
|---|---|---|---|---|
| MF-01 | `webapp/vyrola_routes.py:1007` | `POST /api/vyrola/scene/render` renvoie `Unknown video engine: auto` (car `get_engine("auto")` retourne `None`). | Critique | 4 |
| MF-02 | `mmv/vyrola/video_engines/fastmetal.py` | `find_repo()`, `find_venv_python()`, `find_local_models()`, `_resolve_model_root()` ignorent `~/AI-ENGINES/FastVideo` et `~/AI-ENGINES/models/fastmetal`. | Critique | 4 |
| MF-03 | `mmv/vyrola/video_engines/fastmetal.py` | `_resolve_model_root()` ne scanne qu'un seul dossier racine et `find_local_models()` ne vérifie pas la présence de vrais fichiers de poids (`mlx_dit.safetensors`, `mlx_dit.json`, `text_encoder/`, `tokenizer/`). | Critique | 4 |
| MF-04 | `mmv/vyrola/video_engines/fastmetal.py` | `detect()` marque `installed=True, running=True` même quand `models == []` ou quand le test d'import échoue (`OSError`/`SubprocessError`). | Haute | 4 |
| MF-05 | `mmv/vyrola/video_engines/fastmetal.py` | `SUPPORTED_MODELS` affiche la taille du DiT seul (`1.4`/`4.9`/`14.0` Go) au lieu du poids disque complet (`13.40`/`19.52`/`~40` Go avec `text_encoder` UMT5-XXL ~11,36 Go). | Haute | 4 |
| MF-06 | `mmv/vyrola/video_engines/fastmetal.py` | `build_command()` ignore `request.resolution`/aspect ratio et, pour `mlx_wan22_generate.py` (5B), omet `--height`, `--width`, `--num-frames`, `--fps`, `--decode-backend`, `--metrics-json`, `--prompt-cache`, `--compile`, `--fast` et ne vérifie pas la divisibilité par 32 / `num_frames % 4 == 1`. | Critique | 4 |
| MF-07 | `mmv/vyrola/video_engines/fastmetal.py` | Aucune variable `HF_HUB_OFFLINE=1` passée lorsque les poids sont présents localement (risque de téléchargement silencieux via `snapshot_download`). | Haute | 4 |
| MF-08 | `mmv/vyrola/video_engines/fastmetal.py` | Import `shutil` inutilisé ; aucune détection ni filtrage des warnings macOS `objc[...]: Class ... is implemented in both` (OpenCV vs PyAV). | Moyenne | 4 |
| MF-09 | `mmv/vyrola/video_engines/fastwan.py` | Même omission de `~/AI-ENGINES`, scan d'une seule racine, `installed=True, running=True` sans poids, et passage de `--image-path` sans vérifier `spec["kind"] == "ti2v"`. | Haute | 4 |
| MF-10 | `mmv/vyrola/video_engines/__init__.py` | `select_video_engine()` ignore `models == []`, la RAM/VRAM disponible et le besoin `i2v` (peut choisir FastMetal T2V-only avec 0 poids ou sur une image de référence). | Critique | 4 |
| MF-11 | `mmv/vyrola/video_engines/ffmpeg_motion.py:156,206` | `zoompan` omet `:s={width}x{height}:fps={fps}` (FFmpeg sort silencieusement en `1280×720@25` puis `scale=` déforme les formats `9:16`, `1:1`, `4:5` !) ; `generate()` ignore `width`/`height`. | Critique | 4 |
| MF-12 | `mmv/vyrola/video_engines/phosphene.py:308` | `_parse_resolution()` ignore les dimensions explicites `WxH` et les ratios `9:16`/`1:1`/`4:5` (toujours `16:9`) ; ne vérifie pas `models` non vide. | Haute | 4 |
| MF-13 | `mmv/vyrola/models_registry.py` | `_is_present_locally()` ignore `~/AI-ENGINES/...` et `VYROLA_FAST*`, ne vérifie pas les fichiers de poids ; tailles FastMetal sous-estimées (`1.4`/`4.9` Go) ; statut commercial `verify` alors que les cartes HF primaires déclarent `license: apache-2.0`. | Haute | 4 |
| MF-14 | `mmv/vyrola/smart_install.py` | Tailles sous-estimées, `fits_mem` faux sur `windows_amd`, double appel `detect()`, pas de sonde modèles Ollama ni de vérification d'intégrité/espace disque détaillé ni d'outils de réparation. | Haute | 4 |
| MF-15 | `mmv/nexora/engine.py` | `aggregate_status()` appelle `machine_profile()` sans `report` (`ram_gb=0`, `gpu={}` → machines Windows/Linux GPU classées CPU). | Haute | 4 |
| MF-16 | `mmv/nexora/resources.py` | `check_memory_budget()` compare uniquement à `ram * 0.85` sans vérifier `free_ram_gb()`. | Moyenne | 4 |
| MF-17 | `mmv/vyrola/diagnostics.py` | Ne détecte ni `~/AI-ENGINES/FastVideo`, ni les checkpoints FastMetal, ni `mlx` dans le venv isolé FastVideo, ni le doublon OpenCV/PyAV dans ce venv, ni `mflux` / `mlx_video` / `qwen_tts`. | Haute | 4 |
| MF-18 | `mmv/vyrola/benchmark.py` & `tools/validate-local-mac.sh:66-73` | Le script Mac et `benchmark.py` imposent une image de référence factice (`ref.png`) à `fastmetal` (T2V uniquement) ; `benchmark.py` ne sépare pas cold/cached, load/denoise/decode/rife ni `peak_mlx_gib` vs `peak_rss_mb`. | Haute | 4 |
| MF-19 | `mmv/vyrola/scenario.py` & `prompt_optimizer.py` | Pas de garde-fou d'orthographe exacte des marques (ex. `SITEVORYX` tronqué en `VORYX` par un LLM ou dans le prompt vidéo) ; `build_simple_scenario` injecte des phrases anglaises dans les scènes FR et tronque les prompts dans l'UI. | Haute | 4–6 |
| MF-20 | `webapp/vyrola_routes.py:1007-1055` | `scene_render` ne vérifie pas l'existence et la taille (>0) du fichier MP4 avant de marquer `done`, et ne transmet pas `width`/`height`/`aspect`/`mode`/`quality` à `GenerationRequest`. | Haute | 4 |
| MF-21 | Architecture FastMetal (M2) | Chaque scène relance un sous-processus Python qui recharge UMT5-XXL (~11,36 Go FP16/BF16, `cpu` en 5B) : ~90 s × N scènes (~450 s pour 5 scènes). Solution : pré-encodage batch en un seul chargement UMT5 écrivant le cache exact `~/.cache/fastvideo/prompt_embeds/`. | Critique | 5 |
| MF-22 | Chaîne vidéo hybride & texte | Absence de module `image_gen` local (`mflux` / `ComfyUI`), de planificateur hybride `hybrid_video` (T2V / T2I→I2V / image importée→I2V / animation caméra / clip existant), et de moteur `brand_text` (incrustations PNG/RGBA exactes + perspective d'écran) pour éviter le texte IA illisible. | Haute | 6 |
| MF-23 | `webapp/index.html`, `webapp/nexora.css`, `webapp/js/home.js` | Visuel invasif `hero-studio.webp` (femme au casque), barre/sidebar/modes non alignés sur la référence finale, descriptions de scènes tronquées (`slice(0, 120)`), aperçu non adaptatif (pas de cadre smartphone 9:16), pas de panneau export multi-plateformes dédié, pas de progressive live preview, pas de panneau expert replié par défaut. | Haute | 7–8 |
| MF-24 | `webapp/js/home.js` | Aucune génération d'image IA locale démontrée/déclenchable depuis l'UI, ni sélecteur de stratégie hybride, ni assistant d'installation graphique complet. | Haute | 7–9 |
| MF-25 | Projet démo `SITEVORYX` | Aucun générateur de projet de démonstration `SITEVORYX` complet (9:16, 16:9, 1:1, 4:5, narration FR, slogan exact, sous-titres, description, hashtags). | Moyenne | 6 & 10 |
| MF-26 | `webapp/vyrola_routes.py` / docs | Manque l'image de maquette officielle annoncée en §11 (non jointe à la requête utilisateur ; `docs/design/vyrola-mockup-phase5.png` est l'ancienne maquette). Résolu selon instruction utilisateur (`TERMINE SANS TARETER`) : refonte réalisée sur la spécification textuelle §11 ; comparaison pixel-exacte possible si l'image est fournie ultérieurement. | Résolu (spec §11) | 7 |
| MF-27 | `mmv/vyrola/brand_text.py` & `webapp/js/home.js` | `apply_overlays_ffmpeg` passait `overlay=0:0:shortest=1` avec un PNG 1 frame, tronquant une vidéo de `3.00 s` à `0.04 s` (1 frame) ; corrigé en `overlay=0:0:eof_action=repeat` avec test de régression vérifiant la durée `Duration: 00:00:02.0`. `line.slice(0, 120)` restant dans l'assemblage des sous-titres remplacé par `line.trim()`. | Haute | 10 |

