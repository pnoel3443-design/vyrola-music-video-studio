# NEXORA MAGIC ENGINE — Moteur technologique commun (Phase 5)

**Nom officiel : NEXORA MAGIC ENGINE** — la technologie partagée par
**VYROLA** (49,99 € TTC visé) et, plus tard, **VIDEOLOOP AI ULTIMATE**
(99,99 € TTC visé). Une seule architecture, deux logiciels, **aucune
duplication inutile**. Les tarifs sont des objectifs commerciaux : aucune
fonctionnalité de paiement n'est implémentée.

## 1. Architecture

```
mmv/nexora/                     ← couche commune, SANS interface graphique
├── engine.py                   ← registre unifié (7 moteurs), statuts honnêtes
└── resources.py                ← budget RAM/disque, 1 moteur lourd à la fois

mmv/vyrola/...                  ← moteurs existants RÉUTILISÉS (jamais copiés)
├── video_engines/phosphene.py  ← Phosphene / LTX (Mac Apple Silicon)
├── video_engines/wangp.py      ← WanGP (Windows NVIDIA/AMD)
├── video_engines/ffmpeg_motion.py ← animation caméra réelle (honnête)
├── voice.py                    ← narration locale (macOS say / Piper)
├── montage.py                  ← FFmpeg montage + audio multi-pistes
├── safety.py                   ← MAGIC SAFETY (essentiel, non désactivable)
├── models_registry.py          ← registre modèles (avant tout téléchargement)
└── render_queue.py             ← files d'attente, reprise, rejeu
```

- **Indépendant de l'UI** : tout est importable ; VYROLA et VIDEOLOOP peuvent
  consommer les mêmes modules sans rien dupliquer.
- **Contrat unifié** : chaque moteur expose `status ∈ {installé et testé,
  installé non testé, compatible en théorie, non installé, non recommandé,
  incompatible, service externe payant}` + notes de licence + modèles.
- **Gestion des ressources** : `check_memory_budget()` refuse proprement un
  travail qui ne rentre pas ; `one_heavy_engine_at_a_time()` empêche de
  charger Phosphene + WanGP + ComfyUI simultanément.
- **Zéro dépendance lourde** dans la couche commune.

## 2. Registre des moteurs (état réel, décembre 2026)

| id | Rôle | Lourds | Licence | État dans le sandbox Linux |
|---|---|---|---|---|
| `ollama` | scénarios, textes, prompts | non | MIT | selon machine |
| `comfyui` | génération d'images | oui | GPL-3.0 (API seule, install externe) | compatible en théorie |
| `phosphene` | vidéo IA Mac (LTX 2.5) | oui | app MIT + licence poids LTX-2.x | incompatible ici (Apple Silicon only) |
| `wangp` | vidéo IA Windows (NVIDIA/AMD) | oui | WanGP Community 2.0 | incompatible ici |
| `ffmpeg` | montage, sous-titres, export | non | LGPL/GPL | **installé et testé** |
| `voice` | narration locale | non | macOS say / Piper MIT | non installé ici |
| `safety` | MAGIC SAFETY | non | code projet Apache 2.0 | **installé et testé** |

## 3. Modes de production (MAGIC ENGINE AUTO)

| Mode | Usage | Résolution | Référence mesurée |
|---|---|---|---|
| **MAGIC FAST** | machines modestes, itérations rapides | 480p-720p, plans courts | LTX-Video 2B distilled « 15× plus rapide » (dossier §13) |
| **MAGIC BALANCED** | compromis qualité/mémoire/vitesse | 720p | **LTX 2.5 4-bit : 5 s / 1280x720 en 9 min 08 s sur M2 16 GB (mesuré par l'utilisateur)** |
| **MAGIC ULTRA PREMIUM** | meilleure qualité réelle du matériel | 1080p+ | LTX 2.5 qualité `high` / `standard` |

L'analyse automatique (OS, CPU, RAM, GPU, VRAM, Apple Silicon, NVIDIA, AMD,
disque, moteurs installés, modèles disponibles) est servie par
`GET /api/vyrola/nexora` + `GET /api/vyrola/engines`. **Jamais** un moteur
incompatible n'est présenté comme opérationnel ; estimations et mesures sont
toujours distinguées.

## 4. Recherche de moteurs plus rapides (état des lieux, §13 du brief)

| Solution | Vitesse documentée | VRAM/RAM | Licence code | Licence poids | Statut décision |
|---|---|---|---|---|---|
| **LTX-Video 2B 0.9.8 distilled** | « 15× faster, real-time capable » ; 5 s 768x512 en 45-90 s sur RTX 4090 | 8-12 Go (distillé) | Apache 2.0 | OpenRail-M / LTXV Open Weights (seuil 10 M$) | **Candidat MAGIC FAST** — à connecter via ComfyUI/WanGP, jamais téléchargé automatiquement |
| LTX-Video 13B distilled / FP8 | rapide, plus de qualité | 12-16 Go | Apache 2.0 | idem | option qualité supérieure Windows |
| WanGP (multi-moteurs) | optimisé (quantifié INT8/FP8/GGUF) | 4-8 Go | Community 2.0 | selon modèles | déjà intégré (adaptateur) |
| Phosphene + LTX 2.5 4-bit | **9 min 08 s pour 5 s sur M2 (mesuré)** | 16 Go unifiés | MIT | LTX-2.x Community | **moteur de référence Mac** |
| Phosphene `quality=quick` | plus rapide que `balanced` (grille du panneau) | idem | idem | idem | exposé dans l'adaptateur (qualité `fast`) |

Aucun moteur validé n'est remplacé sur la base de promesses : LTX-2B reste un
ajout futur côté Windows/FAST, sans menacer la référence LTX 2.5.

## 5. Connexion future VIDEOLOOP (préparée, non réalisée)

- VIDEOLOOP consommera `mmv/nexora` + `mmv/vyrola/{montage,export,voice}` via
  la même API Python — **sans modifier VIDEOLOOP cette phase**.
- La timeline professionnelle, MAGIC LOOP et MAGIC SPEED restent des
  fonctionnalités **propres à VIDEOLOOP** (interface distincte, identité bleu
  électrique conservée).
- Les files d'attente et le registre de modèles sont déjà mutualisables
  (`home/models-shared/`).

## 6. Ce que NEXORA n'est pas

- Pas un service payant, pas un abonnement, pas de crédits.
- Pas une promesse de fonctionnement sur toutes les machines : les moteurs IA
  exigent du matériel compatible (documenté par statut honnête).
- Pas une IA « magique » simulée : sans moteur installé, VYROLA garde le
  storyboard, le montage FFmpeg, la narration (si dispo) et l'export.
