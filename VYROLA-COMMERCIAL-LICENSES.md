# VYROLA — Audit des licences commerciales (Phase 7 — mis à jour le 17 décembre 2026)

Objet : distinguer rigoureusement **licence du code**, **licence des poids/modèles** et
**licence des dépendances** pour chaque moteur/outil relié à VYROLA (achat local,
sans abonnement imposé ni frais API supportés par NEXORA).

> **Avertissement juridique :** ce document est un audit technique fondé sur les dépôts
> GitHub officiels (interrogés via API GitHub le 17/12/2026) et les annonces/licences
> publiées par les éditeurs. **Il ne remplace pas l'avis d'un avocat spécialisé en
> propriété intellectuelle / droit du logiciel libre.** Tout composant marqué
> `Licence à vérifier` ou `Exclu` ne doit **pas** être embarqué dans une distribution
> commerciale sans validation préalable.

## 1. Légende des statuts

- **`Validé réellement`** : licence vérifiée directement dans le dépôt/API officiel, compatible avec le mode d'intégration retenu.
- **`Licence à vérifier`** : point précis (clause Attachment A, carte Hugging Face des poids, dépendance transitive) à valider avant mise en vente.
- **`Externe uniquement`** : licence copyleft (GPL) ou communautaire interdisant l'incorporation — VYROLA n'embarque rien et appelle uniquement un outil installé par l'utilisateur.
- **`Bloqué` / Exclu** : licence non commerciale, restriction géographique (ex. UE) ou conflit juridique — **jamais proposé par défaut ni redistribué**.

## 2. Matrice complète (code · poids · dépendances · verdict)

| Composant | Licence code | Licence poids / modèles | Dépendances notables | Redistribution par VYROLA | Statut / Verdict |
|---|---|---|---|---|---|
| **Mondo Music Video 1.12.6 + VYROLA / NEXORA** | Apache-2.0 (vérifier `LICENSE` racine et `NOTICE`) | Aucun | `fastapi` (MIT), `uvicorn` (BSD-3), `librosa` (ISC), `Pillow` (HPND), `oap`, `open-prop-protocol` | Oui (code source propre) | `Licence à vérifier` (audit complet des dépendances Python `pip-licenses` avant vente) |
| **FastVideo** (`hao-ai-lab/FastVideo`, v0.2.1) | **Apache-2.0** (vérifié API GitHub) | Selon modèle | `torch==2.12.0` (BSD-3), `diffusers`/`transformers`/`accelerate` (Apache-2.0), `flashinfer-python` (Apache-2.0, Linux) | Non (venv isolé créé sur accord utilisateur) | `Validé réellement` (code & intégration CLI/venv isolé) |
| **FastWan2.1 / FastWan2.2 / FastWan-QAD / FP8** | **Apache-2.0** (scripts FastVideo) | **Apache-2.0** (poids Wan2.1/2.2 & FastWan-QAD annoncés Apache-2.0) | `fastvideo-kernels` (Apache-2.0), `madebyollin/taehv` (**MIT**), `SageAttention` (**Apache-2.0**) | Non (téléchargé depuis HF sur accord utilisateur) | `Licence à vérifier` (relire la carte HF exacte de chaque checkpoint `FastWan-QAD-*` avant mise en avant commerciale) |
| **FastMetal-QAD** (1.3B / 5B / 14B, MLX Apple Silicon) | **Apache-2.0** (FastVideo) | Distillés depuis Wan2.1/2.2 (Apache-2.0) — cartes HF `FastVideo/FastMetal-*-QAD` | `ml-explore/mlx` (**MIT**), TAEHV vendored (**MIT**), MLX RIFE (**MIT**) | Non (téléchargé depuis HF sur accord utilisateur) | `Licence à vérifier` (relire le fichier `LICENSE` / YAML des 3 dépôts HF `FastMetal-{1.3B,5B,14B}-QAD`) |
| **Wan2.1 / Wan2.2** (`Wan-Video/Wan2.2`) | **Apache-2.0** (vérifié API GitHub) | **Apache-2.0** (HF `Wan-AI`) | PyTorch / Diffusers | Non | `Validé réellement` (téléchargement externe utilisateur) |
| **MLX** (`ml-explore/mlx`) | **MIT** (vérifié API GitHub) | — | macOS 14+ / Metal | Non (pip dans venv FastVideo) | `Validé réellement` |
| **Ollama** (`ollama/ollama`) | **MIT** (vérifié API GitHub) | Variable selon modèle (`llama3.2`: Llama 3.2 Community, `qwen2.5`: Apache-2.0, `mistral`: Apache-2.0) | Go / llama.cpp (MIT) | Non (installé par l'utilisateur) | `Validé réellement` (privilégier les suggestions Apache-2.0 comme `qwen2.5` pour usage commercial sans clause) |
| **Phosphene** (app macOS MLX) | **MIT** (app) | Selon modèle (LTX-2.x, MiniMax H3…) | MLX | Non (installé par l'utilisateur) | `Validé réellement` en `Externe uniquement` avec divulgation UI/doc (« uses Phosphene ») |
| **LTX-2.x / LTX-2.5** (`Lightricks/LTX-2`) | LTX-2.x Community License (11 août 2026) | LTX-2.x Community License (11 août 2026) | PyTorch / MLX | Non (téléchargé dans Phosphene/ComfyUI) | `Licence à vérifier` — **gratuit si CA annuel < 10 M$** (incl. affiliés), utilisable dans l'UE (Art. 53(2) AI Act), **MAIS vérifier Attachment A (clause de non-concurrence vs LTX Studio)** |
| **WanGP / Wan2GP** (`deepbeepmeep`) | **WanGP Community License 2.0** | Selon modèle | PyTorch / CUDA / ROCm | Non (bridge externe sur venv WanGP) | `Externe uniquement` — usage local gratuit & sorties vendables avec crédit ; **interdiction de vendre/rebrander/embarquer WanGP dans un produit payant ou SaaS** sans accord |
| **ComfyUI** (`Comfy-Org/ComfyUI`) | **GPL-3.0** (vérifié API GitHub) | Selon modèle | Custom nodes (licences hétérogènes) | Non (API HTTP locale uniquement) | `Externe uniquement` — ne jamais copier/embarquer de code ComfyUI dans VYROLA |
| **FFmpeg** (système ou `imageio-ffmpeg` v9.0.2) | **LGPL-2.1+ / GPL-2.0+** (les builds avec `libx264` sont **GPL**) | — | `libx264` (**GPL-2.0+**) | Non embarqué directement (utilisateur ou roue `imageio-ffmpeg` séparée) | `Licence à vérifier` — si un installeur commercial redistribue un binaire FFmpeg compilé avec `libx264`, fournir les licences et l'offre de code source correspondante (GPL), ou utiliser un build LGPL / laisser l'utilisateur installer FFmpeg (`brew`/`winget`) |
| **Whisper.cpp / faster-whisper** | **MIT** (vérifié API GitHub) | **MIT** (OpenAI Whisper) | CTranslate2 (MIT) | Non | `Validé réellement` |
| **Kokoro-82M / kokoro-onnx** (`hexgrad/kokoro`, `thewh1teagle/kokoro-onnx`) | **Apache-2.0** / **MIT** (vérifiés API GitHub) | **Apache-2.0** (`ff_siwis` FR : vérifier attribution CC BY SIWIS) | **`espeak-ng` + `phonemizer-fork` = GPL-3.0-or-later** (obligatoire hors mandarin) ; `misaki` = Apache-2.0 ; `onnxruntime` = MIT | Non tant que `espeak-ng` reste lié | `Licence à vérifier` — **NE PAS embarquer `libespeak-ng` dans un binaire fermé** ; appel externe isolé ou respect intégral GPL-3.0 |
| **Piper TTS** (`OHF-Voice/piper1-gpl`) | **GPL-3.0** (⚠️ l'ancien `rhasspy/piper` MIT a été **archivé en oct. 2025**) | **Variable par voix** (certaines sont recherche uniquement / NC !) | `espeak-ng` (GPL-3.0+) | Non (binaire CLI installé par l'utilisateur) | `Externe uniquement` — **correction de l'audit précédent** (qui le listait à tort MIT) ; vérifier la licence individuelle de chaque fichier `.onnx` |
| **macOS `say` / Windows SAPI** | Intégré à l'OS | Voix système OS | Aucune | Non | `Validé réellement` (usage local via CLI OS, aucune redistribution de voix) |
| **Wan2.2-S2V-14B** (`Wan-AI/Wan2.2-S2V-14B`) | **Apache-2.0** | **Apache-2.0** (vérifié fiche HF, aucune revendication sur les sorties) | Diffusers / PyTorch (~80 Go VRAM annoncés) | Non | `Validé réellement` (licence) / `Non compatible` sur machines grand public 16 Go |
| **MuseTalk 1.5** (`TMElyralab/MuseTalk`) | **MIT** (vérifié API GitHub) | MIT annoncés | DWPose, whisper-tiny, face parsing (vérifier chacune) | Non | `Licence à vérifier` (sous-dépendances & modèle de parsing facial) |
| **EchoMimicV3** (`antgroup/echomimic_v3`) | **Apache-2.0** (vérifié API GitHub) | Apache-2.0 (vérifier carte HF) | `chinese-wav2vec2-base` (MIT), Wan2.1 VAE (Apache-2.0) | Non | `Licence à vérifier` |
| **MultiTalk / InfiniteTalk** (`MeiGen-AI/MultiTalk`) | **Apache-2.0** (vérifié API GitHub) | Vérifier carte HF | Wav2Vec2 / Wan2.1 | Non | `Licence à vérifier` |
| **LatentSync 1.5 / 1.6** (`bytedance/LatentSync`) | **Apache-2.0** (vérifié API GitHub) | **CreativeML OpenRAIL++-M** (restrictions d'usage) | Diffusers | Non | `Licence à vérifier` |
| **LivePortrait** | **MIT** (code) | **InsightFace `buffalo_l` par défaut = NON COMMERCIAL** | InsightFace | Non | **`Bloqué` (Exclu)** tant qu'il dépend de `buffalo_l` |
| **MiniMax H3** (Phosphene / FastH3 / WanGP) | Community License | **Exclut explicitement UE, R.-U., Corée du Sud, É.-U.** | — | Non | **`Bloqué` (Exclu)** — interdit en France/UE, jamais activé par défaut |
| **YuE2** (musique IA) | Non commercial | **Poids & tokenizer NON COMMERCIAUX** | — | Non | **`Bloqué` (Exclu)** |
| **Lucy Edit Dev** | Non commercial | Non commercial | — | Non | **`Bloqué` (Exclu)** |
| **Wav2Lip** | Non commercial / NC | **Usage commercial interdit** | — | Non | **`Bloqué` (Exclu)** |
| **XTTS v2 / F5-TTS / ChatTTS** | CPML / MIT / AGPL-3.0 | **Non commercial / CC-BY-NC-4.0** | — | Non | **`Bloqué` (Exclu)** |

## 3. Conséquences directes pour l'architecture VYROLA

1. **Règle d'or de distribution** : VYROLA ne distribue **aucun poids IA**, **aucun binaire GPL** (ni ComfyUI, ni Piper, ni WanGP, ni `libespeak-ng` lié statiquement), ni **aucun modèle exclu** (MiniMax H3, YuE2, Wav2Lip, XTTS v2, F5-TTS, ChatTTS, LivePortrait/buffalo_l, Lucy Edit Dev).
2. **Moteurs prioritaires commercialement propres** (après vérification finale des cartes HF) :
   - **Vidéo NVIDIA (Linux / Windows WSL2)** : `FastVideo` + `FastWan-QAD` / `FastWan2.1` / `FastWan2.2` (Apache-2.0, TAEHV MIT, venv isolé).
   - **Vidéo Apple Silicon (macOS 14+)** : `FastVideo` + `FastMetal-QAD` (Apache-2.0 / MLX MIT / TAEHV MIT / RIFE MIT, venv isolé, T2V) ; `Phosphene` (MIT) uniquement comme application externe optionnelle avec divulgation.
   - **Écriture / scénarios** : `Ollama` (MIT) avec recommandation de modèles **Apache-2.0** (`qwen2.5:3b`, `qwen2.5:7b`, `mistral`).
   - **Sous-titres / transcription** : `whisper.cpp` / `faster-whisper` (MIT).
   - **Montage / export** : `FFmpeg` installé par l'utilisateur (`brew`/`winget`) ou avec conformité GPL complète si un build `libx264` est fourni.
   - **Voix (TTS)** : voix système OS (`say` / Windows SAPI) par défaut ; `Kokoro-ONNX` et `Piper` uniquement via processus externe / environnement utilisateur avec avertissement GPL-3.0 (`espeak-ng` / `piper1-gpl`).
3. **Actions juridiques obligatoires avant mise en vente** :
   - [ ] Lire et archiver le texte brut des licences HF des checkpoints `FastWan-QAD-*` et `FastMetal-*-QAD`.
   - [ ] Valider par avocat la clause Attachment A de `LTX-2.x` si VYROLA mentionne Phosphene/LTX dans sa documentation commerciale.
   - [ ] Vérifier `pip-licenses` sur le venv de production VYROLA (y compris `oap` et `open-prop-protocol`).
   - [ ] Statuer sur le mode de fourniture de FFmpeg (`brew`/`winget` recommandé pour éviter d'embarquer un binaire `libx264` GPL).
   - [ ] Conserver les mentions d'attribution visibles (`Phosphene`, `WanGP`, `Apache-2.0 NOTICE`, `MIT`) dans l'application et le dossier `docs/`.

## 4. Points conservés des sources et date de relevé

- Relevé GitHub API (SPDX, `archived=false`) effectué le **17 décembre 2026** pour : `hao-ai-lab/FastVideo`, `Wan-Video/Wan2.2`, `ml-explore/mlx`, `ggml-org/whisper.cpp`, `SYSTRAN/faster-whisper`, `ollama/ollama`, `madebyollin/taehv`, `thu-ml/SageAttention`, `hexgrad/kokoro`, `thewh1teagle/kokoro-onnx`, `Comfy-Org/ComfyUI`, `OHF-Voice/piper1-gpl`, `TMElyralab/MuseTalk`, `bytedance/LatentSync`, `antgroup/echomimic_v3`, `MeiGen-AI/MultiTalk`.
- Aucune licence n'a été contournée ni acceptée automatiquement à la place de l'utilisateur (ex. Phosphene HTTP 451 `licence_required` bloqué proprement).
