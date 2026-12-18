# Audit des licences — VYROLA (Chantier 0)

**Date :** 17 décembre 2026  
**Avertissement :** ce document est un inventaire technique établi à partir des dépôts et licences officiels publiés. **Il ne constitue pas un avis juridique** ; faites valider toute commercialisation, redistribution de poids ou ouverture en service hébergé par un juriste. En cas de doute, la mention **`à confirmer`** est utilisée.

> **Règle projet :** VYROLA est sous licence **Apache-2.0** (code) et **ne redistribue aucun poids de modèle** ni binaire FFmpeg. Les outils/modèles exclus en Union européenne ou non commerciaux sont bloqués ou marqués `non`.

---

## 1. Moteurs et modèles vidéo

| Nom | Version / réf. | Licence | Usage commercial | Service hébergé | Lien officiel |
|---|---|---|---|---|---|
| **FastVideo** (framework) | 2026 (git) | Apache-2.0 | oui | oui | https://github.com/hao-ai-lab/FastVideo |
| **FastMetal-1.3B / 5B / 14B-QAD** | 2026 (MLX, INT8 QAD) | Apache-2.0 | oui | oui | https://huggingface.co/FastVideo/FastMetal-5B-QAD |
| **FastWan 2.1 / 2.2** (poids) | 2.1 1.3B / 2.2 TI2V-5B | Apache-2.0 | oui | oui | https://huggingface.co/FastVideo |
| **Wan 2.1 / Wan 2.2** (`TI2V-5B`, `A14B`, `VAE`) | Jul–Nov 2025 | Apache-2.0 | oui | oui | https://github.com/Wan-Video/Wan2.2 |
| **FastWan2.2-TI2V-5B-GGUF** (quant. `Q6_K`) | Rev `3e187042` | Apache-2.0 *(dérivé)* | oui | oui | https://huggingface.co/PatiPix/FastWan2.2-TI2V-5B-GGUF |
| **stable-diffusion.cpp / ggml** | 2026 | MIT | oui | oui | https://github.com/leejet/stable-diffusion.cpp |
| **ModelTC/LightX2V** (code) | 2026 | Apache-2.0 | oui | oui | https://github.com/ModelTC/LightX2V |
| **Blaizzy/mlx-video** (wrapper) | Mai 2026 | MIT | oui | oui | https://github.com/Blaizzy/mlx-video |
| **Phosphene** (application Mac externe) | 5.2.x | MIT *(app Free ; Pro optionnel payant)* | oui *(app externe)* | à confirmer | https://github.com/mrbizarro/phosphene |
| **LTX-2 / LTX-2.3 / LTX-2.5** (poids) | Mar–Août 2026 | LTX-2 Community License *(`< 10 M$` CA/an)* | **à confirmer** *(oui si `< 10 M$` CA)* | **à confirmer** *(voir seuil CA & CGU)* | https://huggingface.co/Lightricks/LTX-2 |
| **WanGP / Wan2GP** (externe) | 2026 | WanGP Community License 2.0 | **non** *(emballage payant/revente interdit §7.2)* | **non** *(service hébergé payant interdit)* | https://github.com/deepbeepmeep/Wan2GP |
| **ComfyUI** (externe) | 0.44+ | GPL-3.0 *(copyleft)* | à confirmer *(outil externe séparé, pas d'intégration directe)* | à confirmer *(vérifier GPL-3.0)* | https://github.com/comfyanonymous/ComfyUI |
| **MiniMax H3 / Hailuo H3** | 2026 | MiniMax H3 Community License | **non** *(exclut UE, R.-U., É.-U., Corée du Sud)* | **non** | https://huggingface.co/MiniMaxAI |
| **HunyuanVideo 1.5** | 2025–2026 | Tencent Hunyuan Community License | **non** *(exclut UE, R.-U., Corée du Sud)* | **non** | https://github.com/Tencent-Hunyuan |
| **Kandinsky 6.0** | 2026 | Exclu par politique projet | **à confirmer** *(exclu)* | **à confirmer** *(exclu)* | https://github.com/ai-forever |

---

## 2. Modèles et moteurs image & encodeurs texte

| Nom | Version / réf. | Licence | Usage commercial | Service hébergé | Lien officiel |
|---|---|---|---|---|---|
| **mflux** | `0.24.0` | MIT | oui | oui | https://github.com/filipstrand/mflux |
| **FLUX.2-klein-4B** *(et quant. 4-bit)* | 2026 | Apache-2.0 | oui | oui | https://huggingface.co/black-forest-labs/FLUX.2-klein-4B |
| **FLUX.2-klein-9B / FLUX.2-dev** | 2025–2026 | FLUX Non-Commercial License | **non** | **non** | https://huggingface.co/black-forest-labs |
| **Z-Image-Turbo** | 2025–2026 | Apache-2.0 | oui | oui | https://huggingface.co/Tongyi-MAI/Z-Image-Turbo |
| **umT5-XXL** (`google/umt5-xxl` & `city96` GGUF) | GGUF Q4/Q5/Q8 | Apache-2.0 | oui | oui | https://huggingface.co/city96/umt5-xxl-encoder-gguf |
| **Qwen-Image-Edit-2511** | 2025 | Apache-2.0 | oui | oui | https://huggingface.co/Qwen |
| **Qwen-Image-2.1** | Sep 2026 | Licence recherche *(non-commercial)* | **non** | **non** | https://github.com/QwenLM/Qwen-Image-2.1 |

---

## 3. Décodeurs légers, interpolation, upscale et encodage

| Nom | Version / réf. | Licence | Usage commercial | Service hébergé | Lien officiel |
|---|---|---|---|---|---|
| **TAEHV / taew2_2** | 2025–2026 | MIT | oui | oui | https://github.com/madebyollin/taehv |
| **rife-mlx** *(vendorisé FastVideo)* | 2025–2026 | MIT *(vérifier licence des poids RIFE associés)* | à confirmer *(code MIT)* | à confirmer | https://github.com/hao-ai-lab/FastVideo |
| **FFmpeg** *(binaire externe, Lanczos, mux)* | 7.x / 8.x / 9.x | LGPL-2.1+ ou **GPL-2/3** *(si compilé avec `libx264`)* | oui *(invoqué en processus externe, non embarqué)* | oui *(vérifier conformité GPL si distribué)* | https://ffmpeg.org/legal.html |
| **VideoToolbox** (macOS) / **NVENC** (NVIDIA) | OS / pilote | Propriétaire OS / SDK NVIDIA *(via FFmpeg utilisateur)* | oui *(usage local)* | à confirmer *(CLUF NVIDIA GeForce vs datacenter)* | https://developer.nvidia.com/video-codec-sdk |
| **Real-ESRGAN ncnn Vulkan** *(optionnel IA)* | 0.2.0 | Code MIT / Real-ESRGAN **BSD-3-Clause** | oui *(externe ; vérifier chaque poids `.bin`)* | oui | https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan |
| **RelayVSR / SeedVR2** *(via `sd.cpp`)* | 2026 | **à confirmer** *(vérifier chaque dépôt avant activation)* | à confirmer | à confirmer | https://github.com/leejet/stable-diffusion.cpp |

---

## 4. LLM locaux, voix & audio

| Nom | Version / réf. | Licence | Usage commercial | Service hébergé | Lien officiel |
|---|---|---|---|---|---|
| **Ollama** | 2025–2026 | MIT | oui | oui | https://github.com/ollama/ollama |
| **llama.cpp** | 2026 | MIT | oui | oui | https://github.com/ggml-org/llama.cpp |
| **Qwen3** (`1.7B`, `4B`, …) | 2025–2026 | Apache-2.0 | oui | oui | https://huggingface.co/Qwen |
| **Qwen2.5** (`0.5B`, `1.5B`, `7B`, `14B`, `32B`) | 2024–2025 | Apache-2.0 | oui | oui | https://huggingface.co/Qwen |
| **Qwen2.5-3B / 72B** | 2024–2025 | Qwen Research License | **non** | **non** | https://huggingface.co/Qwen |
| **Llama 3.2-3B** *(mentionné en doc)* | 2024 | Llama 3.2 Community License *(restrictions UE multimodales)* | **à confirmer** | **à confirmer** | https://www.llama.com/llama3_2/license/ |
| **macOS `say` / Windows SAPI** | OS natif | Licence OS *(voix système)* | **à confirmer** *(selon voix Apple/Microsoft)* | **non** | — |
| **Piper TTS / espeak-ng** *(exclus)* | — | MIT (Piper) + **GPL-3.0** (espeak-ng) | à confirmer *(GPL-3.0 exclu)* | à confirmer | https://github.com/rhasspy/piper |
| **librosa / numpy / scipy / Pillow** | voir `pyproject.toml` | ISC / BSD-3 / HPND | oui | oui | https://github.com/librosa/librosa |
| **FastAPI / Uvicorn / Pydantic / httpx** | voir `pyproject.toml` | MIT / BSD-3 | oui | oui | https://fastapi.tiangolo.com |
| **PyTorch / Transformers / Safetensors** | `>=2.6` / `>=5.17` / `>=0.5` | BSD-3 / Apache-2.0 / Apache-2.0 | oui | oui | https://pytorch.org |
| **wavesurfer.js** *(vendorisé)* | `7.10.1` | BSD-3-Clause | oui | oui | https://github.com/katspaugh/wavesurfer.js |
| **Open Actor Protocol (OAP)** | `0.5.0` (`328e2323`) | MIT | oui | oui | https://github.com/hodgemann/oap |
| **Open Prop Protocol (OPP)** | `ec097e13` | à confirmer *(voir dépôt)* | à confirmer | à confirmer | https://github.com/hodgemann/opp |
| **Demucs / openai-whisper** *(optionnels)* | — | MIT | oui | oui | https://github.com/openai/whisper |

---

## 5. Outils d'entraînement LoRA (Chantier 2)

| Nom | Version épinglée reco. | Modèles Wan supportés | Licence | Usage commercial | Service hébergé | Lien officiel |
|---|---|---|---|---|---|---|
| **kohya-ss/musubi-tuner** | `v0.3.6` *(27 sep. 2026)* | **Wan 2.1 (`1.3B`, `14B`)** et **Wan 2.2 `A14B`** *(**PAS** `TI2V-5B`)* | **Apache-2.0** *(dossier `wan/` ; `hunyuan_model/` suit licence Hunyuan)* | oui *(hors `hunyuan_model/`)* | oui | https://github.com/kohya-ss/musubi-tuner |
| **ostris/ai-toolkit** | `main` *(épingler SHA)* | **Wan 2.1**, **Wan 2.2 `TI2V-5B`**, **`A14B`** | **MIT** | oui | oui | https://github.com/ostris/ai-toolkit |
| **modelscope/DiffSynth-Studio** | `main` *(épingler SHA)* | **Wan 2.1**, **Wan 2.2 `TI2V-5B`**, **`A14B`** | **Apache-2.0** | oui | oui | https://github.com/modelscope/DiffSynth-Studio |
| **FastVideo** *(post-training)* | 2026 | Wan 2.1 / 2.2 *(DMD2 / LoRA)* | **Apache-2.0** | oui | oui | https://github.com/hao-ai-lab/FastVideo |
| **bitsandbytes** *(AdamW8bit)* | `0.45.x` | — | MIT | oui | oui | https://github.com/bitsandbytes-foundation/bitsandbytes |
| **accelerate / peft / diffusers** | épinglés | — | Apache-2.0 | oui | oui | https://github.com/huggingface/peft |

---

## 6. Fournisseurs cloud & API externes (Chantier 4 — optionnels)

| Nom | Rôle | Licence / CGU | Usage commercial | Service hébergé | Lien officiel |
|---|---|---|---|---|---|
| **RunPod** *(GPU loué)* | Pod / entraînement / rendu PREMIUM | CGU RunPod *(vérifier politique données/facturation)* | oui *(à confirmer pour revente)* | à confirmer *(voir `docs/HOSTING_READINESS.md`)* | https://www.runpod.io/legal/terms-of-service |
| **WaveSpeed / Topaz API** *(existants)* | API externes BYOK | CGU fournisseur | à confirmer | à confirmer | https://wavespeed.ai |
