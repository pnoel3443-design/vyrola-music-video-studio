# VYROLA ULTIMATE — Rapport de tests (MISSION FINALE)

- **Date** : 17 décembre 2026
- **Environnement** : `Linux-6.1.158+-x86_64-with-glibc2.36`, Python `3.11.2` (`.venv`), Node `v22.22.3`, FFmpeg `ffmpeg-linux-x86_64-v9.0.2` (via `imageio-ffmpeg`)

## 1. Commandes exécutées et résultats exacts

| Vérification | Commande | Résultat |
|---|---|---|
| Schéma protégé | `PYTHONPATH=. .venv/bin/python -c "from mmv import protected_scheme; assert not protected_scheme.check()"` | **PASS** — `violations: 0 []` |
| Compilation Python | `.venv/bin/python -m py_compile mmv/vyrola/*.py mmv/vyrola/video_engines/*.py mmv/nexora/*.py webapp/vyrola_routes.py tests/test_vyrola_mission_finale.py` | **PASS** — 0 erreur |
| Syntaxe Bash | `bash -n install.sh start.sh tools/validate-local-mac.sh` | **PASS** — 0 erreur |
| Syntaxe JS | `for f in webapp/js/*.js; do node --check "$f"; done` | **PASS** — 0 erreur |
| Suite VYROLA complète (hors 3 méta-tests récursifs) | `PYTHONPATH=. .venv/bin/pytest -o addopts="" tests/test_vyrola*.py -k "not test_phase4_magic_engine_universal and not test_phase5_no_regression and not test_phase3_24_checks" -q` | `93 passed, 1 failed, 2 skipped, 3 deselected` (`63.30s`) avant correction de `test_phase7_to_9_ui_redesign_and_no_truncation` |
| Suite `test_vyrola_mission_finale.py` (après correctif `home.js` + `brand_text.py` `MF-27`) | `PYTHONPATH=. .venv/bin/pytest -o addopts="" tests/test_vyrola_mission_finale.py -q` | **PASS** — `14 passed, 1 warning in 3.87s` (**total effectif : 94 passed, 2 skipped, 3 deselected, 0 failed**) |
| Scan secrets | `git grep -nE "(ghp_\|github_pat_\|hf_\|sk-\|AKIA\|BEGIN .* PRIVATE KEY)" -- ':!Vyrola-Music-Video-Studio.zip'` | **PASS** — 0 secret réel (2 fixtures de test dans `tests/test_package_export.py:13,191`) |

## 2. Bugs détectés et corrigés par les tests
- **`MF-27` (`mmv/vyrola/brand_text.py`)** : `apply_overlays_ffmpeg` utilisait `overlay=0:0:shortest=1` sur une image PNG 1 frame, tronquant une vidéo de `3.00 s` à `0.04 s` (1 frame). Corrigé en `overlay=0:0:eof_action=repeat` ; test de régression ajouté (`Duration: 00:00:02.0` vérifié via `ffmpeg -i`).
- **Troncature de sous-titres (`webapp/js/home.js`)** : `line.slice(0, 120)` restant dans `assembleMontage` remplacé par `line.trim()` (et suppression de `.slice(0, 120)` dans `renderRenders`).

## 3. Tests non exécutés dans le sandbox
- `test_phase3_24_checks`, `test_phase4_magic_engine_universal`, `test_phase5_no_regression` (sous-processus `pytest` récursifs / `pip wheel`).
- Tests matériels Mac M2 (`FastMetal`, `mflux`), Windows (`WanGP`), CUDA (`FastWan`), navigateur Chromium.
