# VYROLA — Rapport d'optimisation FastMetal & FLUX.2 (Lot B)

- **Date (UTC) :** 2026-12-18
- **Branche :** `arena/339e66be-vyrola-music-video-studio`
- **Base Lot A :** `8420e666549292896e357e6bad4da65a624eae0a`
- **Statut global :** Implémenté et validé sur protocole/CPU Linux ; **non exécuté sur MacBook Air M2 16 Go** dans ce bac à sable (aucun matériel Apple Silicon / MLX / Metal présent).

---

## 1. Rappel de la baseline MacBook Air M2 16 Go (fournie par l'utilisateur)

| Mesure | Configuration | Temps mesuré | Remarque d'honnêteté |
|---|---|---:|---|
| FLUX.2-klein-4B (4-bit) T2I | `1024×576`, 4 étapes, `--compute-precision float16` | **39,66 s** | `float16` déjà actif — **non compté comme nouveau gain** |
| FLUX.2-klein-4B (4-bit) Edit | `1024×576`, 4 étapes, `float16` | **71,39 s** (`72,90 s` sans `--low-ram`) | Débruitage ~66 s (`2,30–2,39 TFLOP/s`) |
| FastMetal 5B `--compile` | `1280×704×61` | **476,6 s** | Baseline antérieure |
| FastMetal 1.3B (~2 s) | Wan VAE / TAEHV / TAEHV+RIFE | **277,5 s / 56,8 s / 35,7 s** | Baseline antérieure |
| FastMetal 5B (~2 s) | `640×352` / `1280×704` | **127,6 s / 243,5 s** | Baseline antérieure |
| Essai Lot A (5 s, 2×2,5 s) | Natif `832×480` → `1280×720`, RIFE 2× ON | `5m55s → 3m28s` (`1,71×`, `-41,4 %`) | **NON un A/B strict** (scènes différentes) |

---

## 2. Optimisations FastMetal (Phase 2 — `MAGIC FASTMETAL TURBO ENGINE`)

### Ce qui a été ajouté (sans réécrire FastVideo)
1. **Worker persistant isolé JSON-lines** (`mmv/vyrola/video_engines/fastmetal_worker.py`) :
   - Exécuté directement dans le Python 3.12 isolé de FastVideo (`--serve`).
   - Commandes : `ping`, `status`, `generate`, `unload`, `cancel`, `shutdown`.
   - Réutilise le runtime Python/MLX/FastVideo déjà importé entre deux scènes consécutives (évite la ré-initialisation complète à chaque scène).
   - **Chorégraphie mémoire 16 Go** : sur `ram_gb < 32`, `keep_text_encoder_resident=False` (ne conserve jamais UMT5-XXL ~11,4 Go et DiT ~1,5–5,3 Go simultanément en mémoire). Le pré-encodage UMT5 reste délégué au processus court `fastmetal_preencode.py` (`~/.cache/fastvideo/prompt_embeds/`).
   - **Exclusion mutuelle** : appelle `magic_image_engine.release_for_heavy_video()` au démarrage sur `< 32 Go` RAM (et réciproquement `release_for_other_heavy_engine()` côté FLUX.2).
   - **Annulation réelle** : `start_new_session=True` + `os.killpg(..., SIGTERM/SIGKILL)` ; `fastmetal.stop_all_active()` stoppe aussi le worker persistant.
2. **Garde-fou double-RIFE** (`fastmetal.py` + `fastmetal_worker.py`) : si `already_interpolated=True`, `--fast` et `--fast-factor` sont supprimés pour empêcher une double interpolation involontaire.
3. **Parseur de durées d'étapes** (`fastmetal.parse_stage_timings`) : extrait `text_encoder_load`, `prompt_encode`, `dit_load`, `mlx_compile`, `denoise`, `vae_decode`, `rife`, `disk_write` depuis les journaux FastVideo.
4. **Comparateur local** (`fastmetal.compare_installed_models`, route `GET /api/vyrola/engines/fastmetal/models`) : compare 1.3B / 5B / 14B (taille, RAM minimale, licence Apache-2.0, présence locale, `supports_i2v_official=False`).
5. **Piste I2V expérimentale désactivée par défaut** : `experimental_i2v_first_frame` est refusé (`experimental_i2v_requires_explicit_opt_in`) sans `allow_experimental_i2v=True`. Non testé sur Mac M2.

### Comparaison 1.3B vs 5B vs 14B (spécifications officielles)

| Modèle | Script MLX | DiT | Total approx. | RAM min. | I2V officiel MLX | Licence |
|---|---|---:|---:|---:|---|---|
| `FastMetal-1.3B-QAD` | `mlx_wan21_generate.py` | ~1,5 Go | ~14 Go | 16 Go | **Non (T2V)** | Apache-2.0 |
| `FastMetal-5B-QAD` | `mlx_wan22_generate.py` | ~5,3 Go | ~19,5 Go | 16 Go | **Non (T2V)** | Apache-2.0 |
| `FastMetal-14B-QAD` | `mlx_wan21_generate.py` | ~14 Go | ~28 Go | 32–48 Go | **Non (T2V)** | Apache-2.0 |

*(Note critique conservée : le script 5B attend `--mlx-checkpoint`, `--text-encoder-root`, `--vae-root` — pas `--model-root`.)*

---

## 3. Optimisations FLUX.2 / MFLUX 0.24 (Phase 3 — `MAGIC IMAGE ENGINE`)

1. **Détection automatique du modèle préquantifié local** (`magic_image_engine.find_local_flux2_model`) :
   - Cherche prioritairement `VYROLA_MFLUX_MODEL_PATH`, `MFLUX_MODELS_DIR`, `~/AI-ENGINES/models/mflux/FLUX.2-klein-4B-mflux-4bit` (puis `8bit`, `mflux`, `vyrola-engines/models/mflux`).
   - Détecte automatiquement les dossiers préquantifiés (nom ou `config.json` `quantization_level`) et passe `model_path` + `quantize=None` (`effective_quantize=None`, `skip_requantize=True`) au worker `mflux_worker.py` afin d'éviter toute requantification inutile.
2. **Génération multi-plans cohérents** (`magic_image_engine.generate_consistent_shots`) : génère (ou réutilise) l'image maîtresse, pré-encode tous les prompts d'angles en lot, puis enchaîne les appels `FLUX.2 EDIT` groupés sur le même SHA-256 de référence.
3. **Verrous de sécurité & qualité** :
   - `Flux2KVCache` (`use_kv_cache`) : **désactivé par défaut** (`False`).
   - `early_exit_text_encoder` : **désactivé par défaut** (`False`).
   - `small_text_encoder` : **opt-in strict** (`False`).
   - `PREMIUM` et `CINEMA` : résolution native et `max_sequence_length=512` strictement préservés (`preserves_native_quality=True`).
   - `float16` : **appliqué uniquement au runtime** (jamais sur sauvegarde de poids ; jamais compté comme nouveau gain).
4. **Nouveautés MFLUX 0.24.0 (MIT) notées** : décodage VAE row-strip bf16 (~1,6 Go vs 7–14 Go à `1024×1024`, `#910`), `FLUX.2-small-decoder` (Apache-2.0, ~250 Mo, non téléchargé automatiquement sans validation), `mx.compile` désactivé sur M1/M2 de base.

---

## 4. Objectifs non garantis & validation à exécuter sur votre Mac M2

Les objectifs cibles mentionnés dans le cahier des charges (~1 min / 5 s vidéo IA, 10–20 s image simple, 20–30 s édition de référence sur M2 16 Go) **ne sont PAS prouvés ni garantis** à ce stade. La limite matérielle GPU du M2 (~2,3–2,4 TFLOP/s effectifs sur FLUX.2-klein-4B Edit) rend probable que le temps d'édition `1024×576` reste supérieur à 30 s sans réduction de résolution intermédiaire ou décodeur léger.

### Commandes exactes à lancer sur votre MacBook Air M2

```bash
cd /chemin/vers/vyrola-music-video-studio
# 1. Vérification sans téléchargement (détection modèles + IPC worker + encodeur VideoToolbox)
PYTHONPATH=. .venv/bin/python tools/bench-fastmetal-m2.py --dry-run

# 2. Benchmark strict A/B (1=froid, 2=tiède, 3=successif) à paramètres identiques
PYTHONPATH=. .venv/bin/python tools/bench-fastmetal-m2.py \
  --runs 3 --mode turbo --aspect 16:9 --seconds 5 --seed 42 \
  --out home/vyrola/profiles/m2-ab-turbo-5s.json
```
