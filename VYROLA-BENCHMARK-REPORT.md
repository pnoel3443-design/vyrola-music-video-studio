# VYROLA ULTIMATE — Rapport de benchmarks (17 décembre 2026)

> **Règle d'honnêteté absolue** : aucun chiffre n'est inventé ni extrapolé. Les trois sources ci-dessous sont **strictement séparées** :
> - **Section A** : mesures **réelles** exécutées dans la sandbox Arena (Linux `x86_64`, CPU, `3,8 Go` RAM, `imageio-ffmpeg n9.0.2`).
> - **Section B** : mesures **réelles** relevées par l'utilisateur sur son MacBook Air M2 16 Go lors de l'audit.
> - **Section C** : mesures **externes** publiées par les auteurs amont (attribuées à leur source et à leur matériel).

## A. Mesures RÉELLES — Sandbox Arena (Linux `x86_64`, CPU, 17 décembre 2026)

- **Machine** : `Linux x86_64`, `3,8 Go` RAM (`3,52 Go` libre, pression `normal`, `0 Mo` swap), `17,7 Go` disque libre, pas de GPU, pas de `ffmpeg` système sur `$PATH`.
- **FFmpeg utilisé** : `imageio-ffmpeg` — `ffmpeg version n9.0.2-17-g2a571b6068-20260930` (Python `3.11.2`).
- **Source de test** : image synthétique `1280×720` (fond sombre + rectangle rouge décentré) ; clip `2,0 s` `24 fps` `libx264 ultrafast` + audio AAC silencieux pour les tests export / filigrane / viral.

### A.1 Pipeline `run_benchmark` (`ffmpeg_motion`, `5,0 s`, `1280×720`, montage + export)

| Étape | Temps mesuré | Détail |
|---|---:|---|
| Détection moteur (`detect_seconds`) | **`0,021 s`** | — |
| Rendu caméra (`render_seconds`) | **`0,490 s`** | `244,9 fps`, facteur temps réel `0,098` |
| Montage (`montage_seconds`) | **`0,874 s`** | — |
| Export (`export_seconds`) | **`0,598 s`** | `1280×720`, `24 fps`, `31 000 octets` (`0,03 Mo`) |
| **Temps total (`wall_clock_seconds`)** | **`1,983 s`** | `peak_rss_mb = 36,0 Mo` (`is_ai_video=False`) |

### A.2 Export multi-ratios `720p` avec `fit="smart_crop"` (`2,0 s`, `fast_preset=True`)

| Ratio | Temps mesuré | Résolution sondée (`probe_media`) | Taille sortie |
|---|---:|---|---:|
| `16:9` | **`0,325 s`** | `1280×720` | `7 185 octets` |
| `9:16` | **`0,352 s`** | `720×1280` | `9 910 octets` |
| `1:1` | **`0,188 s`** | `720×720` | `6 635 octets` |
| `4:5` | **`0,248 s`** | `720×900` | `8 541 octets` |

### A.3 Filigrane 5 modes (`apply_watermark`, `2,0 s` `1280×720`, `fast_preset=True`)

| Mode | Type de marque | Temps mesuré | Appliqué | Taille sortie |
|---|---|---:|---|---:|
| `fixed` | Logo PNG RGBA `128×64` | **`0,069 s`** | `True` | `3 742 octets` |
| `dynamic` | Texte `ACME STUDIO` | **`0,069 s`** | `True` | `5 898 octets` |
| `random` | Texte `ACME STUDIO` | **`0,062 s`** | `True` | `5 898 octets` |
| `floating` | Texte `ACME STUDIO` | **`0,054 s`** | `True` | `5 856 octets` |
| `smart` | Texte `ACME STUDIO` | **`0,095 s`** | `True` | `5 876 octets` |

### A.4 Analyse structurelle *Viral Recreate* (`2,0 s` `1280×720`)

| Opération | Temps mesuré | Résultat |
|---|---:|---|
| `analyze_reference_video()` | **`0,116 s`** | `shot_count=1`, `keyframes=1`, `aspect=16:9` |

## B. Mesures RÉELLES — Audit utilisateur MacBook Air M2 16 Go (avant correctifs V2)

- **Machine** : MacBook Air M2, `16 Go` de mémoire unifiée, `27 %` libre, `5 654 Mo` de swap.
- **Run VYROLA avant correctifs** (`5 s`, `2 × 2,5 s`, `16:9`, `Auto`, `HD 720p`, `FastMetal-5B` `1280×704×61`, `--compile`, sans RIFE) :
  - Scène 1 : **`476,6 s`** (`~7 min 57 s`)
  - Total 2 scènes : **`> 16 min` (incomplet)**
- **Runs directs FastMetal-QAD mesurés par l'utilisateur (`~2 s`)** :

| Configuration | Temps mesuré | Remarque visuelle |
|---|---:|---|
| `FastMetal-1.3B` + `Wan VAE` | **`277,5 s`** | Très lent à cause du VAE complet |
| `FastMetal-1.3B` + `TAEHV` | **`56,8 s`** | — |
| `FastMetal-1.3B` + `TAEHV` + `RIFE` (`--fast`) | **`35,7 s`** | Meilleur compromis vitesse/mémoire sur 16 Go |
| `FastMetal-1.3B` + `--fast-spatial` | **`12,2 s`** | Qualité jugée **faible** (flou) — **non utilisé par défaut** |
| `FastMetal-1.3B` + `--refine` | **`45,6 s`** | — |
| `FastMetal-5B` `640×352` | **`127,6 s`** | — |
| `FastMetal-5B` `1280×704` | **`243,5 s`** | — |

## C. Références EXTERNES publiées (non mesurées par VYROLA)

| Source | Matériel | Modèle / Réglage | Temps publié | Mémoire pic |
|---|---|---|---:|---:|
| FastVideo `apple_silicon_fast_mode.md` | Apple M4 | `1.3B 480×832×81` standard → `--fast` | `~90 s → ~35 s` (+ `~1,4 s` RIFE) | — (MS-SSIM `0,97`) |
| FastVideo blog FastMetal | M4 Max `36 Go` | `5B 1280×704×81` standard → `--fast` | `151,42 s → 47,24 s` | `9,34 GiB → 7,97 GiB` |
| FastVideo blog FastMetal | M5 Air `24 Go` | `5B 1280×704×81` standard → `--fast` | `200,1 s → 90,7 s` | `9,54 GiB → 8,11 GiB` |
| `modelfit.io` | M3 Max `64 Go` | `mlx-video` Wan 5B I2V plein | `96 min` | `57 Go` |

## D. Benchmarks NON exécutés dans Arena (à mesurer localement)

- Re-test du brief complet `2 × 2,5 s` voiture/showroom sur MacBook Air M2 16 Go avec **Magic Smart AI Engine V2** (`VYROLA_TEST_PREENCODE=1 VYROLA_BENCH_SECOND_RUN=1 bash tools/validate-local-mac.sh`).
- Gain réel du pré-encodage batch UMT5 (`fastmetal_preencode.py`) entre passe froide et passe chaude.
- Exécution `mflux` (`FLUX.2-klein-4B` `-q 4`/`-q 8` et `Z-Image-Turbo`) sur Apple Silicon.
- Exécution CUDA/Windows (`.\tools\validate-local-windows.ps1`).
