# VYROLA UNIVERSAL AI ENGINE — Rapport technique (Option 1A + préparation Option 1B)

**Date :** 17 décembre 2026  
**Branche :** `arena/339e66be-vyrola-music-video-studio` *(branche `main` strictement intacte)*  
**Édition :** `Option 1A` (prioritaire, fonctionnelle) + `Option 1B` (architecture NVIDIA optionnelle prête)  
**Statut global :** Implémenté et vérifié sur CPU Linux (`pytest` complet + tests subprocess réels + vérification FFmpeg multi-scènes). **Non déclaré prêt commercialement** et **aucun gain GPU ni continuité visuelle déclarés validés** tant que les essais réels sur Mac M2 / NVIDIA / AMD et l'inspection visuelle humaine n'ont pas été effectués.

---

## 1. Principes garantis (100 % local, zéro coût caché)

- **Zéro entraînement payant**, **zéro serveur obligatoire**, **zéro abonnement**, **zéro crédit IA**, **zéro filigrane VYROLA imposé**.
- **Zéro téléchargement automatique :** aucun binaire ni poids lourd n'est téléchargé sans votre accord explicite et affichage préalable de la taille exacte.
- **Aucune refonte générale :** identité graphique NEON, logo, couleurs, barre latérale (13 éléments), bloc `#nx-studio` (`132 453` octets, SHA-256 `7e3cac9447d36284`), 12 langues (`358` clés chacune) et projets existants strictement conservés.
- **Moteur Lot A préservé comme repli :** `FastMetal` fonctionne par défaut via son worker persistant avec repli automatique sur le sous-processus Lot A (`subprocess_fallback_lota`), et l'utilisateur peut forcer `fastmetal_lota` (ou `engine_options.use_worker = false` / `VYROLA_FASTMETAL_WORKER=0`).

---

## 2. Résumé de l'audit & correctifs Lot B (Commit `U1`)

Voir l'audit détaillé dans **`VYROLA-LOT-B-REGRESSION-AUDIT.md`**. Points clés corrigés :

1. **Cause de `05:49` vs `02:57` :** `05:49` (`349 s`) mesurait clic → fin (`state.renderStartedAt`), tandis que `02:57` (`177 s`) ne mesurait que le DAG (`LiveProductionStore.elapsed_s`), après `02:52` (`172 s`) de pré-encodage hors DAG. Déjà unifié en `prep_s` / `render_s` / `elapsed_s` (`5a5cc64`), désormais couplé à **`StageProfiler`** (un fichier JSON par run dans `vyrola/profiles/<run_id>.json`).
2. **Contention RAM Lot B sur Mac 16 Go :** l'appel non attendu `POST /api/vyrola/image-engine/preencode` (déjà présent dans Lot A sans `model_path`) chargeait `Flux2Klein` complet (`mflux_worker.py:611`) en parallèle de `UMT5-XXL` (~11,4 Go CPU fp16) dès que `find_local_flux2_model` a trouvé `FLUX.2-klein-4B-mflux-4bit`. Désormais strictement conditionné à `needsImages === true` (uniquement en mode continuité avec génération d'images de référence).
3. **`FastMetalWorkerClient` réellement câblé :** dans Lot B, `FastMetalEngine.generate()` ne l'appelait jamais et lançait toujours un `subprocess.Popen`. Il est désormais câblé avec :
   - séparation honnête `runtime_warm` (Python/MLX/script chaud) vs `dit_resident` (`True` uniquement si le script expose `run_persistent` / `generate_cached`, `False` pour `mod.main()`),
   - isolation `proto_out = sys.stdout` (les bannières non-JSON ne cassent plus le JSONL),
   - drain `stderr` par thread daemon,
   - arrêt `stop()` sans deadlock (tue le groupe de processus sans attendre `self._lock`),
   - repli automatique sur le sous-processus Lot A (`subprocess_fallback_lota`) en cas d'échec/timeout.
4. **Vérification des sorties `S1`, `S2`, `Final` :** `h_video` et `h_assemble` enregistrent `sha256_12`, `bytes`, `duration_s`, `width`, `height`, exposés via `GET /api/vyrola/projects/{project_id}/verify-outputs` et `outputs_verified` dans `LiveProductionStore`.

---

## 3. Architecture `VYROLA UNIVERSAL AI ENGINE`

### 3.1 Nouveaux modules

| Fichier | Rôle | Licence |
|---|---|---|
| `mmv/vyrola/video_engines/sd_cpp.py` | **Option 1A :** adaptateur `stable-diffusion.cpp` (`sd-cli -M vid_gen -i <img_ref>`) pour `FastWan 2.2 TI2V-5B`, `Wan 2.2 TI2V-5B`, `Wan 2.2 I2V-A14B` — **vrai I2V & T2V multi-plateforme** | MIT (`sd.cpp`/`ggml`) + Apache-2.0 (poids) |
| `mmv/vyrola/video_engines/lightx2v.py` | **Option 1B (optionnel) :** adaptateur `ModelTC/LightX2V` pour GPU NVIDIA CUDA (FP8/INT8/NVFP4). Jamais installé automatiquement. | Apache-2.0 |
| `mmv/vyrola/video_engines/universal_engine.py` | Sélecteur automatique intelligent (`select_universal_engine`, `universal_engine_overview`) | Interne VYROLA |
| `tools/bench-universal-engine.py` | Harnais de benchmark reproductible (JSON, `gpu_executed: false` sur CPU) | Interne VYROLA |

### 3.2 Routes API ajoutées

- `GET /api/vyrola/universal-engine` — vue complète (sélection T2V/I2V, backends, actifs réutilisés, tailles exactes, licences).
- `POST /api/vyrola/universal-engine/select` — sélection pour un couple `(mode, priority, require_i2v, scene_count, duration_seconds)`.
- `GET /api/vyrola/engines/sd-cpp/status` — détection binaire, backends Metal/CUDA/Vulkan/CPU, poids scannés, plans de téléchargement Q4/Q5/Q8.
- `GET /api/vyrola/engines/lightx2v/status` — état du backend NVIDIA optionnel 1B.
- `GET /api/vyrola/projects/{project_id}/verify-outputs` — preuve d'intégrité (`S1`, `S2`, …, `Final` distincts, tailles, SHA-256, durée cumulée).

---

## 4. Matrice de sélection automatique selon le matériel

| Machine détectée | Texte → Vidéo (T2V) | Image → Vidéo / Continuité (I2V) | Chaîne de repli |
|---|---|---|---|
| **Mac Apple Silicon 16 Go+** | `fastmetal` (worker persistant) | `sd_cpp` (`FastWan 2.2 TI2V-5B`) | `fastmetal_lota` (T2V), `mlx_video`, `phosphene`, `ffmpeg_motion` *(honnêtement étiqueté sans IA)* |
| **Mac Apple Silicon 8 Go** | `ffmpeg_motion` | `ffmpeg_motion` | Pas de diffusion vidéo IA (évite le swap bloquant) |
| **Windows / Linux NVIDIA ≥ 12 Go VRAM** | `lightx2v` *(si installé)* → `sd_cpp` | `lightx2v` *(si installé)* → `sd_cpp` | `fastwan`, `wangp`, `ffmpeg_motion` |
| **Windows / Linux NVIDIA 6–8 Go VRAM** | `sd_cpp` (GGUF + `--offload-to-cpu`) | `sd_cpp` | `wangp`, `ffmpeg_motion` |
| **Windows / Linux AMD / Intel (Vulkan)** | `sd_cpp` (Vulkan + offload) | `sd_cpp` | `wangp`, `ffmpeg_motion` |
| **CPU seul / GPU < 6 Go** | `ffmpeg_motion` | `ffmpeg_motion` | Animation caméra FFmpeg (PAS vidéo IA) |

> **Règle absolue :** `FastMetal-QAD` MLX est strictement **T2V-only** et n'est **jamais** sélectionné pour un besoin `require_i2v=True` ou `priority="continuity"`.

---

## 5. Compatibilité Metal / CUDA / Vulkan (compilé vs vérifié)

> **Transparence :** dans ce bac à sable Linux CPU-only, aucun GPU Metal/CUDA/Vulkan n'a été exécuté. `detect_backends()` renvoie systématiquement `runtime_verified: false` tant qu'un rendu réel n'a pas réussi sur la machine cible.

- **Metal (Apple Silicon, `-DSD_METAL=ON`) :** supporté officiellement par `stable-diffusion.cpp`. **Avertissement amont (`docs/build.md`) :** les très grandes matrices peuvent être moins efficaces sur Metal que sous MLX ou CUDA — à mesurer sur votre Mac M2 face à FastMetal.
- **CUDA (NVIDIA Windows/Linux, `-DSD_CUDA=ON`) :** backend le plus mature pour `sd.cpp` (≥ 4 Go VRAM minimum doc ; ≥ 8 Go recommandé pour Wan 2.2 TI2V-5B avec `--offload-to-cpu`).
- **Vulkan (AMD Radeon / Intel Arc, `-DSD_VULKAN=ON`) :** supporté officiellement. **Avertissement amont (issue `#2009`) :** des crashs `SIGFPE` dans `ggml_conv_3d` ont été signalés sur certains builds post-`97d2990` en I2V `Wan 2.2 TI2V-5B` ; utilisez une release validée et testez un court clip avec `--offload-to-cpu --clip-on-cpu`.
- **Mémoire VAE Wan 2.2 (issue `#864`) :** le décodage VAE Wan 2.2 est gourmand ; les options `--offload-to-cpu`, `--vae-tiling`, `--vae-on-cpu` et `--tae` (TAEHV existant) sont exposées.

---

## 6. Réutilisation des modèles existants & tailles exactes à télécharger

### 6.1 Actifs déjà installés et réutilisés

- **`~/AI-ENGINES/models/mflux/FLUX.2-klein-4B-mflux-4bit` + MFLUX 0.24 :** réutilisé tel quel pour les images clés et `FLUX.2 EDIT` (continuité).
- **`FastMetal-1.3B-QAD` & `FastMetal-5B-QAD` :** réutilisés tels quels pour le T2V Apple Silicon (worker persistant + repli Lot A).
- **`TAEHV` / `taew` existant :** détecté automatiquement via `find_local_taew_super()` et réutilisable avec `--tae`.
- **`umt5-xxl-encoder-*.gguf` & `wan2.2_vae.safetensors` :** scannés automatiquement dans `~/AI-ENGINES/models/{sd-cpp,wan,text_encoders,vae}` et `~/ComfyUI/models`.
- **Limite honnête de réutilisation :** l'encodeur `text_encoder/model-00001-of-*.safetensors` (~11,4 Go) et le VAE `vae/diffusion_pytorch_model.safetensors` à l'intérieur de `FastMetal-5B-QAD` sont au format *diffusers/Hugging Face fragmenté*. `sd-cli` attend un `umT5-XXL` mono-fichier GGUF et `wan2.2_vae.safetensors` reconditionné Comfy. `scan_local_assets()` les signale explicitement dans `non_reusable_existing` sans supposer à tort leur compatibilité.

### 6.2 Taille exacte des composants additionnels (`Option 1A` — avant tout téléchargement)

*(Chiffres vérifiés sur les fiches officielles Hugging Face en décembre 2026 ; `0` octet téléchargé automatiquement.)*

| Composant | Fichier / Dépôt | Taille exacte | SHA-256 | Licence |
|---|---|---:|---|---|
| Runtime `sd-cli` | `leejet/stable-diffusion.cpp` (Releases) | `~0,03–0,08 Go` *(selon OS/GPU)* | — *(selon release)* | **MIT** |
| DiT vidéo 4 étapes (I2V+T2V) | `PatiPix/FastWan2.2-TI2V-5B-GGUF` → `FastWan2.2-TI2V-5B-Q6_K.gguf` | **`4,14 Go`** (`3,86 Gio` · `4 141 808 800 o`) | `219b7707993aab36...0cce172f` | **Apache-2.0** |
| VAE Wan 2.2 `16×16×4` | `Comfy-Org/Wan_2.2_ComfyUI_Repackaged` → `wan2.2_vae.safetensors` | **`1,41 Go`** (`1,31 Gio`) | `e40321bd36b97099...75fed156` | **Apache-2.0** |
| Encodeur texte *(recommandé min.)* | `city96/umt5-xxl-encoder-gguf` → `umt5-xxl-encoder-Q5_K_M.gguf` | **`4,15 Go`** (`3,86 Gio` · `4 145 878 880 o`) | `eaea358bb438c5d2...44ebd12ce` | **Apache-2.0** |
| *Encodeur texte (option compacte)* | *`umt5-xxl-encoder-Q4_K_M.gguf`* | *`3,66 Go` (`3,40 Gio` · `3 655 145 312 o`)* | *`17cf97a5bbbc60a6...67584a40`* | *Apache-2.0* |
| *Encodeur texte (haute précision)* | *`umt5-xxl-encoder-Q8_0.gguf`* | *`6,04 Go` (`5,63 Gio` · `6 043 068 256 o`)* | *`2521d4de0bf9e1cc...810be390`* | *Apache-2.0* |

**Totaux poids (hors binaire `sd-cli` ~`0,05 Go`) si aucun des 3 fichiers n'est déjà présent :**
- **Pack recommandé (`Q6_K` + `wan2.2_vae` + `umT5 Q5_K_M`) :** **`9,70 Go` (`9,03 Gio`)**
- **Pack compact (`Q6_K` + `wan2.2_vae` + `umT5 Q4_K_M`) :** **`9,21 Go` (`8,58 Gio`)**
- **Pack haute précision (`Q6_K` + `wan2.2_vae` + `umT5 Q8_0`) :** **`11,59 Go` (`10,79 Gio`)**
- *Si `wan2.2_vae.safetensors` est déjà présent : **−1,41 Go** (`8,29 Go` en pack recommandé).*

---

## 7. Licences commerciales vérifiées

- **Autorisées (usage commercial & vente unique OK) :** `FastVideo/FastMetal-QAD` (Apache-2.0), `TAEHV`/`taew2_2`/`rife-mlx` (MIT), `stable-diffusion.cpp`/`ggml` (MIT), `FastWan 2.2 TI2V-5B` (Apache-2.0), `Wan 2.2 TI2V-5B` & `A14B` (Apache-2.0), `umT5-XXL` (Apache-2.0), `ModelTC/LightX2V` (Apache-2.0), `FLUX.2-klein-4B` (Apache-2.0), `mflux` (MIT).
- **Conditionnelles / externes :** `LTX-2/2.5` (LTX-2 Community `< 10 M$` CA annuel), `WanGP` (§7.2 interdit l'emballage payant direct).
- **Exclues / bloquées :** `HunyuanVideo 1.5` (licence Tencent excluant UE, Royaume-Uni, Corée du Sud — `blocked: true` dans `models_registry.py`), `Kandinsky 6.0` (exclu par politique projet), `FLUX.2-klein-9B`/`FLUX.2-dev` (non-commercial), `ComfyUI`/`Piper` (GPL-3.0).

---

## 8. Continuité visuelle (`FLUX.2` + vrai I2V)

1. Lorsque l'utilisateur sélectionne **Priorité = Continuité** (avec ≥ 2 scènes ou des références verrouillées) et que `FLUX.2` est installé localement, `home.js` active `needs_images: true` et chaîne `reference_from_scene_id: "sc-001"` sur `sc-002..N` (avec les références verrouillées).
2. `h_image` génère les keyframes cohérentes via `generate_optimized()` (`FLUX.2` / `FLUX.2 EDIT`), puis `h_video` libère MFLUX (`release_for_heavy_video()`) avant de lancer le moteur vidéo.
3. `parallel_run` force `require_i2v=True` pour ces scènes → `resolve_engine` choisit **`sd_cpp`** (`FastWan 2.2 TI2V-5B`, `-M vid_gen -i <image_scène>`), **`lightx2v`** (NVIDIA), `mlx_video` ou `phosphene`.
4. Si aucun vrai moteur I2V n'est installé, le repli va **honnêtement** vers `ffmpeg_motion` (animation caméra de l'image FLUX.2, étiquetée **PAS vidéo IA**), jamais vers `FastMetal` T2V-only qui ignorerait l'image.

---

## 9. Benchmarks reproductibles

Exécuter sur CPU (surcharge de processus uniquement, `gpu_executed: false`) :

```bash
PYTHONPATH=. PATH="/tmp/vyrola-bin:$PATH" .venv/bin/python tools/bench-universal-engine.py --jobs 3 --out /tmp/bench-universal-cpu.json
```

**Résultat exécuté dans ce bac à sable Linux `x86_64` / Python 3.11.2 (`gpu_executed: false` — surcharge de processus et assemblage FFmpeg UNIQUEMENT, PAS de débit GPU) :**
- **Worker persistant vs sous-processus Lot A (3 jobs, délai d'import `mlx` simulé `0,12 s` + génération simulée `0,02 s`) :**
  - Sous-processus Lot A (`3` PIDs distincts) : **`0,5104 s`** (`[0.1706, 0.1705, 0.1692]`).
  - Worker persistant (`1` PID unique, `warm_runtime: [false, true, true]`) : **`0,2267 s`** (`[0.1510, 0.0213, 0.0213]`).
  - Surcharge processus/import évitée : **`0,2837 s`** *(sur un vrai Mac M2, la part évitée correspond uniquement au redémarrage Python/MLX et non au débruitage DiT tant que `mod.main()` ne conserve pas le DiT résident)*.
- **Sélecteur universel (8 profils matériels) :** **`0,152 ms`** — 8/8 décisions conformes à la matrice (§ 4).
- **Intégrité FFmpeg multi-scènes (2 clips `1,5 s` distincts `640×360 @ 24 fps`) :** assemblage **`0,038 s`** (`stream_copied: true`), `S1` (`5a3e8c95e664`) ≠ `S2` (`466f87d64f47`) ≠ `Final` (`b0815ae03f7b`), durée finale **`3,0 s`**, **`4 807` octets**.

Sur votre **MacBook Air M2 16 Go**, pour comparer rigoureusement (mêmes paramètres, même prompt, même graine) :
1. Lancer une génération avec `#nx-engine = fastmetal_lota` (sous-processus Lot A) et relever `vyrola/profiles/<run_id>.json`.
2. Relancer exactement le même prompt/résolution/durée avec `#nx-engine = fastmetal` (worker persistant) — cold puis warm — et comparer `elapsed_s`, `prep_s`, `render_s` et `stage_summary`.
3. Si vous autorisez ultérieurement le téléchargement de l'Option 1A (`9,70 Go`), comparer une scène `priority=continuity` via `sd_cpp` (`-M vid_gen -i`) en inspectant visuellement `S1`, `S2` et `Final`.
