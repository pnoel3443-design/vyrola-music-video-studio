# VYROLA — Rapport Vitesse, LoRA, Windows+NVIDIA & Cloud optionnel

**Date :** 17 décembre 2026 *(horodatage UTC sandbox : 2026-12-18)*  
**Branche unique Arena :** `arena/339e66be-vyrola-music-video-studio`  
*(Remarque Règle 8 : la plateforme Arena impose de rester sur cette unique branche active ; les chantiers sont isolés par un tag de sauvegarde `pre-speed-lora-a67ae82` et 5 commits atomiques réversibles + tags `chantier-0-audit` à `chantier-4-cloud`.)*  
**Branche `main` :** **jamais modifiée** (`936e5a0da04205f8736eb259719f8a056da212d5`).  
**Téléchargements / entraînements / envois réseau effectués :** **0 octet téléchargé, 0 entraînement lancé, 0 donnée envoyée hors bac à sable.**

---

## 1. Résumé avant / après par plateforme *(honnêteté stricte)*

> **Aucune promesse de gain GPU (`×2`, `×3`, `×4`) n'est formulée sans mesure sur matériel réel.**  
> Le bac à sable est **Linux `x86_64`, Python 3.11.2, 3,8 Go RAM, CPU seul** (sans Mac Apple Silicon ni GPU NVIDIA ni poids de modèles).

| Plateforme | Moteur testé | Avant (`current`) | Après (`TURBO`) | Statut | Remarque |
|---|---|---|---|---|---|
| **Mac Apple Silicon 16 Go** *(FastMetal)* | Vidéo IA MLX | `non mesuré` *(réf. user : ~`4 min 15` pour 5 s `832×480` RIFE 2× export 720p)* | **`non mesuré`** | `non testé` ici | À mesurer sur votre Mac via `tools/bench-speed.py` |
| **Mac Apple Silicon 16 Go** *(VideoToolbox / `sd.cpp`)* | Encodage / I2V | **`non mesuré`** | **`non mesuré`** | `non testé` ici | À mesurer sur votre Mac |
| **Windows 11 + NVIDIA** *(FastWan / `sd.cpp` / WanGP / NVENC)* | Vidéo IA CUDA/Vulkan | **`non mesuré`** | **`non mesuré`** | `non testé` ici | GPU/VRAM non renseignés ; à mesurer via `bench-speed.py` |
| **Linux CPU sandbox** *(`ffmpeg_motion`, **PAS IA**)* | Animatique FFmpeg 5 s (3 runs, seed 42) | Médiane **`1,553 s`** *(cold `1,646`, warm `1,542`, succ `1,553` · `832×480` 24 fps)* | Médiane **`1,052 s`** *(cold `0,983`, warm `1,188`, succ `1,052` · `640×352` 16 fps)* | `testé réellement` *(CPU seul)* | `gpu_executed: false`. **Ne pas extrapoler vers un gain GPU IA.** |

*Fichiers générés :* `bench-results/baseline-linux-cpu-sandbox.json` (cold `1,777 s`, warm `1,687 s`, succ `1,755 s`), `bench-results/bench-speed-linux-cpu-sandbox.json`.

---

## 2. Tableau par étape (`text_encoder_load` → `disk_write`)

- **FastMetal (Mac) & FastWan (NVIDIA) :** **non mesuré** ici (parseurs et schéma unifié des 9 clés vérifiés par tests unitaires : `text_encoder_load`, `prompt_encode`, `dit_load`, `compile`, `denoise`, `vae_decode`, `rife`, `upscale`, `disk_write`).
- **Remarque :** l'ancien comparatif Lot A Mac M2 (`5m55s -> 3m28s`) n'était **pas** un A/B strict (scènes différentes) et n'est pas présenté comme gain validé.

---

## 3. Chantiers livrés, tags Git & tests `pytest`

| Chantier | Commit / Tag | Fichiers principaux créés ou modifiés | `pytest` complet après chantier |
|---|---|---|---|
| **Sauvegarde** | `a67ae82` · `pre-speed-lora-a67ae82` | État initial intact | `166 passed, 3 deselected` |
| **0 — Audit** | `31c87a8` · `chantier-0-audit` | `docs/LICENSES_AUDIT.md`, `docs/AUDIT_CHANTIER_0.md`, `bench-results/baseline-linux-cpu-sandbox.json`, `.env.example`, `.gitignore` | `166 passed` *(docs/baseline)* |
| **1 — Vitesse** | `9d4c12c` · `chantier-1-speed` | `fastmetal.py`, `fastwan.py`, `mlx_video.py`, `speed_segments.py`, `upscale.py`, `perf_profile.py`, `vyrola_routes.py`, `index.html`, `home.js`, 12 `locales/*.json`, `tools/bench-speed.py`, `tests/test_vyrola_speed.py` | **`174 passed, 3 deselected`** |
| **2 — LoRA** | `4f2c575` · `chantier-2-lora` | `models_registry.py`, `sd_cpp.py`, `fastwan.py`, `wangp.py`, `fastmetal.py`, `tools/lora/*` (8 fichiers), `docs/LORA_DATASET_GUIDE.md`, `vyrola_routes.py`, `home.js`, 12 locales, `tests/test_vyrola_lora.py` | **`179 passed, 3 deselected`** |
| **3 — Windows + NVIDIA** | `8f73e25` · `chantier-3-windows` | `platform_compat.py`, `diagnostics.py`, `engine_matrix.py`, `docs/INSTALL-MAC-WINDOWS.md`, `tools/validate-local-{mac.sh,windows.ps1}`, `vyrola_routes.py`, `home.js`, 12 locales, `tests/test_vyrola_platform_compat.py` | **`183 passed, 3 deselected`** |
| **4 — Cloud optionnel** | `chantier-4-cloud` | `cloud_render.py`, `docs/HOSTING_READINESS.md`, `VYROLA-SPEED-AND-LORA-REPORT.md`, `vyrola_routes.py`, `home.js`, 12 locales, `tests/test_vyrola_cloud.py` | **`185 passed, 3 deselected`** |

**Invariants préservés :**
- `mmv.protected_scheme.check() == []`.
- Bloc `#nx-studio` tail strictement identique : **`132 453` octets**, `sha256[:16] = 7e3cac9447d36284`.
- Aucun ID HTML existant renommé ou supprimé ; identité visuelle NEON, logo, palette et barre latérale intactes.
- Toutes les nouvelles options sont **désactivées par défaut** ou réglées sur une valeur sûre ; `PREMIUM` et `CINEMA` ne sont jamais dégradés.
- **12 langues actives vérifiées** (`fr, en, de, es, it, pt, nl, pl, ar, zh, ja, ko`) avec parité exacte des clés (**`376` clés** × 12) et `RTL` arabe intact.
- **Correction bug mineur (Chantier 1) :** `mlx_video.py` lisait `request.options`/`request.output_path` au lieu de `engine_options`/`output`.

---

## 4. Statut par plateforme (`testé / simulé / non testé`)

Voir le tableau complet (17 lignes) dans `docs/INSTALL-MAC-WINDOWS.md` et directement dans l'application (**Paramètres → 5. Compatibilité plateformes**). En résumé :
- **`testé` (Linux CPU) :** API Web, 12 locales, `ffmpeg_motion`, montage `-c copy`, Lanczos passe unique, logique `TURBO`/RIFE/garde `--compile`, découpe `> 3 s` + extraction dernière frame, `bench-speed.py`, `prepare_dataset.py` (manifeste `DROITS`, doublons, sombre, HTML), `caption_local.py` (blocage URL externe), gardes `train_wan_runpod.py`, `eval_lora.py`, `platform_compat`, chemins avec espaces/accents, `cloud_render` (OFF par défaut, masquage clés, consentement, reprise idempotente).
- **`simulé` :** construction de commandes et passerelles `FastMetal`, `FastWan`, `sd_cpp`, `WanGP`, `LightX2V`, injection LoRA, dispatch cloud RunPod.
- **`non testé` :** toute exécution réelle sur **Mac Apple Silicon** et **Windows 11 + NVIDIA** (GPU, MLX, Metal, CUDA, WSL2, VideoToolbox, NVENC, entraînement/inférence LoRA réel).

---

## 5. Risques & points d'attention

1. **Incompatibilité LoRA Wan 2.1 vs Wan 2.2 :** un LoRA entraîné sur Wan 2.1 ne se charge pas sur Wan 2.2. De plus, `kohya-ss/musubi-tuner v0.3.6` ne supporte **pas** `Wan 2.2 TI2V-5B` (utiliser `ostris/ai-toolkit` ou `DiffSynth-Studio`).
2. **LoRA sur Mac FastMetal-QAD :** les poids MLX quantifiés/distillés ne chargent pas de LoRA directement (`lora_supported: false`). Utiliser `sd_cpp` (non testé), Windows/NVIDIA, ou fusion+quantification hors ligne.
3. **Licences `à confirmer` / exclues (`docs/LICENSES_AUDIT.md`) :** `WanGP Community 2.0` interdit le service hébergé payant ; `MiniMax H3` et `HunyuanVideo 1.5` excluent l'UE ; `FLUX.2-klein-9B/dev` et `Qwen2.5-3B/72B` sont non commerciaux ; `LTX-2` exige `< 10 M$` CA ; `rife-mlx` poids, `OPP`, `RelayVSR`/`SeedVR2` sont `à confirmer`.
4. **Coûts & droits LoRA / Cloud :** ne jamais entraîner sans `DROITS` écrits ni lancer un `full` sans `ESSAI COURT`. Les tarifs RunPod affichés sont indicatifs. `docs/HOSTING_READINESS.md` n'est pas un avis juridique.
5. **Caveats hérités de `a67ae82` :** quelques octets/SHA-256 `umt5-xxl-encoder-gguf` et `wan22_vae` (`size_exact`) dans `sd_cpp.py` et `VYROLA-UNIVERSAL-AI-ENGINE.md` restent à revérifier avant téléchargement automatique.

---

## 6. Ce qu'il reste à faire par l'utilisateur (sur vos vraies machines)

### Sur votre Mac Apple Silicon
```bash
git pull origin arena/339e66be-vyrola-music-video-studio
./tools/validate-local-mac.sh
python tools/bench-speed.py --engine fastmetal --runs 3 --out bench-results/bench-speed-mac.json
# Ouvrez bench-results/bench-speed-mac.html pour inspecter visuellement Actuel vs TURBO
```

### Sur votre PC Windows 11 + NVIDIA *(si disponible)*
```powershell
git pull origin arena/339e66be-vyrola-music-video-studio
.\tools\validate-local-windows.ps1
python tools\bench-speed.py --engine auto --runs 3 --out bench-results\bench-speed-windows.json
# Ouvrez bench-results\bench-speed-windows.html
```

### Pour préparer le LoRA pilote « Style Vyrola » *(quand vous aurez vos 30–200 clips autorisés)*
1. Copiez vos clips dans `lora-datasets/showroom-raw/` et remplissez `dataset_manifest.json` (champ **`DROITS`** obligatoire).
2. Exécutez `prepare_dataset.py`, vérifiez `qc_report.html`, puis `caption_local.py` (Ollama local).
3. Testez l'estimation avant toute dépense : `python tools/lora/train_wan_runpod.py --base wan21_1_3b --mode short-test --target runpod --dry-run`.
4. Donnez votre validation explicite avant tout téléchargement de modèle, envoi vers RunPod ou entraînement.
