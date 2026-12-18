# VYROLA — Évaluation de maturité commerciale (Lot B)

- **Date (UTC) :** 2026-12-18
- **Verdict global :** **NON PRÊT POUR LA COMMERCIALISATION IMMÉDIATE (statut : `PRÉ-RELEASE / BETA AVANCÉE`)**

> Conformément à l'exigence d'honnêteté stricte, **VYROLA n'est PAS déclaré prêt pour une mise en vente commerciale** tant que les validations matérielles, visuelles, sécuritaires et externes listées ci-dessous ne sont pas complétées sur des machines cibles réelles.

---

## 1. Classification complète des fonctionnalités

### A. Validé (exécuté et vérifié dans ce bac à sable — 154/154 tests, 0 échec)
- Suite backend & contrats UI (`154 passed, 0 failed, 0 skipped, 3 deselected`).
- Identité visuelle NEON préservée (`#nx-studio` tail identique octet pour octet : `132 453` car., `7e3cac9447d36284`).
- 12 langues vérifiées (`100 %` sur 358 clés) + RTL arabe configuré + 5 couches indépendantes.
- Storyboard : détection `mouvement lent`, garde intérieur `is_indoor` (anti-reflets de lac), directives anti-plaque/anti-emblème véhicule, moteur de progression 6 étapes réelles (`/api/vyrola/scenario/simple/start` + `#nx-sb-progress`).
- Contenu éditorial : 9 plateformes (dont Facebook Reels & Posts), 12 langues, validateur anti-calques/anti-contradictions (`#ArgentRouge`, `#LuxusPersonnalisé`, `#VYROLA` rejetés), nettoyage des consignes internes dans les descriptions, cache persistant (`4,15×` mesuré sur CPU).
- Publication sociale : flux 14 étapes, stockage jetons `0600` (Linux fallback) / Keychain / DPAPI, garde-fous de confirmation explicite + attestation des droits, mode assisté honnête (`published: false`).
- Export : vérification **runtime** réelle des encodeurs matériels (a déclassé `h264_nvenc/qsv/amf` compilés mais sans GPU vers `libx264`), export 4 formats 1 passe avec filigrane dynamique alternant (`2,15 s` CPU sur clip 2 s).
- Filigrane : upload direct PNG/SVG/JPG/WebP, badge d'état, support SVG (`cairosvg` / `rsvg-convert` / `inkscape` / `qlmanage`).
- Démo SITEVORYX : distinction explicite `user_provided` vs `placeholder_wireframe` (aucune fausse capture présentée comme réelle).
- Protocole IPC du worker persistant FastMetal (`start` / `ping` / `status` / `stop` + garde-fou double-RIFE + refus I2V expérimental sans opt-in).
- Détection automatique de `FLUX.2-klein-4B-mflux-4bit` préquantifié (`effective_quantize=None`, `Flux2KVCache=False`, `early_exit=False`, `PREMIUM`/`CINEMA` verrouillés).
- Construction du DAG parallèle de `5 s` à `2 h` (`0,2 ms` à `18,5 ms`, orchestration CPU uniquement).

### B. Implémenté mais **NON EXÉCUTÉ** sur le matériel cible
- Exécution réelle de `FastMetalWorkerClient` avec `FastMetal-1.3B-QAD` et `FastMetal-5B-QAD` sur **MacBook Air M2 16 Go** (gains froid/tiède/successif, pression RAM et swap).
- Exécution réelle de `MFLUX 0.24` / `FLUX.2-klein-4B-mflux-4bit` + `generate_consistent_shots` (`FLUX.2 EDIT`) sur Mac M2.
- Encodage matériel réel `h264_videotoolbox` (macOS) et `h264_nvenc` / `h264_amf` / `h264_qsv` (Windows).
- Contrôle visuel navigateur (Safari/Chrome/Firefox) : position exacte du bandeau rouge sous la topbar sur toutes les vues, RTL arabe, modale publication, conversion SVG via `qlmanage` sur macOS.
- Démo complète SITEVORYX 30 s hybride avec de vraies captures d'écran utilisateur.
- Test réel de `SecureTokenVault` sur macOS Keychain et Windows DPAPI.

### C. Expérimental (désactivé par défaut)
- `Flux2KVCache` (`use_kv_cache=False`).
- `early_exit_text_encoder` (`False`).
- `experimental_i2v_first_frame` sur `FastMetal-5B-QAD` (refusé sans `allow_experimental_i2v=True`, non testé sur M2).
- `RemoteLanWorkerBackend` (stub distribué).

### D. Bloqué par des facteurs externes (hors code)
- **Publication directe OAuth vers les 6 plateformes :** exige des applications développeur créées, auditées et approuvées (Google API Services audit, TikTok Direct Post UX audit, Meta App Review pour Instagram/Facebook, LinkedIn Share, crédits prépayés X API v2).
- **Continuité vraie vidéo IA I2V sur Mac M2 16 Go :** FastMetal MLX est T2V uniquement ; les moteurs I2V open-source commerciaux (`Wan 2.2 TI2V-5B`, `LTX-2.5`, `Wan 2.2 I2V-A14B`) demandent 18–45 Go de téléchargement et idéalement **24–64 Go de RAM unifiée**.
- **Sous-titres mot à mot** (`whisper.cpp` / `mlx-whisper`) et **QA visuelle VLM locale** : volontairement différés.

### E. Objectifs de performance **NON ATTEINTS / NON PROUVÉS**
- ~1 min / 5 s de vidéo IA sur Mac M2 16 Go : **non prouvé** (dépend du benchmark local `tools/bench-fastmetal-m2.py`).
- 10–20 s image simple / 20–30 s édition de référence `FLUX.2-klein-4B` sur Mac M2 : **non prouvé** (et physiquement improbable en `1024×576` Edit sans réduire la résolution intermédiaire, la baseline mesurée étant `71,39 s` à `2,30–2,39 TFLOP/s`).
- Démo SITEVORYX 30 s hybride `< 5 min` sur Mac M2 : **non prouvé**.

---

## 2. Liste de contrôle bloquante avant lancement commercial

1. [ ] Exécuter `tools/bench-fastmetal-m2.py` et `tools/bench-lot-b-suite.py` sur un **MacBook Air M2 16 Go** réel (vérifier RAM, swap, absence de crash sur 3+ scènes consécutives).
2. [ ] Vérifier visuellement une production complète (voiture + `SITEVORYX` avec vraies captures) : planche contact HTML, absence d'emblèmes/plaques déformées, continuité des plans, filigrane incrusté dans les 4 MP4.
3. [ ] Exécuter `tools\bench-windows.ps1` sur un PC **Windows 10/11** (NVIDIA et/ou sans GPU) et vérifier `h264_nvenc` / `libx264`.
4. [ ] Valider les parcours navigateur réels (bandeau sous header, ETA terminal `100 % / Terminé`, changement de réseau social, modale publication, RTL arabe).
5. [ ] Compléter l'audit juridique de distribution FFmpeg (`LGPL` vs `GPL/libx264`) et obtenir les approbations OAuth (Google, Meta, TikTok, LinkedIn) pour activer la publication directe au-delà du mode assisté.
6. [ ] Signer/notariser les installateurs macOS (Developer ID) et Windows (Authenticode) et vérifier la politique de confidentialité / EU AI Act.
