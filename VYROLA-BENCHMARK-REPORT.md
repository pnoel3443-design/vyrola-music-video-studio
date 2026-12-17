# VYROLA ULTIMATE — Rapport de benchmarks (MISSION FINALE)

> **Règle d'honnêteté** : aucun chiffre n'est inventé. Les mesures sandbox Linux CPU/FFmpeg et les mesures Mac M2 fournies par l'utilisateur sont strictement séparées.

## 1. Mesures RÉELLES sandbox Linux x86_64 (CPU, FFmpeg `9.0.2`)
- **Date** : 17 décembre 2026
- **Hôte** : `Linux-6.1.158+-x86_64-with-glibc2.36`, Python `3.11.2`, `ffmpeg-linux-x86_64-v9.0.2` (imageio-ffmpeg), 0 GPU.
- **Protocole** : clip `3.00 s` @ `24 fps` (`zoom_in`, `FFmpegMotionEngine`) + overlay PNG RGBA (`SITEVORYX` + titre + CTA) via `brand_text.apply_overlays_ffmpeg` (`0.2s–2.8s`, `eof_action=repeat`).

| Format | Résolution | Rendu clip | Taille clip | Composition overlay | Taille finale | Durée vérifiée | Dimensions OK |
|---|---|---|---|---|---|---|---|
| `9:16` | `720×1280` | **0.31 s** | `5 367 B` | **0.28 s** | `16 835 B` | `00:00:03.00` | ✅ |
| `16:9` | `1280×720` | **0.31 s** | `15 426 B` | **0.27 s** | `24 149 B` | `00:00:03.00` | ✅ |
| `4:5` | `720×900` | **0.22 s** | `4 821 B` | **0.20 s** | `16 491 B` | `00:00:03.00` | ✅ |
| `1:1` | `720×720` | **0.20 s** | `11 674 B` | **0.18 s** | `21 173 B` | `00:00:03.00` | ✅ |

- **Construction complète démo `SITEVORYX` (`9:16`, 5 scènes, `render_clips=True`)** : **0.78 s** (`5/5` aperçus générés, SRT `600 B`).
- **Clip long 10 s `1280×720` @ `24 fps` (avant/après suppression de `-loop 1`)** : `>120 s` (timeout) → **0.78 s** (`13 848 B`, `rc=0`).

## 2. Mesures de référence fournies par l'utilisateur — Mac M2 (16 Go RAM unifiée)
*(Non ré-exécutées dans le sandbox Linux ; le pic MLX `GiB` ne correspond pas à la RAM système totale.)*

| Modèle FastMetal | Résolution / frames | Variante | Wall-clock | Enc. texte UMT5 | Denoise | VAE / TAEHV | Pic MLX |
|---|---|---|---|---|---|---|---|
| `1.3B-QAD` (`13.40 Go`) | `640×352`, 33f @ 16fps | Wan VAE | `277.50 s` | — | — | — | — |
| `1.3B-QAD` | `640×352`, 33f @ 16fps | TAEHV (caché) | `56.84 s` | — | — | — | — |
| `1.3B-QAD` | `640×352`, 33f @ 16fps | RIFE + TAEHV | `35.73 s` | — | — | — | — |
| `1.3B-QAD` | `640×352`, 33f @ 16fps | Fast Spatial *(dégradé)* | `12.24 s` | — | — | — | — |
| `1.3B-QAD` | `640×352`, 33f @ 16fps | REFINE | `45.60 s` | — | — | — | — |
| `5B-QAD` (`19.52 Go`) | `640×352` | TAEHV | `127.55 s` | `89.664 s` | `29.095 s` | `2.281 s` | `5.994 GiB` |
| `5B-QAD` | `1280×704` | TAEHV | `243.54 s` | `91.288 s` | `138.474 s` | `2.784 s` | `7.514 GiB` |

## 3. Benchmarks à lancer en local
- Mac M2 : `./tools/validate-local-mac.sh` (puis `VYROLA_BENCH_SECOND_RUN=1 ./tools/validate-local-mac.sh` pour comparer `new_prompt` vs `cached_prompt` et le pré-encodage batch UMT5-XXL).
- Windows : `.\tools\validate-local-windows.ps1`.
