# VYROLA — Intégration des moteurs IA (Phase 20 — 17 décembre 2026)

| Moteur | ID | Rôle | Lourd | OS / GPU | Statut dans Arena |
|---|---|---|---|---|---|
| **FFmpeg Motion** | `ffmpeg_motion` | Montage + animation caméra (`is_ai_video=False`) | Non | Tous OS | `Validé réellement` |
| **FastMetal-QAD** | `fastmetal` | Vidéo IA T2V (MLX) | Oui | macOS 14+ Apple Silicon 16 Go+ | `Non compatible` ici / `Implémenté mais non testé` |
| **FastWan / FastVideo** | `fastwan` | Vidéo IA T2V/TI2V (CUDA) | Oui | Linux / Windows WSL2 NVIDIA 12 Go+ | `Non compatible` ici / `Implémenté mais non testé` |
| **Phosphene** | `phosphene` | Studio vidéo IA externe (MLX) | Oui | macOS Apple Silicon | `Non compatible` ici / `Implémenté mais non testé` |
| **WanGP** | `wangp` | Bridge vidéo IA externe | Oui | Windows / Linux NVIDIA-AMD | `Non compatible` ici / `Implémenté mais non testé` |
| **Ollama** | `ollama` | Écriture scénarios / prompts | Non | Tous OS | `Implémenté mais non testé` (absent ici) |
| **ComfyUI** | `comfyui` | Images / workflows externes (GPL-3.0) | Oui | Tous OS (API `127.0.0.1:8188`) | `Implémenté mais non testé` (hors ligne ici) |
| **Magic Voice** | `voice` | TTS (`say`, SAPI, Piper, Kokoro) | Non | Selon OS / binaire | `Implémenté mais non testé` (absent ici) |
| **Magic Safety** | `safety` | Modération texte | Non | Tous OS | `Validé réellement` |

## Contrat unifié (`VideoEngine`)

Chaque adaptateur implémente `detect()`, `capabilities()`, `is_compatible()`, `load()`, `unload()`, `generate()`, `progress()`, `stop()`, `set_paused()`, `install_instructions()`.

- **Un seul snapshot caché** (`detect_all(ttl=5.0)`) appelé une fois par `mmv.nexora.engine.aggregate_status()` — supprime les 576 sondes réseau de la baseline.
- **Un seul moteur lourd à la fois** via `mmv.nexora.resources.heavy_engine_guard()` / `one_heavy_engine_at_a_time()`.
- **Refus honnête** : demander `engine="fastmetal"` ou `"fastwan"` sur une machine où il n'est pas installé renvoie HTTP `400` explicite sans jamais basculer silencieusement sur FFmpeg.
- **5 modes de création** (`EXPRESS`, `TURBO`, `PREMIUM`, `CINEMA`, `AUTO`) exposés via `GET /api/vyrola/engines` et `GET /api/vyrola/content/presets`.
