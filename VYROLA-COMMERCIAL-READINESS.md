# VYROLA ULTIMATE — Maturité commerciale (17 décembre 2026)

## Verdict global : **NON PRÊT POUR COMMERCIALISATION IMMÉDIATE** (`Partiellement validé — prêt pour pilote local macOS/Windows`)

Bien que l'architecture logicielle, les correctifs de l'audit réel, le pipeline FFmpeg V2, le filigrane 5 modes, la copie éditoriale sans `#VYROLA`, *Viral Recreate* et l'audit des licences soient en place et validés à **121/121 tests exécutés** dans la sandbox Linux, VYROLA **ne peut pas être déclaré prêt à la vente publique à 99,99 € TTC** tant que les prérequis matériels, navigateur, empaquetage et juridiques ci-dessous ne sont pas complétés.

## 1. Ce qui est prêt (`Validé réellement` dans Arena)

- **Cœur serveur & API FastAPI** : planification FastMetal adaptative (`/api/vyrola/engines/fastmetal/plan`), pré-encodage batch (`/preencode`), progression active (`/active-progress`), annulation forte (`/queue/{id}/cancel`), garde d'export partiel, génération d'images/validation, copie de publication (`/publish-copy`), filigrane (`/watermark/{schedule,apply}`), analyse/recréation virale (`/viral/{upload,analyze,recreate,keyframes/...}`).
- **Pipeline vidéo FFmpeg réel (`imageio-ffmpeg n9.0.2`)** : animatique, montage, 4 ratios (`16:9`, `9:16`, `1:1`, `4:5`), `fit="smart_crop"` suivi de sujet décentré, sonde `probe_media()`, filigrane 5 modes (`fixed`, `dynamic`, `random`, `floating`, `smart`), analyse structurelle de vidéo de référence.
- **Qualité éditoriale & prompts** : aucun `#VYROLA` forcé, respect `sans humain` / `sans narration` / `sans texte`, préservation des noms de marque (`SITEVORYX`), durées fractionnaires exactes (`2,5 s`), identifiants stables `sc-...`, `supports_negative=False` pour moteurs sans prompt négatif.
- **Intégrité Mondo & UI** : `mmv.protected_scheme.check() == []` (0 violation), `#nx-studio` tail strictement identique octet par octet (`132 453` caractères), `#nx-app` `209` IDs uniques (`0` doublon, `0` collision), `32/32` fichiers JS valides (`node --check`), parité i18n **283 / 283** FR/EN, aucun téléchargement automatique de modèles.
- **Hygiène du registre de licences** : `qwen25_3b_ollama` marqué `non_commercial`, `qwen3_4b_ollama` / `qwen25_1_5b_ollama` / `qwen25_7b_ollama` / `flux2_klein_4b` / `z_image_turbo` Apache-2.0, `wan22_ti2v_5B` averti *WanGP Community License 2.0*, `minimax_h3` exclu.

## 2. Bloquants restants avant mise en vente publique (99,99 € TTC)

| Priorité | Domaine | Action obligatoire | Outil / Référence |
|---|---|---|---|
| **P0** | **Validation macOS réelle (Apple Silicon)** | Exécuter `VYROLA_TEST_PREENCODE=1 VYROLA_BENCH_SECOND_RUN=1 bash tools/validate-local-mac.sh` sur le MacBook Air M2 16 Go (et idéalement un Mac 24/36 Go) : confirmer le temps réel du brief voiture/showroom, le cache UMT5 chaud/froid, la barre de progression temps réel, l'annulation forte et la voix `say`. | `tools/validate-local-mac.sh` |
| **P0** | **Validation Windows réelle** | Exécuter `.\tools\validate-local-windows.ps1` sur Windows 10/11 (RAM/VRAM, pression mémoire, `GlobalMemoryStatusEx`, TTS SAPI, détection GPU NVIDIA/AMD). | `tools/validate-local-windows.ps1` |
| **P0** | **Vérification navigateur réelle** | Tester Safari/Chrome sur macOS (rendu visuel des boutons de modales, `#nx-creation-return`, reprise automatique `localStorage`, verrou de rendu, aperçu live du filigrane, onglet Viral, responsive). Aucun navigateur n'était disponible dans Arena. | `tools/browser-check.mjs` + test manuel |
| **P0** | **Droits & licences (revue juridique)** | 1) Clarifier les droits commerciaux des **14 WebP** de `assets/vyrola/` (et exclure `docs/design/vyrola-mockup-phase5.png` du package client). 2) Valider avec un juriste le maintien ou le retrait du pont `wangp_bridge.py` (*WanGP Community License 2.0 §7.2*). 3) Vérifier la conformité GPL/LGPL du binaire FFmpeg distribué (`libx264`). 4) Rédiger `THIRD-PARTY-NOTICES.txt`. | `VYROLA-COMMERCIAL-LICENSES.md` |
| **P1** | **Empaquetage & signature** | Installeur natif signé/notarisé macOS (`.dmg` / `.pkg` Apple Developer ID) et Windows (`.exe` / `.msi` signé Authenticode), flux de mise à jour, et gestion propre de l'environnement Python/FFmpeg pour utilisateurs non techniques. | Hors dépôt actuel |
| **P1** | **Documents légaux & support** | CGV 99,99 € TTC, politique de confidentialité / RGPD, renonciation au droit de rétractation UE (contenus numériques), guide de démarrage illustré, canal de support client. | Hors dépôt actuel |
| **P2** | **Améliorations techniques mineures** | Verrou de rendu HTTP côté backend (multi-onglets), batch `generate_storyboard_images()` dans `image_gen.py` + champs `reference_image`/`low_ram` dans la modale `imagegen`, `scene_id` uniforme dans `build_scenario()` clip musical. | `VYROLA-AUDIT-FIXES.md` §3 |

## 3. Honnêteté marketing (règles à respecter sur la page de vente)

- Présenter `FFmpeg Motion` comme **animation caméra locale (pas de vidéo IA générative)** et `FastMetal-QAD` comme **vidéo IA texte-vers-vidéo (T2V uniquement sur macOS Apple Silicon)** — ne **jamais** promettre d'I2V FastMetal sur MLX.
- Indiquer des fourchettes de temps **séparées** par gamme de Mac (16 Go / 24 Go / 36+ Go) et préciser qu'une pression mémoire élevée (apps lourdes ouvertes) réduit automatiquement la résolution native pour préserver la stabilité.
- Préciser que les modèles IA sont **téléchargés localement à la demande de l'utilisateur** (jamais automatiquement) et soumis à leurs propres licences open-source.
