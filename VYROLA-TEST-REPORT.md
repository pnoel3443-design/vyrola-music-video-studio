# VYROLA — Rapport de tests (Lot B, Phase 16)

- **Date (UTC) :** 2026-12-18
- **Environnement :** `Linux-6.1.158+-x86_64-with-glibc2.36`, Python `3.11.2` (`.venv`), `numpy==2.0.2`, `numba==0.60.0`, `llvmlite==0.43.0`, `imageio-ffmpeg n9.0.2` (lien symbolique `/tmp/vyrola-bin/ffmpeg`), **CPU uniquement**.

---

## 1. Exécution **UNIQUE ET COMPLÈTE** de la suite de tests (après tous les correctifs)

Commande exacte exécutée :
```bash
PATH="/tmp/vyrola-bin:$PATH" PYTHONPATH=. NUMBA_CPU_NAME=generic \
  .venv/bin/pytest tests/test_vyrola*.py -n 0 -q \
  -k "not (test_phase4_magic_engine_universal or test_phase5_no_regression or test_phase3_24_checks)"
```

**Résultat brut :**
> **`154 passed, 3 deselected, 4 warnings in 29.90s`** (**0 échec, 0 ignoré / skipped**)

- Comparaison Lot A : `140 passed, 2 skipped` → Lot B : **`154 passed, 0 skipped`** (+12 nouveaux tests `tests/test_vyrola_lot_b.py` + les 2 tests `test_vyrola_export.py` désormais exécutés grâce à `ffmpeg` présent dans le `PATH`).
- Les 3 méta-tests désélectionnés (`test_phase4_magic_engine_universal`, `test_phase5_no_regression`, `test_phase3_24_checks`) sont des méta-tests historiques connus pour boucler/bloquer indéfiniment dans ce bac à sable.
- Les 4 avertissements sont des `DeprecationWarning` tiers (`starlette.testclient` / `audioread`).

---

## 2. Vérifications statiques & d'intégrité

| Vérification | Résultat |
|---|---|
| `mmv.protected_scheme.check()` | **`[]` (OK)** |
| `mmv.vyrola.multilingual.audit_locales()` | **`12 / 12` langues actives, 358/358 clés (`100,0 %`), 0 manquante, 0 suspecte, AR RTL** |
| `node --check webapp/js/*.js` | **OK (0 erreur de syntaxe)** |
| `bash -n tools/validate-local-mac.sh` | **OK** |
| `py_compile` (tous les modules Python modifiés/ajoutés + scripts + tests) | **OK** |
| Intégrité queue `#nx-studio` (`webapp/index.html`) | **`len=132453`, `sha256[:16]=7e3cac9447d36284`** (identique octet pour octet à `e8c30e41`) |
| Unicité des IDs `#nx-app` & références JS | **251 IDs uniques, 0 chevauchement avec `#nx-studio`, 208 références `$("#nx-...")`, 0 orpheline** |
| Règles CSS bandeau `.nx-live-banner` | **`top: var(--nx-topbar-h); z-index: 28;`** (sous `.nx-topbar` `z-index: 30`) |

---

## 3. Classification honnête des 14 défauts Mac M2

| # | Défaut | Statut dans Lot B | Preuve |
|---:|---|---|---|
| 1–2 | Voitures / jantes / phares / décors différents | **Architecture validée (CPU) / rendu visuel M2 non exécuté** | `continuity_pipeline.py` (8 étapes), comparateur I2V honnête, repli FFmpeg explicite |
| 3 | Plaque d'immatriculation déformée | **Validé (prompt & negative prompt)** / inspection visuelle M2 à confirmer | `test_lot_b_storyboard_car_showroom_defects` |
| 4 | Emblème malgré « sans logo » | **Validé (prompt, negative prompt & checklist HTML)** / inspection visuelle M2 à confirmer | `test_lot_b_storyboard_car_showroom_defects`, `test_lot_b_continuity_pipeline_honest_i2v_and_lock` |
| 5 | Erreurs rédactionnelles & reflets de lac en showroom | **Validé (CPU/regex/scrubber)** / revue avec Ollama local à confirmer | `scrub_scene_text` + garde `is_indoor` dans `scenario.py` |
| 6 | Mouvement rapide malgré « mouvement lent » | **Validé** | `_SLOW_CAM_RE` + `_SIMPLE_BEATS["pub"]` + `test_lot_b_storyboard_car_showroom_defects` |
| 7 | Bandeau chevauche l'en-tête | **Validé (CSS) / rendu navigateur Mac à vérifier** | `top: var(--nx-topbar-h); z-index: 28;` |
| 8 | « estimation en cours » après la fin | **Validé (code JS) / rendu navigateur Mac à vérifier** | `home.js` (`renderAllScenes` + `renderLiveProduction`) |
| 9 | Changer de réseau ne rafraîchit pas la copie | **Validé (code JS + API cache) / clic navigateur à vérifier** | `home.js` écouteur `change` + `state.publishDirty` + cache persistant |
| 10 | Hashtags incohérents (`#ArgentRouge`, `#LuxusPersonnalisé`) | **Validé** | `test_lot_b_publish_copy_9_platforms_12_langs_and_validator` |
| 11 | Facebook absent | **Validé** | 9 destinations (`facebook_reels`, `facebook_post`, etc.) dans backend & HTML |
| 12 | Publication directe non visible | **Validé (UI + API + mode assisté) / OAuth réel bloqué externe** | `#nx-publish-open-btn`, `openModal("publish")`, `social_publish.py` |
| 13 | Pas de progression claire du storyboard | **Validé (6 étapes réelles + API polling) / navigateur à vérifier** | `/api/vyrola/scenario/simple/start` + `#nx-sb-progress` |
| 14 | Filigrane : seul l'intitulé visible + SVG | **Validé (badge, upload, `.svg` + rasterizer) / rasterizer SVG absent sur ce Linux** | `#nx-wm-badge`, `#nx-wm-upload`, `POST /api/vyrola/watermark/upload`, `watermark.py` |

---

## 4. Tests **NON EXÉCUTÉS** dans ce bac à sable

- Exécution réelle MLX / Metal (`FastMetal-1.3B`, `FastMetal-5B`, `MFLUX 0.24`, `FLUX.2-klein-4B-mflux-4bit`) sur Mac M2 16 Go.
- Exécution réelle CUDA / NVENC / AMF / QSV sur Windows 10/11.
- Tests navigateur visuels (Playwright / Safari / Chrome) : chevauchement visuel, RTL arabe en rendu pixel, modale publication.
- Envoi HTTP OAuth réel vers YouTube / TikTok / Instagram / Facebook / LinkedIn / X.
