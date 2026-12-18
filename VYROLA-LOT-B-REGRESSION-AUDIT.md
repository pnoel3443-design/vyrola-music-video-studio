# VYROLA — Audit précis de la régression du LOT B (MacBook Air M2 16 Go)

**Date :** 2026-12-18  
**Branche :** `arena/339e66be-vyrola-music-video-studio` (`main` intact)  
**Commits comparés :**
- Lot A : `8420e666549292896e357e6bad4da65a624eae0a` (`Vyrola-Music-Video-Studio.zip`)
- Lot B initial : `613becc2f7499882e856fd231737b87001da08e4`
- Hotfix post-Lot-B : `5a5cc64` / `1bfec3d`
- Correctif U1 (ce lot) : câblage réel de `FastMetalWorkerClient`, profilage `StageProfiler`, repli Lot A explicite, vérification des sorties.

> **Avertissement méthodologique honnête :** Les trois relevés utilisateur sur MacBook Air M2 16 Go (`05:55` initial, `03:28` Lot A, `05:49` / `02:57` Lot B) **ne constituent pas des benchmarks A/B stricts à paramètres identiques** (les prompts, l’état du cache UMT5-XXL, les scènes et la pression mémoire pouvaient différer). Cet audit distingue strictement les **causes prouvées dans le code (`git diff 8420e66..613becc`)** des **facteurs probables à mesurer sur vrai matériel M2**.

---

## 1. Cause exacte de l’écart `05:49` vs `02:57` (deux chronomètres incohérents)

| Compteur | Valeur observée | Source dans le code | Ce qu’il mesurait réellement |
| --- | --- | --- | --- |
| Principal (`Temps écoulé`) | **`05:49` (`349 s`)** | `webapp/js/home.js` (`state.renderStartedAt = Date.now()`) | **Vrai temps total** depuis le clic sur *Générer / reprendre* (inclut la préparation et le pré-encodage batch). |
| Terminal (`Restant estimé : Terminé (…)`) | **`02:57` (`177 s`)** | `mmv/vyrola/live_production.py` (`LiveProductionStore._enrich() -> elapsed_s`) | **Uniquement le DAG parallèle**, démarré *après* la fin de `await /api/vyrola/engines/fastmetal/preencode`. |
| **Différence** | **`02:52` (`172 s`)** | Avant `live.start()` dans `webapp/vyrola_routes.py` | Pré-encodage batch UMT5-XXL (`fastmetal/preencode`) + synchronisation de file + contention mémoire ci-dessous. |

**Pourquoi ce bug n’apparaissait pas en Lot A (`8420e66`) :**  
Le décalage entre `state.renderStartedAt` et `live.start()` existait déjà en Lot A, mais l’interface restait bloquée sur `Restant estimé : estimation en cours…` en fin de rendu (défaut #8). En Lot B (`2191498`), `home.js` a corrigé le blocage en écrivant `Terminé (${fmtClock(liveRes.job.elapsed_s)})` dans `etaLabel` — sans supprimer le préfixe fixe `Restant estimé :` ni synchroniser `started_at` avec le clic initial. Les deux horloges désynchronisées sont alors devenues visibles côte à côte.

---

## 2. Causes exactes du ralentissement apparent en Lot B (`git diff 8420e66..613becc`)

### Cause A — Contention RAM MFLUX / `FLUX.2-klein-4B` activée involontairement *(prouvée dans le code)*
- Dans `webapp/js/home.js`, `renderAllScenes()` lançait déjà un appel **non attendu (`sans await`)** à `POST /api/vyrola/image-engine/preencode` dès que `promptsList.length >= 2`, **même quand `needs_images: false`** (vidéo IA directe FastMetal).
- **En Lot A (`8420e66`)**, `mmv/vyrola/magic_image_engine.py` (`preencode_prompts`) n’envoyait **pas** `model_path` (seulement `model_id: "flux2_klein_4b"`, `quantize: 4`, en mode `HF_HUB_OFFLINE=1`). Si le modèle n’était pas dans le cache Hugging Face par défaut, l’appel échouait ou s’arrêtait rapidement.
- **En Lot B (`9b9a6df`)**, l’ajout légitime de `find_local_flux2_model()` a trouvé `~/AI-ENGINES/models/mflux/FLUX.2-klein-4B-mflux-4bit` et transmis `"model_path"` (`quantize: None`) à `mflux_worker.py`. Or `mflux_worker.py:611` (`cmd == "preencode"`) appelle `self._ensure_loaded()`, qui instancie **`Flux2Klein` complet** (transformeur + VAE + encodeur texte Qwen3-4B) **en parallèle exact** de `fastmetal/preencode` (UMT5-XXL `~11,4 Go` sur CPU `fp16`).
- Sur un **MacBook Air M2 16 Go**, `~11,4 Go` (UMT5-XXL) + `~4–6 Go` (`FLUX.2-klein-4B` 4-bit) + macOS/navigateur dépassent 16 Go unifiés → forte pression mémoire et swap pendant toute la phase de `02:52`.

### Cause B — `FastMetalWorkerClient` n’était **pas** câblé dans `FastMetalEngine.generate()` *(prouvée)*
- `git diff 8420e66..613becc -- mmv/vyrola/video_engines/fastmetal.py` montre que `FastMetalEngine.generate()` n’a **pas** été modifié en Lot B (seulement 2 gardes `not opts.get("already_interpolated")` dans `build_command`, 2 fonctions utilitaires et l’arrêt dans `stop_all_active`).
- Un `grep` sur tout le dépôt confirme que `FastMetalWorkerClient` (créé en Lot B2) n’était appelé **que** par `stop_fastmetal_worker()`, `release_for_other_heavy_engine()` et les routes `/worker` / `/worker/stop` — **jamais** par `FastMetalEngine.generate()`.
- Chaque scène lançait donc encore un nouveau `subprocess.Popen` Python/MLX/FastVideo (3 processus séparés pour 2 scènes : 1 `fastmetal_preencode` + 2 `mlx_wan22_generate.py`).
- *Note d’honnêteté supplémentaire corrigée en U1 :* `fastmetal_worker.py:73` rapportait `"dit_resident": bool(self.loaded_model_root and self._runtime_cache)` alors que `_runtime_cache` ne contenait que le module script Python chargé. U1 sépare désormais strictement `runtime_warm` (interpréteur/modules/script en mémoire) et `dit_resident` (vrais poids en mémoire, uniquement si le script amont expose un hook persistant).

### Cause C — Miss de cache prompt UMT5-XXL *(prouvée dans `prompt_optimizer.py`)*
- Pour corriger les défauts #3, #4 et #5 (plaque, emblème, lac en showroom), `prompt_optimizer.py` a enrichi les directives textuelles positives (`completely unbranded smooth grille… strictly enclosed indoor architecture…`).
- Ces directives changent la chaîne de prompt par rapport au Lot A → **miss de cache 100 % garanti** dans `~/.cache/fastvideo/prompt_embeds/` au premier essai, obligeant à ré-encoder les 2 nouveaux prompts à froid sur CPU (`fp16`).

### Cause D — Découpage et pré-encodage redondants pour 5 s *(hérités de Lot A, corrigés en `5a5cc64`)*
- `home.js` forçait `targetScenes = Math.max(2, …)` même pour une vidéo de **5 s** → 2 scènes de 2,5 s (2 sous-processus T2V + pré-encodage batch + 2 voitures différentes).
- `fastmetal/preencode` était lancé même lorsque les prompts étaient identiques ou qu’il n’y avait qu’un seul prompt unique.
- `credits_text: state.projectTitle` était envoyé même avec `sans texte` → `montage.py` générait un carton noir supplémentaire de 2,5 s et cassait le `stream-copy`.
- `FastMetal-1.3B` (natif `16 fps`) recevait `24 fps` (+50 % d’images) quand le formulaire restait sur `24`.
- `StageProfiler` existait en Lot B1 mais n’était pas encore branché dans les routes de rendu (`parallel_run`, `scene_render`, `fastmetal/preencode`), empêchant de voir automatiquement la décomposition `pré-encodage / rendu / montage`.

---

## 3. Ce qui a été corrigé (et ce qui reste à mesurer sur M2)

| Élément | Statut | Commit / Module |
| --- | --- | --- |
| Horloge unique (`elapsed_s = prep_s + render_s`, suppression de `Restant estimé :` à l’arrivée) | Corrigé & testé | `5a5cc64` + U1 (`live_production.py`, `vyrola_routes.py`, `home.js`) |
| Arrêt du pré-encodage MFLUX parasite quand `needs_images === false` | Corrigé & testé | `5a5cc64` (`home.js`) |
| 1 seul plan continu par défaut pour `≤ 6 s` (`+ Ajouter` toujours disponible) | Corrigé & testé | `5a5cc64` (`home.js`) |
| Pré-encodage batch uniquement si `≥ 2` prompts distincts | Corrigé & testé | `5a5cc64` (`home.js`) |
| Câblage réel de `FastMetalWorkerClient` dans `FastMetalEngine.generate()` + repli automatique vers le sous-processus Lot A (`use_worker=False` / alias `fastmetal_lota`) | Corrigé & testé (subprocess réel en CI CPU-only ; à mesurer sur M2) | U1 (`fastmetal_worker.py`, `fastmetal.py`, `video_engines/__init__.py`) |
| Séparation honnête `runtime_warm` vs `dit_resident` + isolation `stdout` JSONL | Corrigé & testé | U1 (`fastmetal_worker.py`) |
| Câblage `StageProfiler` dans `fastmetal/preencode` et `parallel_run` (`h_image`, `h_video`, `h_chapter`, `h_assemble`) + sauvegarde JSON | Corrigé & testé | U1 (`vyrola_routes.py`, `live_production.py`) |
| Vérification des fichiers de sortie (`S1 != S2 != Final`, SHA-256, taille, durée) | Corrigé & testé | U1 (`vyrola_routes.py` `/verify-outputs`) |
| Mesure réelle des secondes gagnées sur MacBook Air M2 16 Go | **À exécuter sur Mac** (`tools/bench-fastmetal-m2.py`) | Aucun gain GPU n’est déclaré sans mesure réelle |
