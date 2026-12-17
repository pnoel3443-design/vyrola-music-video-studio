# VYROLA ULTIMATE — Étude comparative des technologies open-source & sélection raisonnée

- **Date de vérification des sources** : 17 décembre 2026
- **Objectif** : sélectionner une pile **100 % locale, offline-first, commercialement saine** (achat unique, sans abonnement obligatoire ni frais API), couvrant macOS Apple Silicon (16 Go → 128+ Go) et Windows / Linux (CPU, NVIDIA, AMD), en distinguant strictement **licence du code**, **licence des poids**, **dépendances secondaires** et **niveau de preuve**.

> **Règle d'honnêteté** : les chiffres externes (blogs, GitHub, Hugging Face) sont explicitement attribués à leur source et au matériel de test ; ils ne sont **jamais** présentés comme des mesures VYROLA. Les mesures réelles sur le MacBook Air M2 16 Go de référence sont signalées comme telles.

---

## 1. Moteurs & modèles de génération vidéo locaux

| Technologie / Dépôt | Dernière activité / Stars (17/12/2026) | Catégorie | OS / Accélération | RAM / VRAM | Taille disque complète | Licence code | Licence poids | Statut commercial | Niveau de preuve VYROLA |
|---|---|---|---|---|---|---|---|---|---|
| **FastVideo / FastMetal-1.3B-QAD** (`hao-ai-lab/FastVideo`) | 2026-12-09 · 4 894★ | T2V 480p (3 steps DMD2, INT8 QAD) | macOS Apple Silicon (MLX) | ≥ 16 Go unifiée (pic MLX ~3,9 GiB publié) | **13,40 Go** mesuré (DiT ~1,5 Go + UMT5-XXL ~11,4 Go + VAE) | **Apache-2.0** (TAEHV & RIFE: **MIT**) | **Apache-2.0** *(carte HF primaire vérifiée)* | **OK** | CLI **réellement testé** sur M2 16 Go ; intégration VYROLA **intégrée, à valider sur Mac réel** |
| **FastVideo / FastMetal-5B-QAD** (`hao-ai-lab/FastVideo`) | 2026-12-09 · 4 894★ | T2V 480p/720p (3 steps DMD2, INT8 QAD, base Wan2.2 TI2V-5B — script MLX **T2V seul**) | macOS Apple Silicon (MLX) | ≥ 16 Go unifiée (pic MLX mesuré M2 : **5,994 GiB** à 640×352, **7,514 GiB** à 1280×704 ; 9,34 GiB publié M4 Max) | **19,52 Go** mesuré (DiT ~5,3 Go + UMT5-XXL ~11,4 Go + VAE) | **Apache-2.0** | **Apache-2.0** *(carte HF primaire vérifiée)* | **OK** | CLI **réellement testé** sur M2 16 Go ; intégration VYROLA **intégrée, à valider sur Mac réel** |
| **FastVideo / FastMetal-14B-QAD** | 2026-12-09 · 4 894★ | T2V 480p/720p (3 steps DMD2, INT8 QAD) | macOS Apple Silicon (MLX) | ≥ 24 Go (idéal ≥ 36 Go) | **~39–42 Go** (DiT ~15 Go + EMA + UMT5) | **Apache-2.0** | **Apache-2.0** *(carte HF primaire vérifiée)* | **OK** *(⚠️ issue #2016 : blocages signalés sur certains M4 Max)* | **Non testé** (expérimental / gros Mac uniquement) |
| **FastVideo / FastWan 2.1/2.2 (CUDA)** | 2026-12-09 · 4 894★ | T2V 1.3B, TI2V 5B, 14B (3 steps DMD2) | Linux natif / Windows WSL2 (CUDA 12.6/13.0) | 12–24+ Go VRAM | ~14–30+ Go | **Apache-2.0** | **Apache-2.0** *(cartes HF primaires vérifiées)* | **OK** | **Intégré, non testé sur matériel réel** (pas de GPU NVIDIA) |
| **Wan 2.2** (`Wan-Video/Wan2.2`) | 2025–2026 | T2V-A14B, I2V-A14B, TI2V-5B | Linux/Windows CUDA (Diffusers, ComfyUI, WanGP) ; MLX via `mlx-video` | TI2V-5B : 24 Go VRAM officiel (12–16 Go avec offload) ; A14B : 24–80 Go | ~15–60+ Go | **Apache-2.0** | **Apache-2.0** *(carte HF primaire vérifiée)* | **OK** | **Intégré via bridge/ComfyUI, non testé sur matériel réel** |
| **LTX-2 / LTX-2.3 / LTX-2.5** (`Lightricks/LTX-2`) | 2026-11-24 · 10 688★ | T2V / I2V / A2V joint audio-vidéo (22B) | CUDA (32 Go VRAM officiel pour 2.5) ; macOS MLX via `dgrauet/ltx-2-mlx` / Phosphene | 24–32+ Go recommandé (16 Go via Q4/streaming lent, ex. Phosphene 27,5 Go) | ~19–110 Go | **Apache-2.0** | **LTX-2.x Community License** (gratuit commercial < 10 M$/an de CA ; payant ≥ 10 M$/an ; Art. 53(2) EU AI Act) | **Conditionnel** *(installation externe par l'utilisateur, jamais embarqué ; licence acceptée par l'utilisateur)* | **Intégré via Phosphene, non testé par VYROLA** (réf. user : Phosphene LTX 2.5 5s 720p en 9 min 08 s sur M2 16 Go) |
| **Phosphene** (app macOS MLX) | 2026 (v5.2.10) | Studio HTTP local Apple Silicon (LTX 2.5, etc.) | macOS Apple Silicon uniquement | ≥ 16 Go | Variable (27,5 Go LTX 2.5 4-bit) | **MIT** | Selon modèle (LTX-2.x OK UE < 10 M$ ; **MiniMax H3 EXCLU UE/UK/US/KR**) | **Externe** *(mention requise : « Video rendering provided by Phosphene when installed »)* | **Intégré, non testé sur Mac par VYROLA** (contrat HTTP testé via mocks) |
| **WanGP** (`deepbeepmeep/WanGP`, ex-Wan2GP) | 2026-12-16 · 13 273★ | Super-app T2V/I2V (Wan 2.1/2.2, LTX, etc.), ultra-optimisé faible VRAM (int8/fp8/gguf/nvfp4) | Windows **natif** (NVIDIA GTX 10XX+ & AMD RDNA 2–4), Linux, macOS (précoce) | Dès **4–6 Go VRAM** + 8–16 Go RAM | Variable | **WanGP Community License 2.0** *(interdit vente/rebranding/embarquement dans produit payant ; crédit requis en cas de vente directe d'une sortie)* | Selon modèle | **Externe optionnel uniquement** *(jamais bundlé, jamais rebrandé, mention obligatoire)* | **Intégré via bridge, non testé sur Windows réel** |
| **ComfyUI** (`Comfy-Org/ComfyUI`) | 2026-12-17 · 151 716★ | Orchestrateur graphe nœuds (Wan 2.2, LTX, FLUX, Z-Image) | Windows / Linux / macOS | Selon workflow | ~2–5 Go + modèles | **GPL-3.0** | Selon modèle et custom nodes | **Externe optionnel uniquement** *(processus séparé / HTTP, jamais lié statiquement)* | **Intégré via API HTTP, non testé sur GPU réel** |
| **Diffusers** (`huggingface/diffusers`) | 2026-12-17 · 35 118★ | Bibliothèque Python référence (Windows/Linux CUDA/ROCm natif) | Windows natif / Linux / macOS MPS | 8–48+ Go VRAM | Selon modèle | **Apache-2.0** | Selon modèle | **OK** *(meilleure base Apache-2.0 native Windows sans WSL2 et sans restriction WanGP)* | **Référence Windows recommandée** (adaptateur direct CUDA en feuille de route) |
| **mlx-video** (`Blaizzy/mlx-video`) | Dernier commit mai 2026 (selon source externe) | MLX LTX-2/2.3 & Wan 2.2 T2V/TI2V-5B/I2V-14B | macOS Apple Silicon | ≥ 24–64 Go | ~20–45 Go | **MIT** | Selon modèle | **OK** *(maintenance à surveiller ; utile comme future piste I2V Wan 2.2 MLX)* | **Non intégré / veille active** |
| **HunyuanVideo-1.5** (`Tencent-Hunyuan/HunyuanVideo-1.5`) | 2026-04-10 · 4 635★ | Vidéo générative | CUDA (lourd) | 24–80 Go VRAM | > 30 Go | Licence Tencent Community (`NOASSERTION`) | Restrictions commerciales/territoriales | **Exclu par défaut** *(licence non permissive)* | **Exclu** |
| **MiniMax H3 / FastH3** | 2026 | Vidéo + audio + réf. | CUDA / MLX | 32–144 Go | ~144 Go | FastVideo Apache-2.0 | **MiniMax H3 Community License** *(exclut UE, UK, Corée du Sud, États-Unis)* | **EXCLU** *(bloqué dans VYROLA)* | **Exclu et bloqué** |
| **FFmpeg `ffmpeg_motion`** | 9.0.2 | Animation caméra d'images fixes (zoom/pan/drift) | macOS / Windows / Linux (CPU) | < 1 Go RAM | ~70 Mo | LGPL / GPL selon build | N/A | **OK** *(toujours étiqueté **« animation caméra, PAS vidéo IA »**)* | **Réellement testé** |

---

## 2. Génération d'images locales (pour `T2I → I2V` et `MAGIC EXPRESS`)

| Technologie / Modèle | Activité / Stars | OS / Accélération | RAM / VRAM | Taille | Licence code | Licence poids | Statut commercial |
|---|---|---|---|---|---|---|---|
| **mflux** (`mflux-community/mflux`) | 2026-12-17 · 2 739★ | macOS Apple Silicon (MLX natif) | 6–16+ Go (streaming SSD dès 8 Go) | CLI légère | **MIT** | Selon modèle | **OK** — moteur T2I prioritaire sur Mac |
| **FLUX.2 [klein] 4B** (`black-forest-labs/FLUX.2-klein-4B`) | 2026 | MLX (`mflux`) & CUDA (Diffusers/ComfyUI) | ~8–11 GiB MLX (4-bit) / ~13 Go VRAM | **~4,3 GiB** (4-bit MLX) / ~10 Go (int8) | Diffusers Apache-2.0 / mflux MIT | **Apache-2.0** *(carte HF primaire vérifiée — ⚠️ 9B est Non-Commercial !)* | **OK** — 4B uniquement (T2I + édition) |
| **Z-Image-Turbo** (`Tongyi-MAI/Z-Image-Turbo`) | 2026-02-09 · 12 274★ | MLX (`mflux`) & CUDA (Diffusers/ComfyUI) | **~5,5 GiB** MLX (4-bit) / ~16 Go VRAM | **~5,5 GiB** (4-bit MLX) / ~11–15 Go | **Apache-2.0** | **Apache-2.0** *(carte HF primaire vérifiée)* | **OK** — excellent sur Mac 16 Go |
| **FLUX.1-dev / FLUX.2-klein-9B / FLUX 3 Klein / Qwen-Image 2.1** | 2024–2026 | — | — | — | — | Non-commercial / seuil 5 M$ / recherche | **Exclus par défaut** |

---

## 3. Accélération, décodage, interpolation & upscaling

| Composant | Rôle | Licence | Remarque & décision VYROLA |
|---|---|---|---|
| **TAEHV** (`madebyollin/taehv`) | Décodeur latent Wan ultra-rapide (~22 Mo) | **MIT** | **Retenu par défaut** (2,3 s vs ~200 s Wan VAE sur M2). |
| **Practical-RIFE / rife-mlx** (`hzwer/Practical-RIFE`) | Interpolation temporelle ×2 (MS-SSIM ~0,97) | **MIT** | **Retenu en mode `MAGIC TURBO`** (`--fast`). Désactivé par défaut en `PREMIUM`/`CINEMA`. |
| **Fast Spatial** (FastVideo `--fast-spatial`) | Débruitage demi-résolution + upscale pixel | Apache-2.0 | **Désactivé par défaut** (perte de qualité sévère constatée sur M2 : 12,24 s mais rendu dégradé). |
| **REFINE** (FastVideo `--refine`) | Deuxième passe latente | Apache-2.0 | **Désactivé par défaut** (aucun gain visuel probant constaté sur M2 : 45,60 s). |
| **Encodeur texte UMT5-XXL** (dans FastMetal) | Encodage prompt (11,36 Go FP16/BF16) | Apache-2.0 | **Jamais remplacé par un encodeur incompatible**. Chargé **une seule fois par projet** via pré-encodage batch + cache persistant `~/.cache/fastvideo/prompt_embeds/`. |
| **Real-ESRGAN ncnn Vulkan** | Upscaling image/vidéo IA externe | MIT / BSD-3 *(vérifier poids)* | **Optionnel externe** (détecté si installé, jamais auto-téléchargé). |
| **SeedVR2-3B / 7B** (`ByteDance-Seed/SeedVR2`) | Restauration vidéo diffusion 1-step | **Apache-2.0** *(attention aux wrappers GPL)* | **Veille / future intégration workstation** (≥ 16–24 Go VRAM pour cohérence temporelle batch ≥ 5). |
| **FFmpeg Lanczos** | Mise à l'échelle déterministe | LGPL / GPL selon build | **Retenu par défaut** — toujours étiqueté honnêtement *« agrandi »*. |

---

## 4. Voix locale (TTS), narration & lip-sync

| Composant | Activité / Stars | Français | Licence code | Licence poids / dép. | Statut commercial |
|---|---|---|---|---|---|
| **macOS `say` / Windows SAPI** | Natif OS | Oui (voix système) | OS propriétaire | Usage local uniquement, non redistribué | **OK (intégré par défaut)** |
| **Kokoro-82M / `kokoro-onnx`** | 2026-12-15 · 2 990★ | 1 voix FR (`ff_siwis`, CC BY) | **MIT** | **Apache-2.0** *(⚠️ `espeak-ng` + `phonemizer-fork` **GPL-3.0+** pour non-mandarin)* | **Optionnel externe** *(ne pas bundler `espeak-ng` GPL)* |
| **Piper TTS** (`OHF-Voice/piper1-gpl`) | 2026-12-15 · 6 652★ | Oui (selon `.onnx`) | **GPL-3.0** | Variable par voix `.onnx` | **CLI externe uniquement** |
| **Qwen3-TTS** (0.6B / 1.7B) | Janv. 2026 | **Oui** (10 langues) | **Apache-2.0** | **Apache-2.0** *(carte HF primaire vérifiée)* | **OK (recommandé en détection future ; clonage bloqué sans consentement vérifié)** |
| **Chatterbox Multilingual v3** | Archivé août 2026 · 28 888★ | Oui (23 langues) | **MIT** | **MIT** *(watermark PerTh intégré ; non maintenu depuis août 2026)* | **Non retenu comme défaut** *(projet retiré)* |
| **XTTS-v2 / F5-TTS / ChatTTS** | — | — | — | CPML / CC-BY-NC-4.0 / AGPL | **Exclus** |
| **MuseTalk 1.5** | 2026-12-17 · 7 255★ | Oui | **MIT** | Vérifier sous-dép. (DWPose, Whisper, face-parsing) | **À vérifier avant bundling** |
| **EchoMimicV3 / MultiTalk / Wan2.2-S2V-14B** | 2026 | — | **Apache-2.0** | **Apache-2.0** *(S2V-14B : ~80 Go VRAM)* | **Workstation / futur** |
| **LatentSync 1.5/1.6** | 2025 | — | Apache-2.0 | CreativeML OpenRAIL++-M | **À vérifier** |
| **Wav2Lip / LivePortrait `buffalo_l`** | — | — | — | Non-commercial | **Exclus** |

---

## 5. Sélection raisonnée par palier matériel

| Palier matériel | Moteur vidéo IA recommandé | Moteur image IA local (T2I) | Modes recommandés | Notes critiques |
|---|---|---|---|---|
| **Mac Apple Silicon 16 Go** *(réf. MacBook Air M2)* | **FastMetal-1.3B-QAD** (480p rapide) ou **FastMetal-5B-QAD** (640×352 / 704×1280, plus lent). I2V : **Phosphene** (externe, si installé). | **mflux** + **Z-Image-Turbo** (4-bit, ~5,5 GiB) ou **FLUX.2-klein-4B** (4-bit, ~4,3 GiB) | `EXPRESS` (image + caméra) · `TURBO` (FastMetal + RIFE + TAEHV) · `PREMIUM` (FastMetal 5B sans RIFE) | 1 seul moteur lourd à la fois ; pré-encodage batch UMT5 ; `5B` encode sur CPU par défaut ; éviter 14B. |
| **Mac Apple Silicon 24–32 Go** | **FastMetal-5B-QAD** (704×1280) ; **Phosphene LTX-2.3/2.5** (externe, I2V) | **mflux** (`FLUX.2-klein-4B` / `Z-Image-Turbo` 8-bit) | `TURBO` · `PREMIUM` · `CINEMA` | Possible essai `--text-encoder-device mps` en mode expert (à mesurer). |
| **Mac Apple Silicon 36–128+ Go** | **FastMetal-5B-QAD** (stable), **FastMetal-14B-QAD** *(expérimental, issue #2016)*, **Phosphene LTX-2.5** | **mflux** BF16/8-bit | Tous | Ne jamais appliquer les limites du M2 16 Go. |
| **Windows / Linux NVIDIA 6–8 Go VRAM** | **WanGP** (externe natif, int8/gguf/fp8, offload RAM) — *aucune obligation WSL2* | Diffusers / ComfyUI (4-bit) | `EXPRESS` · `TURBO` | Respecter WanGP Community License 2.0 (externe). |
| **Windows / Linux NVIDIA 12–16 Go VRAM** | **WanGP** (natif Windows) · **FastWan 2.1/2.2** (Linux natif ou WSL2) · **ComfyUI** (Wan 2.2 TI2V-5B) | **FLUX.2-klein-4B** / **Z-Image-Turbo** (Apache-2.0) | `TURBO` · `PREMIUM` | Préférer un moteur natif Windows (Diffusers/WanGP/ComfyUI) à WSL2 dès que disponible. |
| **Windows / Linux NVIDIA 24–48+ Go VRAM** | **FastWan 5B/14B** · **Diffusers / ComfyUI Wan 2.2 TI2V-5B / A14B** · **LTX-2.5** (< 10 M$) | **FLUX.2-klein-4B** / **Z-Image-Turbo** BF16 | Tous (`CINEMA` plein potentiel) | Exploiter la VRAM complète, sans brider au profil M2. |
| **Windows / Linux AMD RDNA 2–4** | **WanGP** (natif Windows/Linux AMD) · **ComfyUI / Diffusers ROCm** (Linux) | ComfyUI / DirectML (lent) | `EXPRESS` · `TURBO` | Vérifier la VRAM dédiée AMD, pas `nvidia_vram_gb`. |
| **Mac Intel / PC CPU seul / < 8 Go RAM** | **Aucun moteur vidéo IA local** — `ffmpeg_motion` (animation caméra) | Aucun local (import d'images utilisateur) | `EXPRESS` uniquement | Étiquetage clair *« PAS de vidéo IA »*. |
