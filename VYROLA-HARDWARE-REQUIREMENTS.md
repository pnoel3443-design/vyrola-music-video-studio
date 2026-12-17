# VYROLA — Prérequis matériels & Smart RAM (Phase 20 — 17 décembre 2026)

| Profil cible | OS | RAM / VRAM | Moteurs recommandés | Définition max recommandée | Statut de validation |
|---|---|---|---|---|---|
| **Bureau / Entrée de gamme (CPU)** | macOS / Windows / Linux | 4–8 Go RAM | FFmpeg (animatique, montage, export), Ollama 1B–3B | 480p–1080p (FFmpeg uniquement, pas d'IA vidéo) | `Validé réellement` (3,8 Go Linux) |
| **Mac Apple Silicon 16 Go** | macOS 14+ arm64 | 16 Go unifiés | FastMetal 1.3B / 5B (T2V), Phosphene LTX (externe), Ollama, `say` | 480p–720p (1 moteur lourd, déchargement auto) | `Implémenté mais non testé` |
| **Mac Apple Silicon 36 Go+** | macOS 14+ arm64 | 36+ Go unifiés | FastMetal 1.3B / 5B / 14B, Phosphene LTX, Ollama | 720p–1080p | `Implémenté mais non testé` |
| **PC NVIDIA 12–16 Go VRAM** | Linux ou Windows **WSL2** | 12–16 Go VRAM | FastWan 2.1 1.3B / QAD FP8 (sm89+), FastWan 2.2 5B, WanGP (natif) | 480p–704p | `Implémenté mais non testé` |
| **Station NVIDIA 24–32+ Go VRAM** | Linux ou Windows **WSL2** | 24–32+ Go VRAM | FastWan-QAD FP8/NVFP4, FastWan 2.2 5B, ComfyUI | 720p–1080p | `Implémenté mais non testé` |
| **PC AMD / Intel** | Windows / Linux | 8–16+ Go | WanGP (AMD RDNA 2–4), FFmpeg ; FastVideo ROCm expérimental | 480p–720p | `Implémenté mais non testé` |

## Règles Magic Smart RAM (`mmv/nexora/resources.py`)

- Détection RAM totale **et** libre (`/proc/meminfo`, `vm_stat`, `GlobalMemoryStatusEx`) + espace disque via `shutil.disk_usage` (compatible Windows).
- Si la RAM est inconnue (`<= 0`), refuse les charges > 4 Go au lieu d'autoriser aveuglément.
- Verrou exclusif `one_heavy_engine_at_a_time` / `heavy_engine_guard` avec rappel de déchargement automatique et `gc.collect()`.
- Paliers : `minimal` (< 8 Go), `low` (8–14 Go), `medium` (15–31 Go, auto-unload actif), `high` (32+ Go).
