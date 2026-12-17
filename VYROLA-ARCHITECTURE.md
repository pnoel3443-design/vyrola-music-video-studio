# VYROLA — Architecture technique (Phase 20 — 17 décembre 2026)

Statut global : `Validé réellement` (cœur local, API, FFmpeg, file, timeline, cinéma) · `Implémenté mais non testé` (exécution réelle des moteurs IA GPU/MLX, TTS OS et navigateur).

## 1. Principes directeurs

1. **Local-first, zéro abonnement imposé** : aucun service cloud payant n'est activé automatiquement ; aucun crédit ni clé API supporté par NEXORA.
2. **Préservation stricte de Mondo Music Video 1.12.6** : les 23 fichiers protégés de `mmv/protected_scheme.py` sont intacts (`check() == []`).
3. **Isolation des moteurs lourds** : FastVideo/FastWan et FastMetal tournent dans des `venv` Python séparés (évite les conflits `torch==2.12.0` / `transformers>=5.15.0`) ; Phosphene, WanGP et ComfyUI restent des processus externes.
4. **Honnêteté stricte** : l'animation caméra FFmpeg est toujours étiquetée `is_ai_video: false` ; aucune progression inventée ; aucun téléchargement automatique lourd.

## 2. Couches applicatives

```text
webapp/
  index.html, nexora.css, vyrola.css   # Shell rouge & noir (#nx-app) + Studio Pro (#nx-studio)
  js/home.js, magic.js, vyrola.js      # Flux débutant 3 étapes + Studio Pro Mondo
  js/timeline.js                       # Magic Timeline Pro dépliable (optionnelle)
  js/singers.js, scenario.js, i18n.js  # Chanteurs, scénarios, i18n EN/FR (273 clés)
  vyrola_routes.py                     # Routes FastAPI (4 groupes montés par mondo_web.py)

mmv/nexora/
  engine.py                            # Registre central unique (1 snapshot caché)
  resources.py                         # Magic Smart RAM (RAM/disque cross-platform, 1 moteur lourd)

mmv/vyrola/
  diagnostics.py                       # Magic Hardware Detection (CPU/RAM/disque/GPU/VRAM/WSL2)
  video_engines/
    base.py                            # Contrat VideoEngine (detect/load/unload/generate/progress/stop)
    __init__.py                        # Registre caché TTL 5s + 5 modes (EXPRESS/TURBO/PREMIUM/CINEMA/AUTO)
    fastmetal.py                       # Adaptateur FastMetal-QAD (Apple Silicon MLX, T2V)
    fastwan.py                         # Adaptateur FastWan / FastVideo (CUDA Linux/WSL2)
    phosphene.py                       # Adaptateur HTTP Phosphene (Mac MLX)
    wangp.py + wangp_bridge.py         # Bridge JSON sentinelle WanGP (Windows/Linux)
    ffmpeg_motion.py                   # Animation caméra FFmpeg + cartes storyboard Pillow
  scenario.py                          # Scénarios musicaux & non musicaux (build_simple_scenario)
  prompt_optimizer.py                  # Magic Prompt Optimizer (par moteur + Ollama optionnel)
  safety.py                            # Magic Safety (modération texte non désactivable)
  content_factory.py                   # Magic Content Factory (14 presets, sous-titres, hashtags)
  cache.py                             # Magic Cache (SHA-256 par type, purge sûre)
  characters.py                        # Magic Characters & décors récurrents (+ chanteurs)
  continuity.py                        # Continuité textuelle (explicitement visual_checked=False)
  render_queue.py                      # Magic Persistent Queue (worker séquentiel, priorités, reprise)
  timeline.py                          # Magic Timeline (6 pistes, cut/move/resize/lock/undo-redo)
  cinema.py                            # Magic Cinema Factory (1 fichier/scène, chargement paresseux)
  voice.py                             # Magic Voice (say, Windows SAPI, Piper --model, Kokoro) + lip-sync
  montage.py                           # Magic Montage (normalisation, xfade, adelay, SRT, générique)
  export.py + upscale.py               # Magic Upscale & Format Engine (4 ratios × 4 déf. × 3 cadrages, batch)
  models_registry.py + smart_install.py# Catalogue licences + plan d'installation ciblé + SHA-256
  benchmark.py + estimates.py          # Mesures réelles par étape + estimations per-second corrigées
  projects.py + image_direct.py        # Projets atomiques (undo/redo) + imports images Windows-safe
```

## 3. Stockage utilisateur (sous `Storage.home`)

- `vyrola/projects/` : projets + historique Undo/Redo
- `vyrola/images/` : originaux importés (jamais écrasés)
- `vyrola/renders/` : clips de scènes générés (MP4)
- `vyrola/narration/` : narrations & dialogues (WAV)
- `vyrola/exports/` : **dossier unique unifié** des montages et exports finaux (+ lecture rétrocompatible `exports/`)
- `vyrola/queue/`, `vyrola/timelines/`, `vyrola/cinema/<id>/scenes/`, `vyrola/cache/`, `vyrola/benchmarks/`
