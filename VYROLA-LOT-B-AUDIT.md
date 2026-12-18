# VYROLA ULTIMATE ULTRA TURBO — LOT B AUDIT TECHNIQUE (PHASE 1)

- **Date :** 2026-12-18 (UTC)
- **Commit de référence (Lot A) :** `8420e666549292896e357e6bad4da65a624eae0a` (tag local de sauvegarde : `pre-lot-b-8420e66`)
- **Branche de travail :** `arena/339e66be-vyrola-music-video-studio` (`origin/main` intact à `936e5a0da04205f8736eb259719f8a056da212d5`)
- **Environnement d'audit :** sandbox Linux `x86_64`, 2 vCPUs, Python `3.11.2`, FFmpeg `imageio-ffmpeg n9.0.2`, **CPU uniquement** (aucun Apple Silicon, MLX, Metal, GPU CUDA/AMD/Intel, ni navigateur). Les mesures MacBook Air M2 16 Go proviennent exclusivement des retours réels de l'utilisateur et de la documentation officielle citée.

---

## 1. Analyse du retour réel MacBook Air M2 16 Go (Lot A)

- **Avant Lot A :** `5 min 55 s` (`355 s`) pour 5 s de vidéo IA.
- **Lot A :** `3 min 28 s` (`208 s`) — accélération observée **`1,71×`** (`-41,4 %`), 2 scènes × 2,5 s, génération native `832 × 480`, montage final `1280 × 720`, RIFE 2× activé.
- **Statut méthodologique :** **non A/B strict** (les scènes générées diffèrent entre les deux essais). Ne doit pas être vendu comme gain reproductible à paramètres identiques avant exécution de `tools/bench-fastmetal-m2.py`.
- **VideoToolbox :** affiché comme `detected` uniquement parce que `ffmpeg -encoders` le liste compilé ; `detect_hardware_encoders()` de Lot A ne faisait pas encore de test d'encodage runtime (`compiled_in_until_runtime_verified`).

---

## 2. Diagnostic exact des 14 défauts constatés

| # | Défaut constaté sur Mac M2 | Cause racine exacte dans `8420e66` | Correction Lot B |
| :-: | :--- | :--- | :--- |
| 1 | Deux voitures différentes entre les scènes | `FastMetal-5B-QAD` (`mlx_wan22_generate.py`) est **T2V uniquement** sur MLX (matrice officielle FastVideo). De plus `webapp/js/home.js` envoyait `needs_images: false`. | **Phase 4** : `continuity_pipeline.py` (image maîtresse → `FLUX.2 EDIT` angles → comparateur I2V réel → repli honnête animation caméra FFmpeg si aucun I2V validé n'est installé). |
| 2 | Jantes, phares, calandres et décors changent | Même cause (absence de conditionnement image-vers-vidéo) + pas de verrouillage explicite de référence projet dans l'étape 4. | **Phase 4** : verrouillage de références par projet (11 catégories) + `generate_consistent_shots()` groupé par SHA-256 de référence. |
| 3 | Plaque d'immatriculation déformée | `prompt_optimizer.py` n'injectait pas de directive anti-plaque pour `subject == "vehicle"`. | **Phase 7** : directive explicite `no license plate, clean empty bumper` + `negative_prompt` enrichi + case de contrôle dans la planche d'inspection. |
| 4 | Emblème présent malgré « sans logo » | Directive générique `no logos` insuffisante sur calandres/capots automobiles + absence de garde dans le prompt Ollama de `scenario.py`. | **Phase 7** : directive explicite `smooth unbranded grille, no emblem, no badge, no hood ornament` + `negative_prompt` + liste de contrôle visuelle. |
| 5 | Erreurs rédactionnelles dans le storyboard & reflets de lac dans un showroom | `scenario.py:678` appelait Ollama sans contraintes (`no_logo`, `no_people`, décor intérieur fermé, langue FR soignée) et sans post-nettoyage des hallucinations extérieures (lac/mer/forêt) ni corrections typographiques FR. | **Phase 7** : injection des contraintes dans le prompt Ollama + filtre post-génération (`is_indoor_setting`) + nettoyeur rédactionnel FR/EN. |
| 6 | Mouvement rapide (`fast dolly-in`) malgré « mouvement lent » | `prompt_optimizer.py:107` : `_SLOW_CAM_RE` exigeait `mouvement (?:de )?caméra lent`, ratant `mouvement lent` / `mouvements lents` / `plan lent` / `très lent`. `scenario.py:570` (`pub/hook`) utilisait `fast dolly-in`. | **Phase 7** : élargissement de `_SLOW_CAM_RE` + réécriture systématique des mouvements rapides dans `scenario.py` et `prompt_optimizer.py`. |
| 7 | Bandeau de progression chevauche l'en-tête | `webapp/nexora.css:2433` : `.nx-live-banner` utilisait `position: sticky; top: 0; z-index: 900;` alors que `.nx-topbar` est à `position: sticky; top: 0; z-index: 30; height: var(--nx-topbar-h);`. | **Phase 12** : `top: var(--nx-topbar-h); z-index: 28;` (et idem pour `.nx-live-banner-fixed` et `.nx-live-drawer` `z-index: 27`). |
| 8 | « estimation en cours » encore affiché après la fin | `webapp/js/home.js:2112` mettait `etaLabel = "estimation en cours…"` lorsque `eta_reliable` était `false` ; le bloc `finally` affichait `Terminé` mais réaffichait `Restant estimé : ${etaLabel}`. Idem dans `renderLiveProduction()`. | **Phase 12** : état terminal explicite `100 % · Temps total : MM:SS · Terminé`, suppression de « estimation en cours », `#nx-live-eta` mis à `00:00` / `Terminé`. |
| 9 | Changer de réseau social ne rafraîchit pas le contenu éditorial | `webapp/js/home.js` n'avait **aucun écouteur `change`** sur `#nx-publish-platform`. De plus la ligne 2350 donnait priorité à `state.langLayers.content` (souvent `fr` par défaut) sur `#nx-content-lang.value`. | **Phase 8 & 12** : écouteur `change` sur `#nx-publish-platform` et `#nx-content-lang` adossé à un cache persistant `(projet, plateforme, langue, version)` + protection contre l'écrasement d'éditions manuelles. |
| 10 | Hashtags incohérents ou mal traduits (`#ArgentRouge`, `#LuxusPersonnalisé`) | `publish_copy.py:349` conservait aveuglément les hashtags générés par Ollama ; `_TOPIC_TAGS` était incomplet hors FR/EN et aucun filtre anti-calque/anti-mélange de langues n'existait. | **Phase 8** : tables 12 langues complètes + validateur strict `_is_valid_hashtag_for_lang()` (rejet des hybrides DE/FR, paires de couleurs contradictoires, scripts étrangers, `#vyrola`). |
| 11 | Facebook absent | `PLATFORMS` dans `publish_copy.py` et `#nx-publish-platform` ne contenaient que 5 destinations (`youtube, tiktok, instagram, linkedin, x`). | **Phase 8** : passage aux **9 destinations** (`tiktok`, `youtube`, `youtube_shorts`, `instagram_reels`, `instagram_post`, `facebook_reels`, `facebook_post`, `linkedin`, `x`) avec alias rétrocompatibles. |
| 12 | Publication directe non visible | Aucun module de publication sociale ni bouton/modale « Publier » dans l'étape 4. | **Phase 9** : `social_publish.py` (coffre-fort de jetons OS, parcours 14 étapes, API officielles 2026 + mode assisté honnête) + bouton `#nx-publish-open-btn` et `openModal("publish")`. |
| 13 | Génération du storyboard sans indicateur de progression clair | `createStoryboard()` appelait `POST /api/vyrola/scenario/simple` de façon bloquante avec un simple texte statique. | **Phase 7 & 12** : exécution instrumentée en **6 étapes réelles** (`POST /api/vyrola/scenario/simple/start` + `GET /api/vyrola/scenario/simple/job/{id}`) + afficheur `#nx-sb-progress` (avec repli sur `/api/vyrola/scenario/simple`). |
| 14 | Filigrane : seul l'intitulé visible | `<details id="nx-wm-details">` fermé par défaut sans indicateur de statut ni chevron visible, sans upload direct de logo (et **sans support `.svg`** dans `watermark.py:59`). | **Phase 11 & 12** : badge d'état actif/inactif + chevron visible + ouverture automatique + upload direct PNG/SVG/JPG + support SVG dans `watermark.py` + évitement sous-titres/centre en mode `smart`/`floating`. |

---

## 3. Goulots d'étranglement réels identifiés (parcours bout-en-bout)

1. **Encodage texte UMT5-XXL (~11,36 Go)** sur `FastMetal` : chaque lancement CLI séparé recharge UMT5-XXL (~90 s/scène mesurées précédemment sur M2 pour 5B `fp16/cpu`, ~18–47 s sur M4 Max selon le billet officiel FastVideo).
2. **Rechargement DiT + initialisation MLX** entre scènes successives : `FastMetalEngine.generate()` lançait un nouveau sous-processus Python par scène.
3. **Double interpolation RIFE potentielle** et coût RIFE 2× sur 1.3B (signalé ~37,8 s sur des tests communautaires lorsque le débruitage est déjà court).
4. **Détection `FLUX.2-klein-4B-mflux-4bit`** : `magic_image_engine.py` ne scannait pas explicitement `~/AI-ENGINES/models/mflux/FLUX.2-klein-4B-mflux-4bit`, risquant une requantification ou un échec offline si `MFLUX_MODELS_DIR` n'était pas défini.
5. **Débruitage `FLUX.2-klein-4B` sur M2** : le M2 est limité en bande passante/TFLOP/s (~2,3–2,4 TFLOP/s effectifs ; T2I ~78,8 TFLOPs → ~39,7 s ; Edit ~157,8 TFLOPs → ~71,4 s). À résolution et étapes identiques, sans quantification/distillation supplémentaire, l'objectif 10–20 s T2I / 20–30 s Edit ne peut être approché qu'en réduisant les dimensions en modes rapides (`EXPRESS`/`TURBO`), jamais en réduisant silencieusement `PREMIUM`/`CINEMA`.
6. **Séparation `mflux_worker` ↔ `FastMetal` sur 16 Go** : garder les deux résidents provoquerait du swap massif ; libération mutuelle obligatoire sur ≤16 Go.

---

## 4. Câblage vérifié (boutons UI → modules)

- `#nx-create` → `POST /api/vyrola/scenario/simple/start` → `scenario.build_simple_scenario` + `prompt_optimizer` (6 étapes réelles).
- `#nx-start-creation` / `#nx-render-all` → `POST /api/vyrola/parallel/{pid}/run` → `ParallelRenderEngine` + `LiveProductionStore` + `StageProfiler`.
- `#nx-export-run` (≥2 formats) → `POST /api/vyrola/export/batch` → `export_multiformat_single_pass` (avec fallback HW vérifié à l'exécution).
- `#nx-publish-platform` / `#nx-content-lang` / `#nx-publish-gen-btn` → `POST /api/vyrola/publish-copy` (cache persistant 9 plateformes × 12 langues).
- `#nx-publish-open-btn` → `openModal("publish")` → `/api/vyrola/social/*` (14 étapes, direct OAuth ou assisté).
- `#nx-refs-btn` / `#nx-inspect-btn` / `#nx-refine-btn` → `reference_library`, `continuity_pipeline`, `parallel_engine.refine_scenes`.

---

## 5. Instrumentation ajoutée

Module `mmv/vyrola/profiler.py` (`StageProfiler`, `classify_run_kind` `cold|warm|successive`, `list_profiles`, `load_profile`) enregistrant chaque étape avec horloge réelle (`perf_counter`), RAM libre et variation de swap sous `home/vyrola/profiles/<run_id>.json` et `runs.jsonl`.
