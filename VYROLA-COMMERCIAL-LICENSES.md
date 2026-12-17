# VYROLA ULTIMATE — Audit des licences commerciales (99,99 € TTC)

- **Date** : 17 décembre 2026
- **Version projet (`pyproject.toml`)** : `1.12.6` (**Apache-2.0**)
- **Modèle économique évalué** : vente logicielle locale en achat unique (**99,99 € TTC**), sans abonnement obligatoire ni frais d'API supportés par NEXORA, et **sans téléchargement automatique de modèles** (l'utilisateur télécharge explicitement les poids tiers).

> **Avertissement juridique** : ce document est un audit technique de conformité basé sur les licences publiques vérifiées le 17 décembre 2026. Il **ne remplace pas** une validation par un avocat / conseil en propriété intellectuelle avant mise en vente publique (notamment dans l'Union européenne).

## 1. Matrice des 16 entrées du registre (`mmv/vyrola/models_registry.py`)

| ID registre | Licence code / outil | Licence poids | Statut `commercial_status` | Action avant vente |
|---|---|---|---|---|
| `fastmetal_1_3b_qad` | FastVideo Apache-2.0 · `TAEHV`/`rife-mlx` MIT | Apache-2.0 (HF card vérifiée déc. 2026) | **`ok`** | Conserver notices Apache-2.0 / MIT |
| `fastmetal_5b_qad` | FastVideo Apache-2.0 · `TAEHV`/`rife-mlx` MIT | Apache-2.0 (HF card vérifiée déc. 2026) | **`ok`** | Conserver notices Apache-2.0 / MIT |
| `fastmetal_14b_qad` | FastVideo Apache-2.0 · `TAEHV`/`rife-mlx` MIT | Apache-2.0 (HF card vérifiée déc. 2026) | **`ok`** | Conserver notices Apache-2.0 / MIT |
| `fastwan21_1_3b` | FastVideo Apache-2.0 | Apache-2.0 | **`ok`** | Conserver notices Apache-2.0 |
| `fastwan_qad_fp8_1_3b` | FastVideo Apache-2.0 | Apache-2.0 *(HF card à re-vérifier)* | **`verify`** | Re-vérifier fiche HF avant promotion |
| `flux2_klein_4b` | `mflux` MIT | **Apache-2.0 (4B uniquement ; 9B est non-commercial)** | **`ok`** | Bloquer toute référence à `9B`/`dev` |
| `z_image_turbo` | `mflux` MIT | Apache-2.0 (HF card vérifiée déc. 2026) | **`ok`** | Conserver notices Apache-2.0 / MIT |
| `qwen3_4b_ollama` | Ollama MIT (outil externe) | **Apache-2.0** | **`ok`** | Recommandé par défaut |
| `qwen25_1_5b_ollama` | Ollama MIT (outil externe) | **Apache-2.0** | **`ok`** | Recommandé (léger) |
| `qwen25_7b_ollama` | Ollama MIT (outil externe) | **Apache-2.0** | **`ok`** | Recommandé (24 Go+) |
| `qwen3_tts_1_7b` | Outil externe | Apache-2.0 (HF card vérifiée déc. 2026) | **`ok`** | Conserver notice Apache-2.0 |
| **`qwen25_3b_ollama`** | Ollama MIT (outil externe) | **Qwen Research License — NON-COMMERCIAL** (`3B` & `72B` exclus d'Apache-2.0) | **`non_commercial`** | **Ne jamais recommander par défaut** ; avertissement affiché si déjà présent sur le poste |
| **`wan22_ti2v_5B`** | **WanGP Community License 2.0** | Poids Wan2.2 Apache-2.0 | **`verify`** | **Ne pas embarquer, distribuer ni « wrapper » WanGP dans le produit payant** sans licence commerciale écrite (§7.2). Laisser uniquement comme outil externe installé par l'utilisateur, ou retirer le pont si le conseil juridique le demande. |
| `cogvideox_5b_i2v` | Diffusers Apache-2.0 | CogVideoX LICENSE (commercial avec crédit) | **`verify`** | Respecter la mention de crédit requise |
| `ltx_2_5` | LTX-2.x Community License | LTX-2.x Community License (`< 10 M$` ARR) | **`verify`** | Vérifier *Attachment A* et seuil de revenus ; outil externe uniquement |
| **`minimax_h3`** | MiniMax H3 Community License | **Exclut UE / UK / KR / US** | **`excluded`** | **Interdit en distribution commerciale** (France/UE notamment) |

## 2. Composants tiers hors registre de modèles

- **`ComfyUI` (GPL-3.0)** : ne **pas** livrer dans l'installeur payant ; uniquement détection/lien vers une installation indépendante de l'utilisateur.
- **`FFmpeg` / `imageio-ffmpeg`** : vérifier la compilation exacte (`--enable-gpl` / `libx264` est **GPL-2.0+**). Pour distribuer un installeur commercial incluant un binaire FFmpeg avec `libx264`, prévoir une conformité GPL (mise à disposition du code source FFmpeg + notices, ou usage d'un binaire système / build LGPL + encodeurs matériels `VideoToolbox` / `NVENC`).
- **`Llama 3.2 3B`** : non promu comme modèle principal du registre, mais accepté dans `ollama.py` si l'utilisateur l'a déjà installé ; pour les utilisateurs situés dans l'UE (et l'éditeur en France), vérifier les clauses multimodales/territoriales de la *Llama 3.2 Community License*.
- **Modèles expressément exclus** : `FLUX.2-klein-9B`, `FLUX.2-klein-9B-KV`, `FLUX.2-dev`, `FLUX.1-dev`, `Apple FastFrames-S/L` (`apple-amlr`), `Lucy Edit Dev`, `MiniMax H3`, `Qwen2.5-3B` (usage commercial), `Qwen2.5-72B`.

## 3. Audit des actifs visuels (`assets/vyrola/` — 15 fichiers)

| Catégorie | Fichiers (`assets/vyrola/`) | Origine | Statut commercial |
|---|---|---|---|
| **Logo vectoriel original** (1 fichier) | `logo-vyrola.svg` (2,7 Ko, ajouté en `8fe0afc`) | SVG original créé dans le dépôt | **OK** (vérifier l'antériorité de la marque *VYROLA* / *NEXORA* séparément) |
| **8 WebP de base** (antérieurs à `8fe0afc`) | `cat-cinema.webp`, `cat-cuisine.webp`, `cat-doc.webp`, `cat-humour.webp`, `cat-music.webp`, `cat-pub.webp`, `hero-studio.webp`, `nexora-chip.webp` | Présents avant `8fe0afc` | **À réviser avant vente** (tracer l'origine exacte et les droits d'exploitation commerciale) |
| **6 WebP ajoutés en `8fe0afc`** | `insp-city.webp`, `insp-coast.webp`, `insp-nature.webp`, `insp-travel.webp`, `preview-welcome.webp`, `preview-welcome-thumb.webp` | 5 images générées (`generate_image`) + 1 miniature dérivée (`preview-welcome-thumb.webp`) | **À réviser / remplacer avant vente** (vérifier les conditions d'usage commercial de l'outil de génération d'images utilisé ou remplacer par des visuels sous licence commerciale établie / créés en interne) |

> **Total** : **14 fichiers `.webp` à valider juridiquement avant commercialisation** + `logo-vyrola.svg` original.

## 4. Fonctionnalité *Viral Recreate* & droit d'auteur

`mmv/vyrola/viral_recreate.py` **ne copie ni ne recadre** la vidéo de référence dans le rendu final : elle extrait uniquement des métadonnées structurelles (format, nombre de plans/coupes, durées, palette dominante, luminance moyenne, vignettes locales) pour générer un **nouveau storyboard original** sur un autre sujet. L'appel à `build_recreation_storyboard()` et à `POST /api/vyrola/viral/recreate` impose explicitement `rights_attested=True` (vérifié par `test_viral_recreate_requires_rights_attestation`).

## 5. Checklist de conformité minimale avant distribution payante

1. Inclure un fichier `THIRD-PARTY-NOTICES.txt` (Apache-2.0, MIT, et clauses FFmpeg/GPL selon le binaire embarqué).
2. Ne **jamais** inclure de poids de modèles IA ni `WanGP` / `ComfyUI` dans l'archive ou l'installeur vendu.
3. Confirmer par avis juridique le statut du pont optionnel `wangp_bridge.py` vis-à-vis de la section 7.2 de la *WanGP Community License 2.0*.
4. Valider les droits commerciaux des **14 fichiers `.webp`** de `assets/vyrola/` (et de `docs/design/vyrola-mockup-phase5.png`, à exclure de l'installeur client final si non destiné au public).
5. Vérifier le dépôt de marque et les CGV / mentions RGPD / droit de rétractation UE (contenus numériques).
