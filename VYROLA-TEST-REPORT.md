# VYROLA ULTIMATE — Rapport de tests (17 décembre 2026)

- **Branche** : `arena/339e66be-vyrola-music-video-studio`
- **Base de la mission** : `e8c30e4192af2ca57fbd5fcf839531f056282c9b`
- **Environnement d'exécution** : `Linux x86_64`, Python `3.11.2` (`.venv` léger : `numpy 2.0.2`, `numba 0.60.0`, `llvmlite 0.43.0`, `librosa 0.11.0`, `imageio-ffmpeg` `n9.0.2-17-g2a571b6068-20260930`, `fastapi`, `pytest 9.2.0`), Node `v22.22.3`. Sans `torch`/`transformers`/`safetensors`, sans `ffmpeg` système sur `$PATH`, sans GPU, sans navigateur, sans macOS/Windows.

## 1. Résumé de la suite `pytest` complète

Commande exécutée :
```bash
PYTHONPATH=. NUMBA_CPU_NAME=generic .venv/bin/pytest -n 0 -rs \
  tests/test_vyrola*.py \
  -k "not test_phase4_magic_engine_universal and not test_phase5_no_regression and not test_phase3_24_checks"
```

- **Résultat** : **`121 passed, 2 skipped, 3 deselected, 4 warnings in 60.56s`** (126 cas collectés sur **19 fichiers** `tests/test_vyrola*.py`).
- **Comparaison vs baseline `e8c30e41`** : `99 passed` → **`121 passed`** (**+22 nouveaux tests**, `0` échec, même 2 ignorés, même 3 méta-tests imbriqués désélectionnés, même 4 avertissements tiers).

### Détail par fichier

| Fichier | Résultat | Notes |
|---|---:|---|
| `tests/test_vyrola_api.py` | `8 passed` | Endpoints HTTP & analyse |
| `tests/test_vyrola_e2e.py` | `1 passed` | Parcours bout-en-bout |
| `tests/test_vyrola_emotion.py` | `6 passed` | Détection émotionnelle |
| `tests/test_vyrola_estimates.py` | `6 passed` | Estimateurs de durée |
| `tests/test_vyrola_export.py` | `3 passed, 2 skipped` | Lignes 47 et 63 ignorées : `FFmpeg not installed` (absence de binaire `ffmpeg` système sur `$PATH`) |
| `tests/test_vyrola_i18n.py` | `4 passed` | Parité FR/EN |
| `tests/test_vyrola_mission_finale.py` | `14 passed` | Contrats FastMetal, `perf_profile`, registre |
| `tests/test_vyrola_ollama.py` | `5 passed` | Ordre `PREFERRED_MODELS` & sélection |
| `tests/test_vyrola_phase2.py` | `10 passed` | Régressions Phase 2 |
| `tests/test_vyrola_phase3.py` | `11 passed` | Régressions Phase 3 |
| `tests/test_vyrola_phase5.py` | `8 passed` | +1 désélectionné (`test_phase5_no_regression`, méta-test récursif) |
| **`tests/test_vyrola_quality_scenarios.py`** *(nouveau)* | **`6 passed`** | 8 scénarios E2E avec `imageio-ffmpeg n9.0.2` réel (voir §2) |
| `tests/test_vyrola_scenario.py` | `8 passed` | Génération de scénarios & Ollama mocké |
| `tests/test_vyrola_singers.py` | `4 passed` | Gestion des chanteurs |
| `tests/test_vyrola_ui_redesign.py` | `5 passed` | Invariants UI NEON & `SITEVORYX` |
| `tests/test_vyrola_ultimate.py` | `6 passed` | Fonctionnalités Ultimate |
| **`tests/test_vyrola_ultimate_v2.py`** *(nouveau)* | **`16 passed`** | Contrats unitaires, API & UI V2 (`3,29 s`, voir §2) |
| `tests/test_vyrola_e2e_phase3.py` | `1 deselected` | `test_phase3_24_checks` (méta-test imbriqué) |
| `tests/test_vyrola_e2e_phase4.py` | `1 deselected` | `test_phase4_magic_engine_universal` (méta-test imbriqué) |

### Avertissements restants (4, tous issus de dépendances tierces)
- `StarletteDeprecationWarning` (`fastapi/testclient.py:1` — `httpx` vs `httpx2`).
- `DeprecationWarning` Python 3.13 sur `aifc`, `audioop`, `sunau` dans `audioread/rawread.py`.
- *(L'avertissement Pillow 14 `Image.getdata()` dans `mmv/vyrola/viral_recreate.py` a été éliminé via `gray.tobytes()`.)*

## 2. Détail des 22 nouveaux tests ajoutés en Phase 5

### `tests/test_vyrola_ultimate_v2.py` (16 fonctions)
1. `test_memory_pressure_classification_and_recommendation`
2. `test_ollama_exact_tag_matching_and_license_audit`
3. `test_models_registry_commercial_license_accuracy`
4. `test_smart_install_exposes_unified_memory_on_apple_silicon`
5. `test_fastmetal_plan_adapts_across_tiers_modes_and_pressure`
6. `test_fastmetal_log_parser_and_flag_inspector`
7. `test_fastmetal_preencode_worker_matches_upstream_contract`
8. `test_perf_profile_buckets_and_localized_labels`
9. `test_prompt_optimizer_and_scenario_sports_car_no_humans_no_narration`
10. `test_scene_ids_stay_unique_after_duplicate_and_add`
11. `test_image_validation_and_hybrid_strict_t2v_gating`
12. `test_publish_copy_no_vyrola_and_no_prompt_echo`
13. `test_watermark_stamp_and_deterministic_schedule`
14. `test_viral_recreate_requires_rights_attestation`
15. `test_new_api_routes_and_partial_export_guard`
16. `test_frontend_ui_invariants_and_i18n_parity`

### `tests/test_vyrola_quality_scenarios.py` (6 fonctions couvrant 8 scénarios E2E)
1. `test_scenario_1_four_aspect_exports_and_probe` (`9:16`, `16:9`, `1:1`, `4:5` + `probe_media`)
2. `test_scenario_2_smart_crop_tracks_offcenter_subject` (`detect_smart_crop_focus` sur sujet décentré à gauche + export `9:16`)
3. `test_scenario_3_watermark_five_modes_real_ffmpeg` (`fixed` logo PNG, `dynamic`, `random`, `floating`, `smart` + `probe_media`)
4. `test_scenario_4_export_with_embedded_watermark` (export `16:9` avec filigrane intégré)
5. `test_scenario_5_viral_recreate_end_to_end_real_ffmpeg` (vidéo `9:16` avec coupe → `analyze_reference_video` → `build_recreation_storyboard` avec `rights_attested=True`)
6. `test_scenario_6_7_8_multidomain_briefs_and_copy` (scénarios multi-domaines & copie éditoriale sans `#VYROLA`)

## 3. Vérifications statiques et d'intégrité

| Contrôle | Résultat |
|---|---|
| `mmv.protected_scheme.check()` | **`[]` (0 violation)** — 23 fichiers, 7 textes, 11 libellés, 3 comportements |
| `py_compile` (tous les `.py` modifiés/ajoutés depuis `e8c30e41` + 2 fichiers de tests) | **OK** |
| `node --check webapp/js/*.js` | **OK (`32 / 32` fichiers)** |
| `bash -n tools/validate-local-mac.sh` | **OK** |
| Queue `#nx-studio` de `webapp/index.html` vs `e8c30e41` | **Identique octet par octet** (`132 453` caractères incluant `<div id="nx-studio" hidden>`, `sha256=7e3cac9447d36284`) |
| IDs DOM dans `#nx-app` | **`209` IDs uniques, `0` doublon, `0` collision** avec `#nx-studio` |
| Parité i18n (`mmv/vyrola/i18n.py`) | **`en = 283`, `fr = 283`** |
| Extraits Python de `tools/validate-local-mac.sh` (§1b plan, §8 licences & cache) | **OK** (exécutés contre `.venv`) |

## 4. Limites non testées dans Arena

- Exécution réelle MLX / FastMetal-1.3B / 5B / 14B, `fastmetal_preencode.py` avec UMT5 chargé, `mflux` (`FLUX.2-klein-4B`, `Z-Image-Turbo`), `say` macOS, `vm_stat` / `sysctl vm.swapusage`.
- Exécution réelle Windows (`GlobalMemoryStatusEx`, TTS SAPI, PowerShell `validate-local-windows.ps1`, GPU NVIDIA/AMD).
- Rendu navigateur réel (Safari/Chrome/Firefox, clics interactifs, CSS, `localStorage`, aperçu live filigrane, retour Studio Pro).
- Exécution des 3 méta-tests imbriqués désélectionnés (`test_phase3_24_checks`, `test_phase4_magic_engine_universal`, `test_phase5_no_regression` ; ce dernier avait toutefois été lancé en Phase 4 avant le correctif `ollama.py`, où il avait détecté les 2 échecs de `test_vyrola_ollama.py`, immédiatement corrigés et re-testés à `5/5`).
