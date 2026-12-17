# VYROLA ULTIMATE — Comparatif des moteurs & modèles open-source locaux

- **Date de vérification des sources amont** : 17 décembre 2026
- **Objectif** : retenir une pile **100 % locale, offline-first, viable pour un logiciel payant en achat unique (99,99 € TTC)**, couvrant macOS Apple Silicon (16 → 128+ Go) et Windows/Linux (CPU, NVIDIA, AMD), sans abonnement ni coût API récurrent.

## 1. Moteurs vidéo locaux

| Projet / Modèle | Rôle | OS / Matériel | Licence code | Licence poids / dépendances | Capacité I2V ? | Décision VYROLA |
|---|---|---|---|---|---|---|
| **FastVideo / FastMetal-QAD** (`1.3B`, `5B`, `14B` INT8 + `TAEHV` 22 Mo + `rife-mlx`) | Vidéo IA locale MLX (3 étapes DMD) | macOS Apple Silicon 16 Go+ (`1.4 / 4.9 / 14 Go` DiT) | **Apache-2.0** (`TAEHV` & `rife-mlx` : **MIT**) | Base Wan2.1/2.2 **Apache-2.0** | **Non sur MLX (T2V uniquement)** — aucun `--image` ni `--negative-prompt` dans `mlx_wan22_generate.py` et `mlx_wan_prompt_to_video.py` | **Retenu (principal macOS)** |
| **FastWan CUDA** (`FastVideo` Wan2.1/2.2) | Vidéo IA locale CUDA | Linux / WSL2 + NVIDIA | **Apache-2.0** | **Apache-2.0** | Oui sur Wan2.2 TI2V 5B **CUDA uniquement** | **Retenu (optionnel Linux/WSL2)** |
| **FFmpeg Motion** (`imageio-ffmpeg` / FFmpeg système) | Animatique caméra, montage, `smart_crop`, watermark, export | Tous OS (CPU) | LGPL/GPL selon build (exécutable externe) | Aucun poids | Oui (animation d'image fixe, `is_ai_video=False`) | **Retenu (socle universel)** |
| **WanGP** (`deepbeepmeep/WanGP`) | Orchestrateur vidéo multi-modèles | Windows / Linux NVIDIA | **WanGP Community License 2.0** (§7.2 interdit intégration/wrapping/bridging payant sans licence écrite) | Variable selon modèle (Wan = Apache-2.0) | Oui | **Outil externe uniquement (`verify`) — ne pas embarquer commercialement** |
| **ComfyUI** | Graphes vidéo/image locaux | Windows / Linux / macOS | **GPL-3.0** | Variable selon modèle | Oui | **Outil externe uniquement** |
| **LTX-2.x** (`Lightricks`) | Vidéo IA locale (ex. via Phosphene) | GPU / Apple Silicon selon runtime | **LTX-2 Community License** | Gated, plafond **`< 10 M$` ARR** | Selon variante | **À vérifier (`verify`) / externe uniquement** |
| **mlx-video (Wan 5B I2V plein)** | Référence I2V non distillée | Mac 64 Go+ | Open-source | Apache-2.0 | Oui | **Écarté comme défaut** (`modelfit.io` : `96 min`, `57 Go` pic sur M3 Max 64 Go) |
| **MiniMax FastH3** | Vidéo IA | GPU | MiniMax H3 Community | **Exclut UE / UK / KR / US** | — | **Exclu (`excluded`)** |
| **Lucy Edit Dev** | Édition vidéo | GPU | Non-commercial | Non-commercial | — | **Exclu** |
| **Apple FastFrames-S/L** | Interpolation | Apple Silicon | `apple-amlr` | **Non-commercial** | — | **Exclu** (remplacé par `rife-mlx` MIT) |

> **Rectification factuelle importante** : l'article tiers `pexo.ai` affirme à tort que `FastMetal-5B-QAD` supporte l'I2V sous MLX. La lecture directe de `hao-ai-lab/FastVideo` (`support_matrix.md`, `mlx_wan22_generate.py`, `mlx_wan_prompt_to_video.py`) confirme que les scripts MLX publiés sont **strictement T2V** (sans `--image` ni `--negative-prompt`). Seule la variante **CUDA** Wan2.2 TI2V 5B est image-capable.

## 2. Génération d'images locales (*Image First*)

| Outil / Modèle | Étapes | Empreinte mémoire indicative (upstream) | Licence code | Licence poids | `--negative-prompt` | Décision VYROLA |
|---|---|---|---|---|---|---|
| **`mflux` + `FLUX.2-klein-4B`** (`mflux-generate-flux2` / `flux2-edit`) | 4 | `~15 Go` BF16 / `~8,6 Go` `-q 8` / `~4,6 Go` `-q 4` (`--small-text-encoder` `~3,6 Go`, limite 256 tokens) | **MIT** | **Apache-2.0** (4B uniquement) | Non (`supports_negative=False`) | **Retenu (macOS 16 Go+)** |
| **`mflux` + `Z-Image-Turbo`** (`mflux-generate-z-image-turbo`) | 8–9 | `~6,7–9,1 Go` (4/8-bit) | **MIT** | **Apache-2.0** | Non (CFG-free, `supports_negative=False`) | **Retenu (macOS 16 Go+)** |
| `FLUX.2-klein-9B` / `9B-KV` / `FLUX.2-dev` / `FLUX.1-dev` | — | Plus élevé | MIT | **Non-commercial** | — | **Exclus** |

## 3. LLM locaux d'aide au scénario / prompt (Ollama)

Ordre `PREFERRED_MODELS` dans `mmv/vyrola/ollama.py` (Apache-2.0 / légers d'abord, compatibilité `llama3.2:3b` avant `qwen2.5:7b`, `qwen2.5:3b` non-commercial relégué en dernier avec avertissement) :

| Modèle Ollama | Licence poids | Statut `models_registry.py` | Recommandation |
|---|---|---|---|
| **`qwen3:4b`** (`qwen3_4b_ollama`) | **Apache-2.0** | `ok` | **Recommandé par défaut (16 Go+)** |
| **`qwen3:1.7b`** | **Apache-2.0** | *(dans `PREFERRED_MODELS`)* | **Recommandé (léger)** |
| **`qwen2.5:1.5b`** (`qwen25_1_5b_ollama`) | **Apache-2.0** | `ok` | **Recommandé (8–16 Go / pression)** |
| `llama3.2:3b` | Llama 3.2 Community | *(détecté si déjà installé)* | Accepté si présent (vérifier seuils & règles UE Meta Llama pour usage commercial) |
| **`qwen2.5:7b`** (`qwen25_7b_ollama`) | **Apache-2.0** | `ok` | **Recommandé (qualité sur 24 Go+)** |
| **`qwen2.5:3b`** (`qwen25_3b_ollama`) | **Qwen Research License (non-commercial)** | **`non_commercial`** | **Détecté mais déconseillé pour usage commercial** (3B et 72B sont exclus d'Apache-2.0) |

## 4. Sources amont consultées (17 décembre 2026)

- `https://raw.githubusercontent.com/hao-ai-lab/FastVideo/main/LICENSE`
- `https://raw.githubusercontent.com/hao-ai-lab/FastVideo/main/docs/inference/support_matrix.md`
- `https://raw.githubusercontent.com/hao-ai-lab/FastVideo/main/docs/design/apple_silicon_fast_mode.md`
- `https://raw.githubusercontent.com/hao-ai-lab/FastVideo/main/examples/inference/basic/mlx_wan22_generate.py`
- `https://raw.githubusercontent.com/hao-ai-lab/FastVideo/main/examples/inference/basic/mlx_wan_prompt_to_video.py`
- `https://raw.githubusercontent.com/hao-ai-lab/FastVideo/main/fastvideo/mlx_runtime/prompt_cache.py`
- `https://haoailab.com/blogs/fastmetal/` · `https://huggingface.co/FastVideo/FastMetal-5B-QAD`
- `https://modelfit.io/blog/wan-2-2-on-mac/`
- `https://raw.githubusercontent.com/mflux-community/mflux/main/README.md` (`flux2/README.md`, `z_image/README.md`)
- `deepbeepmeep/WanGP` `LICENSE.txt` · `Qwen/Qwen2.5-3B-Instruct` `LICENSE`
