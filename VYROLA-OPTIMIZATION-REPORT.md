# VYROLA ULTIMATE — Rapport d'optimisation des performances

- **Date** : 17 décembre 2026
- **Référence mesurée principale** : MacBook Air M2, 16 Go RAM unifiée, ARM64, macOS 26.5.1, FastMetal-1.3B-QAD (13,40 Go) et FastMetal-5B-QAD (19,52 Go).

> **Discipline de mesure** : les mesures ci-dessous distinguent strictement :
> 1. **Cache froid / nouveau prompt** vs **prompt déjà en cache** (`prompt_embeds`).
> 2. **Temps horloge total** (`wall_clock_seconds`) vs **temps interne** (`internal_total_seconds`).
> 3. **Pic MLX GPU actif** (`peak_mlx_gib`) vs **RAM totale macOS** (jamais confondus).
> 4. **Validé sur matériel réel** vs **implémenté & testé unitairement, en attente de mesure sur Mac M2 réel**.

---

## 1. Diagnostic du goulot d'étranglement principal (~90 s sur M2)

Mesures réelles utilisateur avant MISSION FINALE (33 frames @ 16 fps, `taehv`) :

| Modèle | Résolution | Condition | Encodage texte | Débruitage | Décodage TAEHV | Interne | Total horloge | Pic MLX |
|---|---|---|---:|---:|---:|---:|---:|---:|
| FastMetal-5B-QAD | `640×352` | Nouveau prompt (`fp16/cpu`) | **89,664 s** | 29,095 s | 2,281 s | 121,841 s | 127,55 s | 5,994 GiB |
| FastMetal-5B-QAD | `1280×704` | Nouveau prompt (`fp16/cpu`) | **91,288 s** | 138,474 s | 2,784 s | 236,312 s | 243,54 s | 7,514 GiB |
| FastMetal-1.3B-QAD | `640×352` | 1er run Wan VAE | *(inclus)* | *(inclus)* | — | — | 277,50 s | — |
| FastMetal-1.3B-QAD | `640×352` | Prompt caché + TAEHV | *(caché)* | *(inclus)* | — | — | 56,84 s | — |
| FastMetal-1.3B-QAD | `640×352` | Prompt caché + RIFE + TAEHV | *(caché)* | *(inclus)* | — | — | 35,73 s | — |
| FastMetal-1.3B-QAD | `640×352` | Fast Spatial + RIFE + TAEHV | *(caché)* | *(inclus)* | — | — | 12,24 s *(❌ qualité dégradée)* | — |
| FastMetal-1.3B-QAD | `640×352` | REFINE + TAEHV | *(caché)* | *(inclus)* | — | — | 45,60 s *(⚠️ gain non probant)* | — |

**Cause racine vérifiée dans le code source upstream `hao-ai-lab/FastVideo`** :
1. Chaque exécution CLI lance un nouveau sous-processus Python qui recharge les ~11,36 Go de poids **UMT5-XXL** (`text_encoder/*.safetensors`) depuis le SSD.
2. En 5B (`mlx_wan22_generate.py`), UMT5-XXL est exécuté par défaut en **`fp16` sur `cpu`** (validé upstream pour parité numérique et éviter le dépassement mémoire MPS, PR #1802).
3. Sur un projet de 5 scènes, cela impose **5 × ~90 s = ~450 s** d'encodage texte avant même le débruitage.
4. De plus, `mlx_wan22_generate.py` et `mlx_wan_prompt_to_video.py` disposent déjà d'un cache persistant d'embeddings (`~/.cache/fastvideo/prompt_embeds/`, géré par `fastvideo/mlx_runtime/prompt_cache.py`).

---

## 2. Optimisations implémentées en Phase 5

| Optimisation | Fichier | Effet attendu | Statut |
|---|---|---|---|
| **Pré-encodage batch UMT5-XXL** | `mmv/vyrola/video_engines/fastmetal_preencode.py` | Charge UMT5-XXL **une seule fois** pour les N scènes non cachées, écrit les `.npy` + `.npy.json` exacts (`wan22_<digest32>.npy` en `fp16` pour 5B, `<digest32>.npy` `bf16→fp32` pour 1.3B/14B) via `fastvideo.mlx_runtime.prompt_cache`, puis libère totalement la RAM en quittant le sous-processus avant MLX DiT. **Aucun remplacement par un encodeur incompatible.** | *Implémenté, câblé dans `/queue/{id}/start` & `/engines/fastmetal/preencode` — **en attente de mesure sur Mac M2 réel*** |
| **Correction CLI upstream 5B** | `mmv/vyrola/video_engines/fastmetal.py` | Utilise `--mlx-checkpoint`, `--text-encoder-root`, `--vae-root`, `--decode-backend taehv`, `--prompt-cache`, `--compile`, `--metrics-json`, `HF_HUB_OFFLINE=1`. | *Testé unitairement (Linux) — à valider sur Mac réel* |
| **TAEHV par défaut** | `mmv/vyrola/video_engines/fastmetal.py` | Décodage latent ~2,3 s au lieu de ~200 s (Wan VAE). | *Validé sur M2 (CLI)* |
| **RIFE (`--fast`) uniquement en `TURBO`** | `mmv/vyrola/video_engines/fastmetal.py` | Réduit le temps de débruitage en divisant le nombre de frames générées (MS-SSIM ~0,97). Désactivé en `PREMIUM`/`CINEMA`. | *Option câblée* |
| **`Fast Spatial` & `REFINE` OFF par défaut** | `mmv/vyrola/video_engines/fastmetal.py` | Évite la perte de qualité sévère de `--fast-spatial` et le surcoût sans gain probant de `--refine`. Reste activable uniquement en mode expert. | *Implémenté & testé* |
| **Alignement grille + palier matériel** | `mmv/vyrola/video_engines/fastmetal.py` | Largeur/hauteur multiples de **32**, `num_frames % 4 == 1`, plafond adapté à 16 Go **sans brider** les Mac 24–128+ Go ni les PC GPU. | *Testé unitairement* |
| **Mode subprocess encode (1.3B sur 16 Go)** | `mmv/vyrola/video_engines/fastmetal.py` | Passe `--prompt-encode-mode subprocess` sur Mac < 20 Go pour libérer PyTorch/UMT5 avant MLX DiT. | *Testé unitairement* |
| **Cache étendu (`embedding`, `metrics`)** | `mmv/vyrola/cache.py` | Ajout des catégories `embedding` et `metrics` + inspection lecture seule de `~/.cache/fastvideo/prompt_embeds/`. | *Testé réellement* |
| **Profil de performance persistant** | `mmv/vyrola/perf_profile.py` | Enregistre les vraies mesures dans `perf-profile.json`, en séparant `new_prompt` et `cached_prompt`, médiane/min/max. Ne fabrique jamais d'estimation à 0 échantillon. | *Testé réellement* |
| **FFmpeg `zoompan` optimisé & non déformé** | `mmv/vyrola/video_engines/ffmpeg_motion.py` | Ajout de `:s={width}x{height}:fps={fps}` et supersampling maîtrisé (`1.5×` ≤ 720p, `1.15×` > 720p au lieu de `2×`). | *Testé réellement* |

---

## 3. Ce qui a été volontairement écarté (pour ne pas casser le produit)

- **Remplacer UMT5-XXL par un encodeur plus petit (T5-base / CLIP / Qwen)** : **interdit** — les poids DiT de Wan 2.1/2.2 sont conditionnés sur l'espace d'embeddings exact d'UMT5-XXL ; un autre encodeur produirait du bruit incohérent.
- **Fusionner les poids de deux modèles incompatibles** : **interdit**.
- **Forcer `fast-spatial` par défaut** : **écarté** (qualité jugée insuffisante sur M2).
- **Lancer deux moteurs IA lourds en parallèle** : **interdit** sur 16 Go (verrou `one_heavy_engine_at_a_time` + vérification `free_ram_gb()`).
- **Annoncer un temps « prompt caché » comme un temps « nouveau prompt »** : **interdit** (`parse_fastmetal_metrics` et `perf_profile` étiquettent systématiquement `run_kind`).

---

## 4. Protocole de mesure sur Mac M2 réel (à exécuter localement)

1. Lancer `./tools/validate-local-mac.sh` (détecte automatiquement `~/AI-ENGINES/models/fastmetal/FastMetal-5B-QAD` et `1.3B-QAD`).
2. Pour comparer **nouveau prompt** vs **prompt caché** :
   ```bash
   VYROLA_BENCH_SECOND_RUN=1 ./tools/validate-local-mac.sh
   ```
3. Pour tester le **pré-encodage batch** sur les 5 scènes SITEVORYX :
   - Appeler `POST /api/vyrola/engines/fastmetal/preencode` (ou démarrer directement `POST /api/vyrola/queue/{project_id}/start`).
   - Consulter `GET /api/vyrola/performance/profile` pour lire les médianes réelles séparées par `run_kind`.
