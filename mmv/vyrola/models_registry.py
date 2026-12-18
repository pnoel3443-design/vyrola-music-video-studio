"""Magic Model Manager — model registry with full disclosure before download.

**No automatic downloads.** Every model lists its function, approximate size,
required disk & memory, licence, target hardware families, commercial verdict,
and honest VYROLA test status. Blocked/excluded models (e.g. MiniMax H3) are
explicitly flagged and cannot be confirmed for download.
"""
from __future__ import annotations

from pathlib import Path

from mmv.storage import read_json, write_json

MODEL_REGISTRY = [
    {
        "id": "fastmetal_1_3b_qad",
        "name": "FastMetal-1.3B-QAD (MLX)",
        "engine": "fastmetal",
        "repo": "FastVideo/FastMetal-1.3B-QAD",
        "families": ["mac_apple_silicon"],
        "function_en": "Fast text-to-video (480p, 3-step INT8 QAD, T2V-only)",
        "function_fr": "Texte vers vidéo rapide (480p, INT8 QAD 3 étapes, T2V uniquement)",
        "size_gb": 13.4, "dit_gb": 1.5, "license": "Apache-2.0 (HF card verified Dec 2026)",
        "commercial_status": "ok",
        "compat_en": "Apple Silicon Mac (macOS 14+, 16 GB+ unified memory)",
        "compat_fr": "Mac Apple Silicon (macOS 14+, 16 Go+ mémoire unifiée)",
        "memory_gb": 16, "disk_gb": 16,
        "test_status": "cli_tested_mac_m2",
        "install_cmd": "hf download FastVideo/FastMetal-1.3B-QAD --local-dir ~/AI-ENGINES/models/fastmetal/FastMetal-1.3B-QAD",
    },
    {
        "id": "fastmetal_5b_qad",
        "name": "FastMetal-5B-QAD (MLX)",
        "engine": "fastmetal",
        "repo": "FastVideo/FastMetal-5B-QAD",
        "families": ["mac_apple_silicon"],
        "function_en": "Higher-quality text-to-video (480p/704p, 3-step INT8 QAD, T2V-only, optional RIFE)",
        "function_fr": "Texte vers vidéo haute qualité (480p/704p, INT8 QAD 3 étapes, T2V seul, RIFE optionnel)",
        "size_gb": 19.5, "dit_gb": 5.3, "license": "Apache-2.0 (HF card verified Dec 2026)",
        "commercial_status": "ok",
        "compat_en": "Apple Silicon Mac (macOS 14+, 16 GB+ unified memory)",
        "compat_fr": "Mac Apple Silicon (macOS 14+, 16 Go+ mémoire unifiée)",
        "memory_gb": 16, "disk_gb": 22,
        "test_status": "cli_tested_mac_m2",
        "install_cmd": "hf download FastVideo/FastMetal-5B-QAD --local-dir ~/AI-ENGINES/models/fastmetal/FastMetal-5B-QAD",
    },
    {
        "id": "fastmetal_14b_qad",
        "name": "FastMetal-14B-QAD (MLX)",
        "engine": "fastmetal",
        "repo": "FastVideo/FastMetal-14B-QAD",
        "families": ["mac_apple_silicon"],
        "function_en": "Flagship 14B text-to-video (480p, T2V-only, experimental — see FastVideo #2016)",
        "function_fr": "Texte vers vidéo 14B (480p, T2V seul, expérimental — voir FastVideo #2016)",
        "size_gb": 40.0, "dit_gb": 15.0, "license": "Apache-2.0 (HF card verified Dec 2026)",
        "commercial_status": "ok",
        "compat_en": "Apple Silicon Mac (macOS 14+, 36 GB+ unified memory required)",
        "compat_fr": "Mac Apple Silicon (macOS 14+, 36 Go+ mémoire unifiée requis)",
        "memory_gb": 36, "disk_gb": 46,
        "test_status": "not_tested",
        "install_cmd": "hf download FastVideo/FastMetal-14B-QAD --local-dir ~/AI-ENGINES/models/fastmetal/FastMetal-14B-QAD",
    },
    {
        "id": "z_image_turbo",
        "name": "Z-Image-Turbo (6B T2I, mflux/Diffusers)",
        "engine": "mflux",
        "repo": "Tongyi-MAI/Z-Image-Turbo",
        "families": ["mac_apple_silicon", "workstation", "windows_nvidia"],
        "function_en": "Fast local text-to-image (8 steps, 4-bit ~5.5 GB MLX)",
        "function_fr": "Génération d'images locale rapide (8 étapes, 4-bit ~5,5 Go MLX)",
        "size_gb": 5.5, "license": "Apache-2.0 (HF card verified Dec 2026)",
        "commercial_status": "ok",
        "compat_en": "Mac Apple Silicon 16 GB+ (mflux) or NVIDIA 16 GB VRAM",
        "compat_fr": "Mac Apple Silicon 16 Go+ (mflux) ou NVIDIA 16 Go VRAM",
        "memory_gb": 10, "disk_gb": 8,
        "test_status": "not_tested",
        "install_cmd": "mflux-generate-z-image-turbo --quantize 4 --prompt 'test' --steps 4",
    },
    {
        "id": "flux2_klein_4b",
        "name": "FLUX.2 [klein] 4B (T2I + Edit, 4B ONLY)",
        "engine": "mflux",
        "repo": "black-forest-labs/FLUX.2-klein-4B",
        "families": ["mac_apple_silicon", "workstation", "windows_nvidia"],
        "function_en": "Local text-to-image & editing (4 steps, 4-bit ~4.3 GB MLX; 4B is Apache-2.0)",
        "function_fr": "Génération & édition d'images locale (4 étapes, 4-bit ~4,3 Go MLX ; 4B = Apache-2.0)",
        "size_gb": 4.3, "license": "Apache-2.0 (4B only; 9B is non-commercial!)",
        "commercial_status": "ok",
        "compat_en": "Mac Apple Silicon 16 GB+ (mflux) or NVIDIA 12–16 GB VRAM",
        "compat_fr": "Mac Apple Silicon 16 Go+ (mflux) ou NVIDIA 12–16 Go VRAM",
        "memory_gb": 10, "disk_gb": 7,
        "test_status": "cli_tested_mac_m2",
        "install_cmd": "mflux-generate-flux2 --model flux2-klein-4b --quantize 4 --prompt 'test'",
    },
    {
        "id": "qwen3_tts_1_7b",
        "name": "Qwen3-TTS 1.7B (FR/EN/10 langs)",
        "engine": "voice",
        "repo": "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
        "families": ["workstation", "windows_nvidia", "mac_apple_silicon"],
        "function_en": "Multilingual local TTS (10 languages incl. French; cloning requires consent)",
        "function_fr": "Synthèse vocale locale multilingue (10 langues dont FR ; clonage soumis à consentement)",
        "size_gb": 3.8, "license": "Apache-2.0 (HF card verified Dec 2026)",
        "commercial_status": "ok",
        "compat_en": "NVIDIA CUDA (8 GB+) or Apple Silicon (experimental)",
        "compat_fr": "NVIDIA CUDA (8 Go+) ou Apple Silicon (expérimental)",
        "memory_gb": 6, "disk_gb": 6,
        "test_status": "not_tested",
    },
    {
        "id": "fastwan21_1_3b",
        "name": "FastWan 2.1 T2V-1.3B (FastVideo)",
        "engine": "fastwan",
        "repo": "FastVideo/FastWan2.1-T2V-1.3B-Diffusers",
        "families": ["workstation", "windows_nvidia"],
        "function_en": "Fast sparse-distilled text-to-video (480p, CUDA Linux/WSL2)",
        "function_fr": "Texte vers vidéo rapide distillé (480p, CUDA Linux/WSL2)",
        "size_gb": 5.5, "license": "Apache-2.0",
        "commercial_status": "ok",
        "compat_en": "NVIDIA CUDA 12.6/13.0 on Linux or Windows WSL2 (12 GB+ VRAM)",
        "compat_fr": "NVIDIA CUDA 12.6/13.0 sur Linux ou Windows WSL2 (12 Go+ VRAM)",
        "memory_gb": 12, "disk_gb": 10,
        "test_status": "not_tested",
        "install_cmd": "hf download FastVideo/FastWan2.1-T2V-1.3B-Diffusers --local-dir ~/vyrola-engines/models/fastwan/FastWan2.1-T2V-1.3B-Diffusers",
    },
    {
        "id": "fastwan_qad_fp8_1_3b",
        "name": "FastWan-QAD FP8 1.3B (FastVideo)",
        "engine": "fastwan",
        "repo": "FastVideo/FastWan-QAD-FP8-1.3B",
        "families": ["workstation", "windows_nvidia"],
        "function_en": "Ultra-fast FP8 distilled text-to-video (480p, Ada/Hopper sm89+)",
        "function_fr": "Texte vers vidéo FP8 ultra-rapide (480p, Ada/Hopper sm89+)",
        "size_gb": 3.0, "license": "Apache-2.0 (verify HF card)",
        "commercial_status": "verify",
        "compat_en": "NVIDIA RTX 40xx/50xx (sm89+, bf16 fallback older) on Linux/WSL2",
        "compat_fr": "NVIDIA RTX 40xx/50xx (sm89+, repli bf16 plus anciens) sur Linux/WSL2",
        "memory_gb": 12, "disk_gb": 6,
        "test_status": "not_tested",
        "install_cmd": "hf download FastVideo/FastWan-QAD-FP8-1.3B --local-dir ~/vyrola-engines/models/fastwan/FastWan-QAD-FP8-1.3B",
    },
    {
        "id": "wan22_ti2v_5B",
        "name": "Wan 2.2 TI2V-5B",
        "engine": "wangp",
        "repo": "FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers",
        "families": ["workstation", "windows_nvidia", "windows_amd"],
        "function_en": "Text/image to video (start frame, 704p/720p-class)",
        "function_fr": "Texte/image vers vidéo (image de départ, classe 704p/720p)",
        "size_gb": 17, "license": "Poids Apache-2.0 · ⚠️ Code WanGP = Community License 2.0 (licence commerciale séparée requise si intégré à un produit payant)",
        "commercial_status": "verify",
        "compat_en": "FastVideo (CUDA, Apache-2.0) or external user-installed WanGP (NVIDIA/AMD); 8–16 GB VRAM quantized",
        "compat_fr": "FastVideo (CUDA, Apache-2.0) ou WanGP externe installé par l'utilisateur (NVIDIA/AMD) ; 8–16 Go VRAM quantifié",
        "memory_gb": 12, "disk_gb": 22,
        "test_status": "not_tested",
    },
    {
        "id": "ltx_2_5",
        "name": "LTX-2.5 (Lightricks)",
        "engine": "phosphene",
        "families": ["mac_apple_silicon", "windows_nvidia", "workstation"],
        "function_en": "Image-to-video with start & end frames, extend, audio (via external Phosphene)",
        "function_fr": "Image vers vidéo avec images début/fin, extension, audio (via Phosphene externe)",
        "size_gb": 45, "license": "LTX-2.x Community Licence (< $10M ARR; check Attachment A; provenance/watermark obligations)",
        "commercial_status": "verify",
        "compat_en": "Phosphene / ltx-2-mlx (~40 GiB Apple Silicon unified memory) or NVIDIA 32 GB+ VRAM — external install only",
        "compat_fr": "Phosphene / ltx-2-mlx (~40 Go mémoire unifiée Apple Silicon) ou NVIDIA 32 Go+ VRAM — installation externe uniquement",
        "memory_gb": 32, "disk_gb": 50,
        "test_status": "not_tested",
    },
    {
        "id": "qwen3_4b_ollama",
        "name": "Qwen 3 4B (Ollama)",
        "engine": "ollama",
        "ollama_tag": "qwen3:4b",
        "families": ["mac_apple_silicon", "windows_nvidia", "windows_amd", "windows_intel",
                     "windows_cpu", "linux_amd", "linux_cpu", "workstation"],
        "function_en": "Free local scenario writing, prompts & copy (Apache-2.0, recommended for commercial use)",
        "function_fr": "Écriture locale de scénarios, prompts et descriptions (Apache-2.0, recommandé commercial)",
        "size_gb": 2.5, "license": "Apache-2.0",
        "commercial_status": "ok",
        "compat_en": "Any OS with Ollama and 8 GB+ RAM",
        "compat_fr": "Tout OS avec Ollama et 8 Go+ RAM",
        "memory_gb": 4, "disk_gb": 4,
        "test_status": "not_tested",
        "install_cmd": "ollama pull qwen3:4b",
    },
    {
        "id": "qwen25_7b_ollama",
        "name": "Qwen 2.5 7B (Ollama)",
        "engine": "ollama",
        "ollama_tag": "qwen2.5:7b",
        "families": ["mac_apple_silicon", "windows_nvidia", "windows_amd", "windows_intel",
                     "windows_cpu", "linux_amd", "linux_cpu", "workstation"],
        "function_en": "Higher-quality local writing (Apache-2.0; 16 GB+ RAM)",
        "function_fr": "Écriture locale haute qualité (Apache-2.0 ; 16 Go+ RAM)",
        "size_gb": 4.7, "license": "Apache-2.0",
        "commercial_status": "ok",
        "compat_en": "Any OS with Ollama and 16 GB+ RAM",
        "compat_fr": "Tout OS avec Ollama et 16 Go+ RAM",
        "memory_gb": 8, "disk_gb": 6,
        "test_status": "not_tested",
        "install_cmd": "ollama pull qwen2.5:7b",
    },
    {
        "id": "qwen25_1_5b_ollama",
        "name": "Qwen 2.5 1.5B (Ollama)",
        "engine": "ollama",
        "ollama_tag": "qwen2.5:1.5b",
        "families": ["mac_apple_silicon", "windows_nvidia", "windows_amd", "windows_intel",
                     "windows_cpu", "linux_amd", "linux_cpu", "workstation"],
        "function_en": "Ultra-light local writing for modest PCs/Macs (Apache-2.0)",
        "function_fr": "Écriture locale ultra-légère pour PC/Mac modestes (Apache-2.0)",
        "size_gb": 1.0, "license": "Apache-2.0",
        "commercial_status": "ok",
        "compat_en": "Any OS with Ollama and 8 GB+ RAM",
        "compat_fr": "Tout OS avec Ollama et 8 Go+ RAM",
        "memory_gb": 3, "disk_gb": 2,
        "test_status": "not_tested",
        "install_cmd": "ollama pull qwen2.5:1.5b",
    },
    {
        "id": "qwen25_3b_ollama",
        "name": "Qwen 2.5 3B (Ollama)",
        "engine": "ollama",
        "ollama_tag": "qwen2.5:3b",
        "families": ["mac_apple_silicon", "windows_nvidia", "windows_amd", "windows_intel",
                     "windows_cpu", "linux_amd", "linux_cpu", "workstation"],
        "function_en": "Local writing (detected if already pulled — ⚠️ Qwen Research License, non-commercial!)",
        "function_fr": "Écriture locale (détecté si déjà installé — ⚠️ Qwen Research License, non commercial !)",
        "size_gb": 1.9, "license": "Qwen Research License (non-commercial — 3B/72B exclu d'Apache-2.0)",
        "commercial_status": "non_commercial",
        "warning_fr": "Qwen 2.5 3B est sous Qwen Research License (non commercial). Pour un usage commercial, utilisez Qwen 3 4B ou Qwen 2.5 7B/1.5B (Apache-2.0).",
        "warning_en": "Qwen 2.5 3B uses the Qwen Research License (non-commercial). For commercial use, choose Qwen 3 4B or Qwen 2.5 7B/1.5B (Apache-2.0).",
        "compat_en": "Any OS with Ollama and 8 GB+ RAM (personal/non-commercial only)",
        "compat_fr": "Tout OS avec Ollama et 8 Go+ RAM (usage personnel/non commercial uniquement)",
        "memory_gb": 4, "disk_gb": 3,
        "test_status": "not_tested",
        "install_cmd": "ollama pull qwen2.5:3b",
    },
    {
        "id": "cogvideox_5b_i2v",
        "name": "CogVideoX-5B I2V",
        "engine": "comfyui",
        "families": ["workstation", "windows_nvidia"],
        "function_en": "Image-to-video (6 s, 720×480)",
        "function_fr": "Image vers vidéo (6 s, 720×480)",
        "size_gb": 11, "license": "CogVideoX LICENSE (free incl. commercial with credit)",
        "commercial_status": "verify",
        "compat_en": "ComfyUI (diffusers); 12 GB VRAM",
        "compat_fr": "ComfyUI (diffusers) ; 12 Go VRAM",
        "memory_gb": 12, "disk_gb": 16,
        "test_status": "not_tested",
    },
    {
        "id": "flux2_small_decoder",
        "name": "FLUX.2 Small Decoder (VAE rapide)",
        "engine": "mflux",
        "repo": "black-forest-labs/FLUX.2-small-decoder",
        "families": ["mac_apple_silicon", "workstation", "windows_nvidia"],
        "function_en": "Distilled FLUX.2 VAE decoder (~28M vs ~50M params, ~1.4x faster decode, keeps encoder intact for editing)",
        "function_fr": "Décodeur VAE FLUX.2 distillé (~28M vs ~50M params, décodage ~1,4× plus rapide, encodeur conservé)",
        "size_gb": 0.25, "license": "Apache-2.0 (HF card verified Dec 2026)",
        "commercial_status": "ok",
        "compat_en": "mflux >= 0.24 (--small-decoder) with FLUX.2-klein-4B",
        "compat_fr": "mflux >= 0.24 (--small-decoder) avec FLUX.2-klein-4B",
        "memory_gb": 1, "disk_gb": 1,
        "test_status": "not_tested",
        "install_cmd": "hf download black-forest-labs/FLUX.2-small-decoder diffusion_pytorch_model.safetensors",
    },
    {
        "id": "taew2_2_super",
        "name": "TAEW2.2-Super (Tiny VAE Wan 2.2)",
        "engine": "fastmetal",
        "repo": "madebyollin/taehv",
        "families": ["mac_apple_silicon", "workstation", "windows_nvidia"],
        "function_en": "Higher-fidelity tiny video decoder for Wan 2.2 (rFVD 4.0 vs 16.1 for base TAEW2.2, ~0.8 GB decode peak)",
        "function_fr": "Mini-décodeur vidéo haute fidélité pour Wan 2.2 (rFVD 4,0 vs 16,1 base TAEW2.2, pic ~0,8 Go)",
        "size_gb": 0.06, "license": "MIT (github.com/madebyollin/taehv verified Dec 2026)",
        "commercial_status": "ok",
        "compat_en": "FastMetal / Wan 2.2 / ComfyUI (optional quality upgrade over TAEW2.2)",
        "compat_fr": "FastMetal / Wan 2.2 / ComfyUI (option qualité supérieure à TAEW2.2)",
        "memory_gb": 1, "disk_gb": 1,
        "test_status": "not_tested",
    },
    {
        "id": "wan22_ti2v_5b_mlx",
        "name": "Wan 2.2 TI2V-5B (I2V MLX, Apache-2.0)",
        "engine": "mlx_video",
        "repo": "Wan-AI/Wan2.2-TI2V-5B-Diffusers",
        "families": ["mac_apple_silicon"],
        "function_en": "True local image-to-video + text-to-video on Apple Silicon via Blaizzy/mlx-video (MIT); slow on 16 GB M2 (minutes/sec)",
        "function_fr": "Vraie image-vers-vidéo + T2V locale sur Apple Silicon via Blaizzy/mlx-video (MIT) ; lent sur M2 16 Go (minutes/s)",
        "size_gb": 17.0, "license": "Apache-2.0 (weights) · MIT (mlx-video)",
        "commercial_status": "ok",
        "compat_en": "Mac Apple Silicon 16–32+ GB unified memory (optional 4-step Wan2.2-Lightning LoRA)",
        "compat_fr": "Mac Apple Silicon 16–32+ Go mémoire unifiée (LoRA Wan2.2-Lightning 4 étapes optionnel)",
        "memory_gb": 16, "disk_gb": 22,
        "test_status": "not_tested",
    },
    {
        "id": "qwen_image_2_1",
        "name": "Qwen-Image 2.1 / Turbo (NON-COMMERCIAL)",
        "engine": "mflux",
        "repo": "Qwen/Qwen-Image-2.1",
        "families": [],
        "function_en": "Image generation & edit — EXCLUDED (Qwen Research License, 20 Sep 2026)",
        "function_fr": "Génération & édition d'images — EXCLU (Qwen Research License, 20 sept. 2026)",
        "size_gb": 20.0, "license": "Qwen Research License Agreement (NON-COMMERCIAL ONLY — verified Dec 2026)",
        "commercial_status": "non_commercial",
        "blocked": True,
        "compat_en": "BLOCKED — non-commercial research/evaluation license only",
        "compat_fr": "BLOQUÉ — licence recherche/évaluation non commerciale uniquement",
        "memory_gb": 16, "disk_gb": 24,
        "test_status": "not_tested",
    },
    {
        "id": "kandinsky_6_0",
        "name": "Kandinsky 6.0 Video (EXCLU)",
        "engine": "external",
        "repo": "kandinskylab/kandinsky-6",
        "families": [],
        "function_en": "Excluded per product decision (CUDA-only; Sber/AIRI origin — EU/FR compliance review required)",
        "function_fr": "Exclu sur décision produit (CUDA uniquement ; origine Sber/AIRI — revue conformité UE/FR requise)",
        "size_gb": 24.0, "license": "MIT (code/weights) — EXCLUDED (Sber/AIRI origin; no MLX support)",
        "commercial_status": "excluded",
        "blocked": True,
        "compat_en": "BLOCKED — excluded for now",
        "compat_fr": "BLOQUÉ — exclu pour le moment",
        "memory_gb": 16, "disk_gb": 30,
        "test_status": "not_tested",
    },
    {
        "id": "minimax_h3",
        "name": "MiniMax H3 / Hailuo H3 (EXCLU UE)",
        "engine": "phosphene",
        "families": [],
        "function_en": "Image-to-video, lip-sync, keyframes — EXCLUDED in EU/UK/KR/US",
        "function_fr": "Image vers vidéo, lip-sync — EXCLU en UE/R.-U./Corée/É.-U.",
        "size_gb": 24, "license": "MiniMax H3 Community Licence (EXCLUDES EU/UK/KR/US)",
        "commercial_status": "excluded",
        "blocked": True,
        "compat_en": "BLOCKED — LICENCE EXCLUDES EU, UK, South Korea, US",
        "compat_fr": "BLOQUÉ — LICENCE EXCLUANT UE, R.-U., Corée du Sud, États-Unis",
        "memory_gb": 16, "disk_gb": 30,
        "test_status": "not_tested",
        "warning_en": "Not licensed for the European Union — blocked from download confirmation.",
        "warning_fr": "Non licencié pour l'Union européenne — confirmation de téléchargement bloquée.",
    },
    {
        "id": "fastwan22_ti2v_5b_gguf",
        "name": "FastWan 2.2 TI2V-5B Q6_K (stable-diffusion.cpp · I2V)",
        "engine": "sd_cpp",
        "repo": "PatiPix/FastWan2.2-TI2V-5B-GGUF",
        "families": ["mac_apple_silicon", "windows_nvidia", "windows_amd", "windows_intel", "workstation", "linux_amd"],
        "function_en": "Distilled 4-step Text-to-Video & true Image-to-Video (4,141,808,800 B, requires umT5-XXL + wan2.2_vae)",
        "function_fr": "Vidéo IA 4 étapes Texte-vers-Vidéo & vrai Image-vers-Vidéo (4 141 808 800 o, requiert umT5-XXL + wan2.2_vae)",
        "size_gb": 4.14, "license": "Apache-2.0 (from FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers)",
        "commercial_status": "ok",
        "compat_en": "Mac Apple Silicon 16 GB+ (Metal), NVIDIA 8 GB+ (CUDA), AMD/Intel (Vulkan)",
        "compat_fr": "Mac Apple Silicon 16 Go+ (Metal), NVIDIA 8 Go+ (CUDA), AMD/Intel (Vulkan)",
        "memory_gb": 16, "disk_gb": 10.0,
        "test_status": "not_tested",
        "install_cmd": "hf download PatiPix/FastWan2.2-TI2V-5B-GGUF FastWan2.2-TI2V-5B-Q6_K.gguf --local-dir ~/AI-ENGINES/models/sd-cpp/diffusion_models",
    },
    {
        "id": "umt5_xxl_encoder_q5_gguf",
        "name": "umT5-XXL Encoder Q5_K_M GGUF (partagé Wan 2.2)",
        "engine": "sd_cpp",
        "repo": "city96/umt5-xxl-encoder-gguf",
        "families": ["mac_apple_silicon", "windows_nvidia", "windows_amd", "windows_intel", "workstation", "linux_amd"],
        "function_en": "Multilingual text encoder for Wan 2.1/2.2 in stable-diffusion.cpp (4,145,878,880 B; Q4_K_M = 3.66 GB, Q8_0 = 6.04 GB)",
        "function_fr": "Encodeur texte multilingue pour Wan 2.1/2.2 (4 145 878 880 o ; Q4_K_M = 3,66 Go, Q8_0 = 6,04 Go)",
        "size_gb": 4.15, "license": "Apache-2.0 (from google/umt5-xxl)",
        "commercial_status": "ok",
        "compat_en": "Cross-platform GGUF (shared across Wan 2.1/2.2 models)",
        "compat_fr": "GGUF multi-plateforme (partagé entre les modèles Wan 2.1/2.2)",
        "memory_gb": 8, "disk_gb": 4.5,
        "test_status": "not_tested",
        "install_cmd": "hf download city96/umt5-xxl-encoder-gguf umt5-xxl-encoder-Q5_K_M.gguf --local-dir ~/AI-ENGINES/models/sd-cpp/text_encoders",
    },
    {
        "id": "wan22_ti2v_5b_vae",
        "name": "Wan 2.2 VAE (wan2.2_vae.safetensors)",
        "engine": "sd_cpp",
        "repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
        "families": ["mac_apple_silicon", "windows_nvidia", "windows_amd", "windows_intel", "workstation", "linux_amd"],
        "function_en": "16x16x4 VAE for Wan 2.2 TI2V-5B (1.41 GB, reusable if already present in ComfyUI/WanGP)",
        "function_fr": "VAE 16×16×4 pour Wan 2.2 TI2V-5B (1,41 Go, réutilisable si déjà présent dans ComfyUI/WanGP)",
        "size_gb": 1.41, "license": "Apache-2.0 (from Wan-AI/Wan2.2-TI2V-5B)",
        "commercial_status": "ok",
        "compat_en": "Cross-platform (Wan 2.2 TI2V-5B only)",
        "compat_fr": "Multi-plateforme (Wan 2.2 TI2V-5B uniquement)",
        "memory_gb": 8, "disk_gb": 1.6,
        "test_status": "not_tested",
        "install_cmd": "hf download Comfy-Org/Wan_2.2_ComfyUI_Repackaged split_files/vae/wan2.2_vae.safetensors --local-dir ~/AI-ENGINES/models/sd-cpp/vae",
    },
    {
        "id": "lightx2v_wan22_nvidia",
        "name": "LightX2V Runtime (NVIDIA RTX · Option 1B optionnel)",
        "engine": "lightx2v",
        "repo": "ModelTC/LightX2V",
        "families": ["windows_nvidia", "workstation", "linux_nvidia"],
        "function_en": "Optional few-step FP8/INT8/NVFP4 inference runtime for Wan 2.2 T2V/I2V on NVIDIA CUDA (reuses Wan 2.2 weights)",
        "function_fr": "Runtime optionnel FP8/INT8/NVFP4 pour Wan 2.2 T2V/I2V sur NVIDIA CUDA (réutilise les poids Wan 2.2)",
        "size_gb": 0.5, "license": "Apache-2.0",
        "commercial_status": "ok",
        "compat_en": "Windows/Linux NVIDIA CUDA (12 GB+ VRAM recommended)",
        "compat_fr": "Windows/Linux NVIDIA CUDA (12 Go+ VRAM recommandé)",
        "memory_gb": 16, "disk_gb": 2.0,
        "test_status": "not_tested",
        "install_cmd": "git clone https://github.com/ModelTC/LightX2V ~/AI-ENGINES/lightx2v",
    },
    {
        "id": "hunyuan_video_1_5",
        "name": "HunyuanVideo 1.5 (EXCLU UE)",
        "engine": "external",
        "repo": "tencent/HunyuanVideo-1.5",
        "families": ["windows_nvidia", "workstation"],
        "function_en": "Excluded from VYROLA due to Tencent territorial restrictions",
        "function_fr": "Exclu de VYROLA en raison des restrictions territoriales Tencent",
        "size_gb": 18, "license": "Tencent Hunyuan Community License (EXCLUDES EU, UK, South Korea)",
        "commercial_status": "excluded",
        "blocked": True,
        "compat_en": "BLOCKED — LICENCE EXCLUDES EU, UK, South Korea",
        "compat_fr": "BLOQUÉ — LICENCE EXCLUANT UE, R.-U., Corée du Sud",
        "memory_gb": 24, "disk_gb": 22,
        "test_status": "blocked",
        "warning_en": "Excluded: Tencent Hunyuan Community License excludes the EU, UK, and South Korea.",
        "warning_fr": "Exclu : la licence Tencent Hunyuan exclut l'Union européenne, le Royaume-Uni et la Corée du Sud.",
    },
]


def shared_models_dir(home: Path) -> Path:
    directory = Path(home) / "models-shared"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _is_present_locally(entry: dict, home: Path | None) -> bool:
    import os
    slug = (entry.get("repo") or "").split("/")[-1]
    engine = entry.get("engine", "")
    if not slug:
        return False
    # Delegate to verified weight checks for FastMetal & FastWan so empty dirs never look installed.
    if engine == "fastmetal":
        try:
            from .video_engines.fastmetal import scan_local_models
            return any(m["valid"] and slug.lower() in m["name"].lower() for m in scan_local_models())
        except Exception:                                     # noqa: BLE001
            pass
    if engine == "fastwan":
        try:
            from .video_engines.fastwan import find_local_models
            return any(slug.lower() in n.lower() for n in find_local_models())
        except Exception:                                     # noqa: BLE001
            pass
    if engine == "sd_cpp":
        try:
            from .video_engines.sd_cpp import scan_local_assets
            a = scan_local_assets()
            eid = entry.get("id", "")
            if "umt5" in eid:
                return bool(a.get("text_encoders"))
            if "vae" in eid:
                return bool(a.get("vaes"))
            return bool(a.get("diffusion_models"))
        except Exception:                                     # noqa: BLE001
            pass
    if engine == "lightx2v":
        try:
            from .video_engines.lightx2v import find_lightx2v_python
            return find_lightx2v_python() is not None
        except Exception:                                     # noqa: BLE001
            pass
    user_home = Path.home()
    candidates = [
        user_home / "AI-ENGINES" / "models" / "fastmetal" / slug,
        user_home / "AI-ENGINES" / "models" / "fastwan" / slug,
        user_home / "AI-ENGINES" / "models" / slug,
        user_home / "vyrola-engines" / "models" / "fastmetal" / slug,
        user_home / "vyrola-engines" / "models" / "fastwan" / slug,
        user_home / "FastVideo" / "models" / slug,
    ]
    for var in ("VYROLA_FASTMETAL_MODELS", "VYROLA_FASTVIDEO_MODELS"):
        val = os.environ.get(var, "").strip()
        if val:
            candidates.append(Path(val).expanduser() / slug)
    if home:
        candidates.append(shared_models_dir(home) / entry["id"])
        candidates.append(shared_models_dir(home) / slug)
    return any(c.is_dir() and any(c.iterdir()) for c in candidates if c.name)


def list_models(home: Path | None = None, *, include_blocked: bool = True) -> dict:
    from .video_engines.base import TEST_STATUS_LABELS
    ollama_models: list[str] = []
    try:
        from .ollama import detect as _detect_ollama, has_model as _has_model
        o_info = _detect_ollama(timeout=0.35)
        ollama_models = list(o_info.get("models") or [])
    except Exception:                                         # noqa: BLE001
        _has_model = None
    entries = []
    for raw in MODEL_REGISTRY:
        if raw.get("blocked") and not include_blocked:
            continue
        entry = dict(raw)
        dl = _is_present_locally(entry, home)
        if not dl and entry.get("engine") == "ollama" and ollama_models and _has_model:
            tag = entry.get("ollama_tag") or ((entry.get("install_cmd") or "").split()[-1] if entry.get("install_cmd") else "")
            if tag and _has_model(ollama_models, tag):
                dl = True
        entry["downloaded"] = dl
        ts = entry.get("test_status", "not_tested")
        lbl = TEST_STATUS_LABELS.get(ts, {"fr": ts, "en": ts})
        entry["test_status_label_fr"] = lbl["fr"]
        entry["test_status_label_en"] = lbl["en"]
        entries.append(entry)
    return {
        "models": entries,
        "test_status_labels": TEST_STATUS_LABELS,
        "policy_en": ("VYROLA never downloads models automatically. A download needs your explicit "
                      "confirmation and reuses existing files in the shared model folder."),
        "policy_fr": ("VYROLA ne télécharge jamais les modèles automatiquement. Un téléchargement "
                      "demande votre confirmation explicite et réutilise les fichiers existants du dossier partagé."),
    }


def confirm_download(home: Path, model_id: str, confirmed: bool) -> dict:
    """Explicit confirmation gate — refuses blocked/excluded models and unconfirmed calls."""
    entry = next((model for model in MODEL_REGISTRY if model["id"] == model_id), None)
    if not entry:
        raise ValueError("Unknown model")
    if entry.get("blocked") or entry.get("commercial_status") == "excluded":
        raise ValueError(entry.get("warning_fr") or "This model is excluded due to license restrictions.")
    if not confirmed:
        raise ValueError("Explicit confirmation is required before any model download")
    record = read_json(Path(home) / "vyrola" / "model-confirmed.json") or {}
    record[model_id] = {"confirmed": True, "size_gb": entry["size_gb"], "license": entry["license"]}
    write_json(Path(home) / "vyrola" / "model-confirmed.json", record)
    return {
        "model_id": model_id, "confirmed": True,
        "install_cmd": entry.get("install_cmd", ""),
        "next_en": "Run the displayed install command (or the engine's own downloader) — supports resume via `hf download`.",
        "next_fr": "Exécutez la commande affichée (ou le téléchargeur du moteur) — reprise automatique via `hf download`.",
    }


# ---------------------------------------------------------------------------
# LoRA Style Registry (Chantier 2 — prep only, ZERO auto-download/training)
# ---------------------------------------------------------------------------
LORA_REGISTRY: list[dict] = [
    {
        "id": "vyrola_showroom_wan21_1_3b",
        "name_fr": "Style Vyrola — Showroom Auto Luxe (Wan 2.1 1.3B)",
        "name_en": "Vyrola Style — Luxury Car Showroom (Wan 2.1 1.3B)",
        "pilot": True,
        "base_model": "Wan2.1-T2V-1.3B",
        "architecture": "wan21",
        "format": "safetensors",
        "filename": "vyrola_showroom_wan21_1_3b.safetensors",
        "trigger_word": "VYR_SHOWROOM_LUX",
        "default_strength": 0.70,
        "min_strength": 0.0,
        "max_strength": 1.0,
        "license": "Propriétaire utilisateur (poids entraînés sur vos clips) · base Apache-2.0",
        "commercial_status": "ok",
        "compatible_engines": ["fastwan", "wangp", "sd_cpp"],
        "incompatible_engines": ["fastmetal", "ffmpeg_motion"],
        "distilled_turbo_compatible": False,
        "platforms": {
            "windows_nvidia": "not_trained",
            "linux_nvidia": "not_trained",
            "mac_apple_silicon_mlx": "unsupported_qad_use_sdcpp_or_cloud",
        },
        "badge_fr": "NVIDIA uniquement · PREMIUM (non compatible FastMetal QAD distillé)",
        "badge_en": "NVIDIA only · PREMIUM (incompatible with distilled FastMetal QAD)",
        "trainer": "kohya-ss/musubi-tuner (v0.3.6, Apache-2.0)",
        "note_fr": "Un LoRA Wan 2.1 n'est PAS compatible avec Wan 2.2. Placez le .safetensors dans ~/.vyrola/loras/ après entraînement.",
    },
    {
        "id": "vyrola_showroom_wan22_5b",
        "name_fr": "Style Vyrola — Showroom Auto Luxe (Wan 2.2 TI2V-5B)",
        "name_en": "Vyrola Style — Luxury Car Showroom (Wan 2.2 TI2V-5B)",
        "pilot": True,
        "base_model": "Wan2.2-TI2V-5B",
        "architecture": "wan22_5b",
        "format": "safetensors",
        "filename": "vyrola_showroom_wan22_5b.safetensors",
        "trigger_word": "VYR_SHOWROOM_LUX",
        "default_strength": 0.65,
        "min_strength": 0.0,
        "max_strength": 1.0,
        "license": "Propriétaire utilisateur (poids entraînés sur vos clips) · base Apache-2.0",
        "commercial_status": "ok",
        "compatible_engines": ["sd_cpp", "fastwan", "wangp"],
        "incompatible_engines": ["fastmetal", "ffmpeg_motion"],
        "distilled_turbo_compatible": False,
        "platforms": {
            "windows_nvidia": "not_trained",
            "linux_nvidia": "not_trained",
            "mac_apple_silicon_mlx": "sd_cpp_experimental_untested",
        },
        "badge_fr": "PREMIUM uniquement · Wan 2.2 5B (à entraîner via ai-toolkit / DiffSynth-Studio)",
        "badge_en": "PREMIUM only · Wan 2.2 5B (train via ai-toolkit / DiffSynth-Studio)",
        "trainer": "ostris/ai-toolkit (MIT) ou modelscope/DiffSynth-Studio (Apache-2.0)",
        "note_fr": "musubi-tuner v0.3.6 ne supporte pas TI2V-5B ; utilisez config_wan22_5b_aitoolkit.yaml. Pour Mac, tester via sd.cpp (non testé) ou fusion+quantification.",
    },
]


def apply_lora_trigger(prompt: str, trigger_word: str, *, position: str = "prefix") -> str:
    """Insert ``trigger_word`` into ``prompt`` idempotently (no duplicate)."""
    text = (prompt or "").strip()
    trig = (trigger_word or "").strip()
    if not trig:
        return text
    if trig.lower() in text.lower():
        return text
    if position == "suffix":
        return f"{text}, {trig}" if text else trig
    return f"{trig}, {text}" if text else trig


def resolve_lora_for_engine(
    home: Path | None,
    lora_id: str,
    *,
    engine: str = "",
    mode: str = "auto",
    strength: float | None = None,
    prompt: str = "",
) -> dict:
    """Check LoRA compatibility with ``engine``/``mode`` and resolve its local file path."""
    lid = (lora_id or "").strip()
    if not lid or lid.lower() in ("none", "off"):
        return {"enabled": False, "compatible": True, "prompt": prompt, "reason_fr": "Aucun LoRA actif."}
    entry = next((x for x in LORA_REGISTRY if x["id"] == lid), None)
    if not entry:
        return {"enabled": False, "compatible": False, "prompt": prompt, "reason_fr": f"LoRA inconnu : {lid}."}
    eng = (engine or "").strip().lower()
    m = (mode or "auto").strip().lower()
    if eng and eng in entry.get("incompatible_engines", []):
        return {
            "enabled": False, "compatible": False, "entry": entry, "prompt": prompt,
            "reason_fr": f"Incompatible avec le moteur « {eng} » (poids quantifiés/distillés). Utilisez sd_cpp, fastwan ou wangp, ou fusionnez le LoRA hors ligne.",
        }
    if eng and entry.get("compatible_engines") and eng not in entry["compatible_engines"] and eng != "auto":
        return {
            "enabled": False, "compatible": False, "entry": entry, "prompt": prompt,
            "reason_fr": f"Moteur « {eng} » non listé comme compatible pour {entry['base_model']}.",
        }
    if m in ("turbo", "express") and not entry.get("distilled_turbo_compatible", False):
        return {
            "enabled": False, "compatible": False, "entry": entry, "prompt": prompt,
            "reason_fr": "Incompatible avec le profil TURBO (distillé/quantifié). Passez en mode PREMIUM ou désactivez le LoRA.",
        }
    val = float(entry["default_strength"] if strength is None else strength)
    val = max(float(entry.get("min_strength", 0.0)), min(float(entry.get("max_strength", 1.0)), val))
    if val <= 0.0:
        return {"enabled": False, "compatible": True, "entry": entry, "strength": 0.0, "prompt": prompt,
                "reason_fr": "Force à 0 : LoRA désactivé."}
    lora_file = (Path(home) / "vyrola" / "loras" / entry["filename"]) if home else None
    installed = bool(lora_file and lora_file.is_file() and lora_file.stat().st_size > 1024)
    return {
        "enabled": installed, "compatible": True, "installed": installed,
        "entry": entry, "strength": round(val, 2),
        "trigger_word": entry["trigger_word"],
        "path": str(lora_file) if installed else "",
        "prompt": apply_lora_trigger(prompt, entry["trigger_word"]),
        "reason_fr": "Prêt." if installed else f"Fichier absent ({entry['filename']}). Entraînez ou copiez le .safetensors dans le dossier loras/.",
    }


def list_loras(home: Path, *, engine: str = "", mode: str = "auto") -> dict:
    """List registered LoRAs with local install status and compatibility for ``engine``/``mode``."""
    lora_dir = Path(home) / "vyrola" / "loras"
    items = []
    for entry in LORA_REGISTRY:
        res = resolve_lora_for_engine(home, entry["id"], engine=engine, mode=mode)
        row = dict(entry)
        row["installed"] = bool(res.get("installed", False))
        row["compatible"] = bool(res.get("compatible", False))
        row["reason_fr"] = res.get("reason_fr", "")
        row["expected_path"] = str(lora_dir / entry["filename"])
        items.append(row)
    return {
        "loras": items,
        "lora_dir": str(lora_dir),
        "policy_fr": "Désactivé par défaut. Aucun téléchargement ni entraînement automatique. Vos clips restent 100 % locaux.",
    }
