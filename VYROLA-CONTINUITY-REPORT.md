# VYROLA — Rapport de continuité visuelle & I2V (Lot B, Phase 4)

- **Date (UTC) :** 2026-12-18
- **Statut :** Architecture 8 étapes et matrice I2V honnête **implémentées et testées** (CPU/API). **Validation visuelle réelle avec MFLUX 0.24 / I2V sur Mac M2 non exécutée dans ce bac à sable.**

---

## 1. Cause racine des défauts #1 et #2 (test réel Mac M2)

Lors du test réel (*voiture de sport coupé argent dans un showroom minimaliste*), deux voitures différentes (jantes, phares, calandres, décors) sont apparues d'une scène à l'autre.

**Cause réelle :** `FastMetal-5B-QAD` (et `1.3B` / `14B`) via les scripts MLX officiels de FastVideo sont **strictement Texte-vers-Vidéo (T2V)**. Répéter le même texte ou le même seed **ne peut pas** préserver l'identité exacte d'un véhicule, d'un visage ou d'un produit entre deux scènes.

---

## 2. Pipeline `MAGIC CONTINUITY ENGINE` en 8 étapes (`mmv/vyrola/continuity_pipeline.py`)

| Étape | Identifiant | Rôle |
|---:|---|---|
| 1 | `master_image` | Générer une image maîtresse unique (FLUX.2-klein-4B) ou réutiliser une image importée |
| 2 | `identity_profile` | Capturer les 12 traits d'identité (visage, coiffure, vêtements, morphologie, véhicule, produit, animal, accessoires, décor, architecture, éclairage, couleurs) |
| 3 | `lock_references` | Stocker et verrouiller les références dans `ReferenceLibrary` (11 catégories, `set_locked` + `POST /api/vyrola/references/{id}/lock`) |
| 4 | `generate_angles` | Générer tous les angles cohérents depuis l'image maîtresse via `FLUX.2 EDIT` (`magic_image_engine.generate_consistent_shots`, réutilisation de `FLUX.2-klein-4B-mflux-4bit`) |
| 5 | `visual_inspection` | Produire la planche contact PNG + rapport HTML avec **liste de contrôle visuelle humaine** (jantes/phares/calandre, absence de logo/emblème si « sans logo », absence de plaque déformée, orthographe exacte des marques comme `SITEVORYX`, décor/lumière) |
| 6 | `select_i2v_engine` | Choisir un vrai moteur I2V compatible ; sinon proposer explicitement `ffmpeg_motion` (animation caméra, **jamais** présentée comme vidéo IA) sans aucun téléchargement automatique |
| 7 | `check_cuts` | Calculer des métriques auxiliaires de raccord entre scènes adjacentes (luminance, histogramme) avec drapeau d'alerte + revue humaine obligatoire |
| 8 | `regenerate_scene` | Invalider et régénérer uniquement la ou les scènes rejetées |

> **Règle d'honnêteté :** Les métriques PSNR, SSIM et histogrammes sont des **indicateurs auxiliaires uniquement**. Aucune identité visuelle parfaite n'est garantie sans inspection visuelle humaine réelle.

---

## 3. Comparatif honnête des moteurs Image-vers-Vidéo (I2V) — décembre 2026

| Moteur | Vrai I2V ? | Plateformes | Poids approx. | RAM / VRAM min. | Licence commerciale | Statut dans VYROLA |
|---|---:|---|---:|---:|---|---|
| **FastMetal-5B-QAD (officiel MLX)** | **Non (T2V)** | Mac Apple Silicon | ~19,5 Go | 16 Go | Apache-2.0 (OK) | Intégré T2V ; **ne pas utiliser pour promettre la continuité d'objet** |
| **FastMetal-5B-QAD (1re frame latente)** | **Non (exp.)** | Mac Apple Silicon | 0 Go (réutilisé) | 16 Go | Apache-2.0 (OK) | **Expérimental, désactivé par défaut**, non testé sur M2 |
| **mlx-video — Wan 2.2 TI2V-5B / FastWan2.2-TI2V-5B** | **Oui** | Mac Apple Silicon | ~18 Go | **24 Go+** (5B complet ~23–57 Go) | MIT + Apache-2.0 (OK) | Optionnel externe ; risque de swap / lenteur sur M2 16 Go |
| **FastVideo CUDA — Wan 2.2 TI2V-5B** | **Oui** | Windows / Linux NVIDIA | ~19 Go | 12 Go VRAM | Apache-2.0 (OK) | Piste officielle CUDA (qualité I2V amont encore en amélioration) |
| **LTX-2.5 MLX (q8 / int4)** | **Oui** | Mac Apple Silicon | ~45 Go | 36–48 Go | LTX-2 Community (`< 10 M$` CA, gated) | Optionnel externe (trop lourd pour M2 16 Go) |
| **Wan 2.2 I2V-A14B** | **Oui** | Mac / CUDA | ~43 Go | 64–128 Go | Apache-2.0 (OK) | Optionnel externe (impossible sur M2 16 Go) |
| **FFmpeg — Animation caméra** | **Non (caméra)** | macOS / Windows / Linux | 0 Go | 4 Go | LGPL / GPL (binaire externe) | **Repli honnête** : conserve 100 % des pixels des images clés FLUX.2 Edit |

### Recommandation transparente sur MacBook Air M2 16 Go
- **Priorité continuité maximale (sans télécharger 18–45 Go ni swapper) :** générer l'image maîtresse + les angles avec `FLUX.2 EDIT` (déjà installé), puis animer par caméra FFmpeg (étiqueté clairement *« Animation d'image fixe (FFmpeg) — non vidéo IA »*).
- **Si vous souhaitez tester de la vraie vidéo IA I2V :** FastWan2.2-TI2V-5B via `mlx-video` représente ~18 Go de téléchargement supplémentaire (Apache-2.0 / MIT) — **non téléchargé sans votre validation préalable** ; sur 16 Go, attendez-vous à un risque de pression mémoire / swap.
