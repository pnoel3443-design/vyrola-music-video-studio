# VYROLA ULTIMATE — Rapport d'optimisation (Magic Smart AI Engine V2)

- **Date** : 17 décembre 2026
- **Branche** : `arena/339e66be-vyrola-music-video-studio`
- **Machine de référence de l'audit réel** : MacBook Air M2, 16 Go de mémoire unifiée, ARM64, `27 %` de RAM libre, `5 654 Mo` de swap.

> **Règle d'honnêteté** : ce document sépare strictement (1) les décisions **réellement produites par `plan_fastmetal_run()`**, (2) les temps **mesurés en direct sur le Mac M2 de l'utilisateur**, et (3) les chiffres **externes publiés par FastVideo**. Aucun nouveau chronométrage MLX n'a été exécuté depuis Arena (sandbox Linux CPU sans Apple Silicon).

## 1. Pourquoi l'audit réel a dépassé 16 minutes

Sur le brief `5 s` (`2 × 2,5 s`), `16:9`, `Auto`, `HD 720p` :
1. Le champ `resolution` envoyait `720p` au lieu de `auto`, forçant **`1280×704×61`**.
2. `FastMetal-5B-QAD` était choisi avec **`--compile`** et **sans `--fast` (RIFE 2×)** alors que le Mac était en pression mémoire critique (`27 %` libre, `5 654 Mo` de swap).
3. Le pré-encodeur batch UMT5 plantait à cause d'un décalage d'API avec `prompt_cache.py`, obligeant à recharger l'encodeur texte.
4. Résultat réel observé : **scène 1 = `476,6 s`**, génération totale **`> 16 min` incomplète**.

## 2. Planification adaptative FastMetal V2 (`plan_fastmetal_run`)

Sorties **exactes** de `mmv.vyrola.video_engines.fastmetal.plan_fastmetal_run()` mesurées en Python dans `.venv` (`seconds=2.5`, `aspect="16:9"`, `decode_backend="taehv"`) :

| Profil matériel & pression simulée | Modèles locaux | Mode | Résolution demandée | Modèle choisi | Résolution native | RIFE 2× (`--fast`) | `--compile` |
|---|---|---|---|---|---|---|---|
| Mac 16 Go critique (`27 %` / `5 654 Mo` swap) | `1.3B + 5B` | `auto` | `auto` | `fastmetal_1_3b` | `640×352` (`61f@24`) | **Oui** (`2×`) | **Non** |
| Mac 16 Go critique (`27 %` / `5 654 Mo` swap) | `1.3B + 5B` | `turbo` | `720p` | `fastmetal_1_3b` | `640×352` (`61f@24`) | **Oui** (`2×`) | **Non** |
| Mac 16 Go critique (`27 %` / `5 654 Mo` swap) | `1.3B + 5B` | `express` | `auto` | `fastmetal_1_3b` | `640×352` (`61f@24`) | **Oui** (`2×`) | **Non** |
| Mac 16 Go critique (`27 %` / `5 654 Mo` swap) | `1.3B + 5B` | `premium` | `auto` | `fastmetal_5b` | `640×352` (`61f@24`) | Non | **Non** |
| Mac 16 Go élevé (`38 %` / `2 500 Mo` swap) | `1.3B + 5B` | `auto` | `auto` | `fastmetal_5b` | `832×480` (`61f@24`) | **Oui** (`2×`) | **Non** |
| Mac 16 Go normal (`60 %` / `200 Mo` swap) | `1.3B + 5B` | `auto` | `auto` | `fastmetal_5b` | `832×480` (`61f@24`) | **Oui** (`2×`) | Oui |
| Mac 16 Go normal (`60 %` / `200 Mo` swap) | `1.3B + 5B` | `turbo` | `auto` | `fastmetal_1_3b` | `640×352` (`61f@24`) | **Oui** (`2×`) | Oui |
| Mac 16 Go normal (`60 %` / `200 Mo` swap) | `1.3B + 5B` | `premium` | `auto` | `fastmetal_5b` | `1280×704` (`61f@24`) | Non | Oui |
| Mac 24 Go normal (`65 %` / `100 Mo` swap) | `1.3B + 5B` | `auto` | `auto` | `fastmetal_5b` | `832×480` (`61f@24`) | **Oui** (`2×`) | Oui |
| Mac 24 Go normal (`65 %` / `100 Mo` swap) | `1.3B + 5B` | `premium` | `auto` | `fastmetal_5b` | `1280×704` (`61f@24`) | Non | Oui |
| Mac 36 Go normal (`70 %` / `0 Mo` swap) | `1.3B + 5B` | `cinema` | `auto` | `fastmetal_5b` | `1280×704` (`61f@24`) | Non | Oui |
| Mac 36 Go normal (`70 %` / `0 Mo` swap) | `1.3B + 5B + 14B` | `cinema` | `auto` | `fastmetal_14b` | `832×480` (`61f@24`) | Non | Oui |

> En pression critique avec `resolution="720p"`, `adjustments_fr` informe explicitement l'utilisateur que le rendu natif est abaissé à `640×352` et que l'export final mettra la vidéo à la résolution cible.
> Note : `--fast-spatial` n'est **jamais** activé automatiquement (très rapide — `12,2 s` sur M2 en `1.3B` — mais qualité visuelle floue confirmée par FastVideo et l'audit).

## 3. Mécanismes techniques ajoutés

1. **Détection de pression mémoire multi-OS (`mmv/nexora/resources.py`)** :
   - macOS : `vm_stat` + `sysctl -n vm.swapusage`.
   - Linux : `/proc/meminfo` (`MemAvailable`, `SwapTotal`, `SwapFree`).
   - Windows : `GlobalMemoryStatusEx` (`ullAvailExtendedVirtual` corrigé).
   - Niveaux `normal`, `elevated`, `critical` + `smart_ram_recommendation()`.
2. **Inspection des flags du script FastVideo (`inspect_script_flags`)** :
   - Vérifie les options réellement supportées par `mlx_wan22_generate.py` et `mlx_wan_prompt_to_video.py` avant d'assembler la ligne de commande, afin d'éviter un crash silencieux en cas de version différente.
   - `POST /api/vyrola/engines/fastmetal/plan` expose le plan avant lancement (utile pour l'UI et `tools/validate-local-mac.sh`).
3. **Correction du pré-encodeur batch UMT5 (`fastmetal_preencode.py`)** :
   - Aligné sur `hao-ai-lab/FastVideo/fastvideo/mlx_runtime/prompt_cache.py` :
     - `text_encoder_fingerprint(Path(model_root))` avec `Path` (`.resolve()`).
     - `save_prompt_cache(cache_path, embeds, fingerprint)` à **3 arguments exactement**.
     - Troncature `seq_len`, padding zéro vers `max_sequence_length`, conversion `bf16 → float32`, tenseur CPU contigu `(1, max_sequence_length, dim)`.
   - Permet de ne charger UMT5 qu'**une seule fois** pour toutes les scènes d'un storyboard via `POST /api/vyrola/engines/fastmetal/preencode` (avec `mode`).
   - `GET /api/vyrola/engines/fastmetal/cache` expose les statistiques en lecture seule de `~/.cache/fastvideo/prompt_embeds/`.
4. **Progression temps réel & arrêt propre** :
   - `generate()` lit les logs en continu et met à jour `active_job` à chaque jalon FastVideo (`[wan22 fast]`, `[5B] prompt encoded`, `[5B] DiT loaded`, `[5B refine]`, `denoise step i/n`, `[5B] decoded via`).
   - `GET /api/vyrola/engines/active-progress` est interrogé toutes les `1,5 s` par `home.js`.
   - `stop_all_active()` interrompt immédiatement le processus actif depuis `POST /api/vyrola/queue/{id}/cancel`.
5. **Estimation 3 niveaux (`mmv/vyrola/perf_profile.py`)** :
   - Séparation des mesures par bucket (modèle / résolution / mode / `run_kind` : `cold`, `warm`, `cached`) afin qu'une exécution lente `5B 1280×704` à froid ne pollue plus l'ETA d'un rendu `1.3B 640×352` à chaud.
6. **Gating strict T2V (`mmv/vyrola/hybrid_video.py`)** :
   - Comme les scripts MLX FastMetal sont **T2V uniquement** (aucun flag `--image`), une scène imposant strictement une image de référence est routée vers `ffmpeg_motion` plutôt que d'ignorer silencieusement l'image.
7. **Export V2 & recadrage intelligent (`mmv/vyrola/export.py`)** :
   - `fit="smart_crop"` (`detect_smart_crop_focus()`) suit le sujet décentré lors de la conversion `16:9 → 9:16` / `1:1` / `4:5`.
   - `probe_media()` vérifie résolution et flux audio/vidéo en sortie.

## 4. Rappel des temps de référence (gain attendu à vérifier sur le Mac M2)

- **Audit VYROLA avant correctif** (M2 16 Go, 5B `1280×704×61`, `--compile`, sans RIFE, swap `5 654 Mo`) : **`476,6 s` scène 1** (`> 16 min` incomplet).
- **Mesure directe FastMetal utilisateur** (même M2 16 Go, ~2 s) :
  - `1.3B TAEHV + RIFE` : **`35,7 s`** (soit un ordre de grandeur nettement plus rapide que `476,6 s`, **à confirmer sur 2,5 s en pression réelle avec `tools/validate-local-mac.sh`**).
  - `1.3B TAEHV` sans RIFE : **`56,8 s`**.
  - `5B 640×352` : **`127,6 s`**.
  - `5B 1280×704` : **`243,5 s`**.
- **Références externes FastVideo** (`apple_silicon_fast_mode.md` / blog FastMetal) :
  - M4 (`1.3B 480×832×81`) : `~90 s → ~35 s` avec `--fast` (+ `~1,4 s` RIFE, MS-SSIM `0,97`).
  - M4 Max 36 Go (`5B 1280×704×81`) : `151,42 s` (`9,34 GiB`) → `--fast` `47,24 s` (`7,97 GiB`).
  - M5 Air 24 Go (`5B 1280×704×81`) : `200,1 s` (`9,54 GiB`) → `--fast` `90,7 s` (`8,11 GiB`).
