# VYROLA — Rapport de licences commerciales (Lot B)

- **Date de vérification (UTC) :** 2026-12-18
- **Licence du dépôt VYROLA (`pyproject.toml`) :** **Apache-2.0**

---

## 1. Composants autorisés pour usage commercial (permissifs)

| Composant / Modèle | Licence officielle | Usage commercial | Remarque |
|---|---|---|---|
| VYROLA Studio (ce dépôt) | Apache-2.0 | **Oui** | Achat unique local-first compatible |
| `mflux-community/mflux` `v0.24.0` | MIT | **Oui** | Nécessite Python 3.11+ |
| `black-forest-labs/FLUX.2-klein-4B` (+ 4-bit) | Apache-2.0 | **Oui** | Réutilisé localement depuis `~/AI-ENGINES/models/mflux/FLUX.2-klein-4B-mflux-4bit` |
| `black-forest-labs/FLUX.2-small-decoder` | Apache-2.0 | **Oui** | ~250 Mo, non téléchargé automatiquement |
| `hao-ai-lab/FastVideo` & `FastMetal-QAD` (1.3B / 5B / 14B) | Apache-2.0 | **Oui** | Scripts MLX T2V uniquement |
| `madebyollin/taehv` (`taew2_2_super`) | MIT | **Oui** | Décodeur vidéo léger |
| `rife-mlx` | MIT | **Oui** | Interpolation de frames |
| `Wan-AI/Wan2.2` (`TI2V-5B`, `I2V-A14B`) | Apache-2.0 | **Oui** | Poids lourds — jamais téléchargés sans validation |
| `Blaizzy/mlx-video` | MIT | **Oui** | Épingler le commit Git lors de l'installation |
| `Z-Image-Turbo` | Apache-2.0 | **Oui** | Alternative image locale |
| `Qwen3` (4B) / `Qwen2.5-{0.5,1.5,7,14,32}B` | Apache-2.0 | **Oui** | Attention : `3B` et `72B` sont exclus ci-dessous |
| `Qwen-Image-Edit-2511` | Apache-2.0 | **Oui** | ~40 Go, trop lourd pour M2 16 Go |
| `stable-diffusion.cpp` | MIT | **Oui** | Optionnel CPU/GPU |
| `FastAPI`, `Pydantic`, `Pillow` (MIT-CMU), `NumPy`, `librosa` (ISC) | MIT / BSD / ISC | **Oui** | Dépendances Python du studio |

---

## 2. Composants conditionnels ou strictement externes (NE PAS embarquer directement)

| Composant | Licence | Condition / Restriction |
|---|---|---|
| **FFmpeg** (`imageio-ffmpeg` / binaire système) | **LGPL v2.1+ ou GPL v2/v3** (si `libx264` activé) | Invoqué **uniquement en sous-processus externe**. Pour une distribution commerciale avec binaire embarqué, respecter strictement la GPL (fournir le code source exact de la build FFmpeg/x264 + avis de licence) ou laisser l'utilisateur installer FFmpeg. |
| **LTX-2.3 / LTX-2.5** | LTX-2 Community License (gated) | Gratuit **uniquement sous 10 M$ de CA annuel** ; contrat commercial au-delà. Non embarqué. |
| **WanGP** | Licence spécifique (§7.2) | **Interdit l'empaquetage / revente payante directe** ; supporté uniquement comme outil externe installé séparément par l'utilisateur. |
| **ComfyUI / Piper / espeak-ng** | GPL-3.0 | Externes uniquement (jamais liés statiquement ni vendus intégrés sans respect GPL-3.0). |

---

## 3. Composants **EXCLUS** (non commerciaux ou écartés)

- **`Kandinsky 6.0`** — **exclu** (consigne utilisateur).
- **`FLUX.2-klein-9B` / `9B-kv`** — licence non commerciale (exclu).
- **`FLUX.2-dev`** — licence non commerciale (exclu).
- **`Qwen-Image-2.1`** — non commercial (exclu).
- **`Qwen2.5-3B` et `Qwen2.5-72B`** — licence Qwen Research / non commerciale (exclus).
- **`MiniMax-H3`** — non commercial / propriétaire (exclu).

---

## 4. API sociales tierces (rappel)

- **YouTube, TikTok, Instagram, Facebook, LinkedIn :** gratuites mais soumises aux conditions d'utilisation et aux **audits / App Review officiels** de chaque plateforme.
- **X API v2 :** **payante à l'usage depuis février 2026** (~0,015 $/post, ~0,20 $ avec lien ; erreur HTTP 402 sans crédits). VYROLA n'impose aucun abonnement et propose le **mode assisté gratuit** pour toutes les plateformes.
