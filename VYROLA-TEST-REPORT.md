# VYROLA ULTIMATE — Rapport de tests (Refonte UI Premium Finale)

- **Date** : 17 décembre 2026
- **Environnement** : `Linux x86_64`, Python `3.11.2` (`.venv`), Node `v22.22.3`, FFmpeg `ffmpeg-linux-x86_64-v9.0.2` (via `imageio-ffmpeg` — pas de binaire système `ffmpeg` sur `$PATH`).
- **Base** : commit `b399dd78b2f74347eb25390e4d8d9295cb155b3f`.

## 1. Commandes exécutées et résultats exacts

| Vérification | Commande | Résultat |
|---|---|---|
| Schéma protégé | `.venv/bin/python -c "import mmv.protected_scheme as ps; errs = ps.check(); print('violations:', len(errs), errs)"` | **PASS** — `violations: 0 []` |
| Compilation Python | `.venv/bin/python -m py_compile mmv/vyrola/*.py mmv/nexora/*.py webapp/*.py` | **PASS** — 0 erreur |
| Syntaxe JavaScript | `for f in webapp/app.js webapp/js/*.js; do node --check "$f"; done` | **PASS** — 0 erreur |
| Syntaxe Bash | `for f in $(find . -maxdepth 3 -name '*.sh' -not -path './.venv/*'); do bash -n "$f"; done` | **PASS** — 0 erreur |
| Audit statique HTML/CSS/JS | Vérification variables `--nx-*`, balance `{`/`}`, classes `.nx-*`, IDs `$("#nx-...")` | **PASS** — 0 variable non définie, 0 ID manquant, diff accolades `0`, 0 classe `.nx-*` absente de `nexora.css` |
| Intégrité `#nx-studio` | Comparaison octet pour octet de `<div id="nx-studio" hidden>…` contre `HEAD:webapp/index.html` | **PASS** — identique (`132 453` caractères) |
| Orthographe & propreté UI | `grep` `vylora\|virola`, `12.5K`, `APERÇU FICTIF`, `slice(0, 120)`, `0 crédits` | **PASS** — `0` occurrence |
| Scan secrets | `git grep -nEI "(AKIA\|ghp_\|github_pat_\|sk-\|BEGIN .* PRIVATE KEY)" -- ':!Vyrola-Music-Video-Studio.zip'` | **PASS** — `0` secret trouvé |
| Suite refonte UI & API bout-en-bout | `PYTHONPATH=. .venv/bin/pytest -n 0 tests/test_vyrola_ui_redesign.py` | **PASS** — `5 passed, 1 warning in 4.03s` |
| Suite VYROLA complète (hors 3 méta-tests récursifs) | `NUMBA_CPU_NAME=generic PYTHONPATH=. .venv/bin/pytest -n 0 -rs tests/test_vyrola*.py -k "not test_phase4_magic_engine_universal and not test_phase5_no_regression and not test_phase3_24_checks"` | **PASS** — `99 passed, 2 skipped, 3 deselected, 4 warnings in 59.50s` |

### Détail des 2 tests ignorés (`skipped`)
- `tests/test_vyrola_export.py:47` — `FFmpeg not installed` (le test vérifie `shutil.which("ffmpeg")` sur `$PATH`, alors que le sandbox dispose uniquement de `imageio-ffmpeg` dans `.venv`). Le pipeline FFmpeg complet (rendu → montage → `.srt` → export → lecture `Range: bytes=0-0` HTTP 206) est bien exécuté et validé dans `tests/test_vyrola_ui_redesign.py::test_api_storyboard_duration_move_montage_srt_and_export_probe`.
- `tests/test_vyrola_export.py:63` — même raison (`FFmpeg not installed` sur `$PATH`).

### Note technique sandbox (`numba` / `llvmlite`)
- Lors de la première exécution de `pytest` sans variable d'environnement, 4 tests appelant `librosa.beat.beat_track` (via `mmv/engine/analyze.py`, non modifié) ont déclenché un segfault `numba 0.61.2` / `llvmlite 0.44.0` dans la VM sandbox (instructions CPU virtualisées). Avec `NUMBA_CPU_NAME=generic`, les 4 tests passent sans erreur (`99 passed, 0 failed`).

## 2. Mise à jour et ajout de tests

- **`tests/test_vyrola_mission_finale.py`** : marqueur de signature mis à jour de `NEXORA AI ENGINE` vers `NEXORA MAGIC AI ENGINE` (conformément au §5 de la commande de refonte).
- **`tests/test_vyrola_ui_redesign.py`** (nouveau, 5 tests) :
  1. `test_identity_spelling_and_no_credits_or_fake_stats` — identité exacte, 0 faute `VYLORA`/`VIROLA`, 0 crédit/stats fictives dans `#nx-app`, 1 seul `<header>`, 1 seul `#notice` avant `#nx-studio`.
  2. `test_layout_sidebar_topbar_stepper_and_step1_controls` — 9 entrées latérales + pied, barre haute sans nom technique de moteur ni `Système prêt` codé en dur, 4 étapes + 4 CTA, 11 idées populaires, options avancées repliées par défaut, aperçu smartphone vide honnête + contrôles de lecture + zone de sécurité masquée par défaut.
  3. `test_css_and_js_integrity` — cohérence CSS/IDs/accolades, absence de `hero-studio.webp`, `.slice(0, 120)`, `from_index`, `to_index`, `method: "HEAD"`, présence de `Range: "bytes=0-0"`.
  4. `test_prompt_optimizer_ollama_preserves_brands_without_nameerror` — vérifie la branche Ollama avec un générateur simulé (reçoit `Preserve exact spelling` avec `SITEVORYX` et corrige `SITEVORIX` → `SITEVORYX`).
  5. `test_api_storyboard_duration_move_montage_srt_and_export_probe` — test HTTP réel (`TestClient`) : assets statiques, création de scénario, édition avec `duration: 6.5`, `move`/`duplicate`/`delete`/`add`, rendu FFmpeg 1s, montage avec sous-titres + téléchargement `.srt`, export `480p` et sonde `Range: bytes=0-0`.

## 3. Vérifications non exécutées dans le sandbox

- **Rendu navigateur réel** : aucun binaire `chromium`, `google-chrome` ni `playwright` présent dans le sandbox (accès réseau restreint aux registres de code/paquets). Aucune capture d'écran n'a été générée.
- **3 méta-tests récursifs** (`test_phase3_24_checks`, `test_phase4_magic_engine_universal`, `test_phase5_no_regression`) désélectionnés car ils lancent des sous-processus `pytest` / `pip wheel` récursifs.
- **Matériel cible** : macOS Apple Silicon (`FastMetal 1.3B/5B`, `mflux`), Windows (`WanGP`), GPU NVIDIA (`FastWan`), Ollama local.
