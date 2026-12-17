# VYROLA — Rapport de tests (Phase 20 — 17 décembre 2026)

## 1. Tests réellement exécutés dans Arena (`Validé réellement`)

| Suite / Vérification | Résultat | Temps |
|---|---|---|
| `mmv.protected_scheme.check()` | `[]` (23 fichiers, 7 textes, 3 comportements intacts) | < 0,1 s |
| `node --check` sur 9 fichiers JS (`home`, `magic`, `timeline`, `vyrola`, `singers`, `i18n`, `scenario`, `core`, `app`) | **9/9 OK** | 0,4 s |
| Parité i18n EN/FR & clés `data-i18n*` HTML | **273 EN / 273 FR, 0/174 manquante** | 0,1 s |
| `tests/test_vyrola_ultimate.py` (flux complet E2E MP4, sécurité, i18n, benchmark, batch export) | **Passé** (inclus dans les 73 tests ci-dessous) | — |
| `tests/test_vyrola_estimates.py`, `i18n`, `export`, `emotion`, `ollama`, `scenario`, `singers`, `api`, `phase2`, `phase3` | **71 passés, 2 ignorés, 0 échec** | 59,3 s |
| `tests/test_vyrola_phase5.py` (9 tests, incluant `test_nexora_registry_honest` mis à jour à 9 moteurs) | **9/9 passés** | 62,8 s |
| `tests/test_vyrola_e2e_phase3.py` (24 vérifications, wheel, FFmpeg, sous-suite non-régression 82 tests) + `tests/test_vyrola_e2e_phase4.py` (9 vérifications A–I : 10s, 15s, 30s, 9:16 1080p, continuité, reprise, packaging) | **2/2 passés (0 échec)** | 223,8 s |
| Benchmark réel FFmpeg 5 s 720p + montage + export | **OK** (3,542 s mur, 31,9 Mio RSS) | 3,7 s |
| Tests unitaires par phase (Phases 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18) | **Tous passés** | — |

## 2. Tests corrigés lors de la Phase 19

- `tests/test_vyrola_estimates.py` : aligné sur la facturation réelle à la seconde (`0.90 * 60.0 = 54.00`, corrigeant l'ancienne erreur ×4).
- `tests/test_vyrola_e2e_phase3.py` & `test_vyrola_e2e_phase4.py` : chemin `vyrola/exports/` unifié + suppression de la récursion infinie `pytest`-dans-`pytest` vers `phase4`/`phase5`.
- `tests/test_vyrola_phase5.py` : liste des 9 moteurs enregistrés (`fastmetal` et `fastwan` ajoutés).

## 3. Tests NON exécutés faute de matériel (`Implémenté mais non testé`)

Exécuter les scripts fournis sur les machines réelles :
- **macOS Apple Silicon** : `./tools/validate-local-mac.sh` (FastMetal MLX, Phosphene, `say` WAVE, détection Metal/RAM unifiée, benchmarks réels).
- **Windows 10/11** : `powershell -ExecutionPolicy Bypass -File tools\validate-local-windows.ps1` (install.bat, start.ps1, WanGP, chemins Windows, Windows SAPI, détection NVIDIA/AMD/Intel).
- **Linux / WSL2 NVIDIA CUDA** : test réel `FastWanEngine` avec venv isolé CUDA 12.6/13.0 et checkpoint `FastWan`.
- **Navigateur réel (Chromium/Playwright)** : rendu visuel interactif et drag/click UI (Chromium absent de la sandbox Arena).
