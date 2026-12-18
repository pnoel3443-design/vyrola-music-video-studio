# VYROLA ULTRA TURBO ENGINE — Recherche, Profilage & Audit des Licences Commerciales

- **Date :** 2026-12-17 (UTC)
- **Branche :** `arena/339e66be-vyrola-music-video-studio` (basée sur le point validé `e7ee744`, tag local de sauvegarde `pre-ultra-turbo-e7ee744`)
- **Branche `main` :** strictement intacte (`936e5a0da04205f8736eb259719f8a056da212d5`)
- **Environnement d'audit :** sandbox Linux `x86_64` CPU uniquement (aucun Apple Silicon, aucun GPU CUDA, aucun macOS/Windows). Les temps GPU M2 ci-dessous proviennent uniquement des mesures réelles fournies par l'utilisateur ou de calculs analytiques FLOPs explicitement identifiés.

---

## 1. Point de référence critique : Mac M2 16 Go (`FLUX.2-klein-4B`)

> **Avertissement méthodologique essentiel :** Les mesures de référence réelles fournies par l'utilisateur sur Mac M2 16 Go (`FLUX.2-klein-4B`, MFLUX 4-bit, `1024×576`, 4 étapes) utilisaient **déjà** `--compute-precision float16`. En conséquence, **`float16` n'est jamais compté comme un nouveau gain** ; il constitue la baseline de référence.

| Mesure réelle utilisateur (Mac M2 16 Go, MFLUX 4-bit, `1024×576`, 4 étapes, `float16`) | Temps mesuré | Statut |
|---|---:|---|
| Première génération (T2I) | **39,66 s** | Mesure réelle utilisateur |
| Édition avec image de référence (`--low-ram`) | **71,39 s** | Mesure réelle utilisateur |
| Édition avec image de référence (sans `--low-ram`) | **72,90 s** | Mesure réelle utilisateur |
| Phase de débruitage seule (édition) | **~66 s** (`~5,4 s` de surcharge) | Mesure réelle utilisateur |

### Analyse FLOPs / tokens / cache KV (`FLUX.2-klein-4B`, 25 blocs, `d=3072`, `mlp=9216`, stride 16, `300 KiB`/token ref)

- **T2I `1024×576 + 512 txt` (4 étapes) :** `78,84 TFLOPs` (soit `~2,30 TFLOP/s` effectifs à `34,3 s` — limité par le calcul, pas par la bande passante).
- **Édition `1024×576 + ref 1024×576 + 512 txt` (4 étapes) :** `157,84 TFLOPs` (`2,00×` T2I, cohérent avec `66 / 34,3 = 1,92×`, soit `~2,39 TFLOP/s`).
- **Conclusion physique honnête :** À `1024×576` natif en 4 étapes, atteindre `10 s` en T2I sur un M2 de base exigerait `7,88 TFLOP/s` effectifs (hors de portée du matériel sans réduire le travail de calcul). Les cibles expérimentales `10–20 s` (T2I) et `20–30 s` (Edit) reposent donc sur la combinaison **strictement mesurée en A/B** de :
  1. **Worker persistant IPC (`mflux_worker.py`)** + caches prompt / latents de référence : élimine la surcharge de rechargement (`~5 s`/appel) — **sans perte qualité**.
  2. **Sortie anticipée `Qwen3-4B` après la couche 27** (`Flux2PromptEncoder` n'exploite que les couches `(9, 18, 27)` sur 36) : évite 9 couches + `norm` inutiles — à valider en A/B sur M2.
  3. **Réduction des tokens texte** (`512 → 256 / 128`) : **strictement désactivée en `PREMIUM` et `CINEMA`** (512 verrouillé) ; activable uniquement en `EXPRESS`/`TURBO`/`AUTO` et soumise à validation qualité A/B.
  4. **`FLUX.2-small-decoder` (Apache-2.0, `249,5 Mo`)** : optionnel, jamais téléchargé automatiquement (`~1,4×` sur le décodage seul d'après BFL/MFLUX PR `#897`).
  5. **Réduction de résolution native / image de référence** (`768×432`, `640×368`) : **strictement interdite en `PREMIUM` et `CINEMA`** ; réservée à `EXPRESS`/`TURBO`/`AUTO`.
  6. **`Flux2KVCache` (MFLUX PR `#1023`)** : **expérimental et DÉSACTIVÉ par défaut** (seul `9b-kv` a été entraîné avec ; `4b` ne l'a pas été). Activé uniquement sur opt-in explicite pour benchmark A/B qualité + vitesse.
  7. **Pistes écartées :**
     - `mx.float16` global sur tout le modèle → images **entièrement noires** (seul `--compute-precision float16` conserve le résiduel `bf16` ; déjà actif dans la baseline).
     - `mlx-teacache` → **aucun gain** sur un modèle distillé 4–8 étapes (`FLUX.2-klein`).
     - `small_text_encoder` couplé à `--low-ram` → découplé (`21,7 %` d'erreur par token / dérive d'identité documentée sur l'adaptateur `Qwen3-0.6B`).

---

## 2. Audit des licences commerciales (sources officielles)

*Note : cet audit synthétise les fichiers `LICENSE` / cartes officielles consultés le 2026-12-17. Il ne remplace pas un avis juridique formel.*

| Composant / Modèle | Licence officielle | Source vérifiée | Statut VYROLA | Notes |
|---|---|---|---|---|
| `mflux` (`mflux-community/mflux`) | **MIT** | https://github.com/mflux-community/mflux/blob/main/LICENSE | **OK** | Wrapper externe (venv utilisateur, Py 3.11+, Pillow 13+) |
| `FLUX.2-klein-4B` (4B uniquement) | **Apache-2.0** | https://huggingface.co/black-forest-labs/FLUX.2-klein-4B | **OK** | Attention : `9B` et `9B-kv` sont **non-commerciaux** |
| `FLUX.2-small-decoder` | **Apache-2.0** | https://huggingface.co/black-forest-labs/FLUX.2-small-decoder | **OK** | `249,5 Mo`, opt-in, pas de téléchargement auto |
| `qwen3-0.6b-4b-adapter` | **Apache-2.0** | https://huggingface.co/AiArtLab/qwen3-0.6b-4b-adapter | **OK (opt-in)** | Découplé de `--low-ram` (dérive d'identité) |
| `Z-Image-Turbo` | **Apache-2.0** | Registre VYROLA | **OK** | Alternative rapide T2I |
| `Wan 2.2` (`TI2V-5B`, `1.3B`, `14B`) | **Apache-2.0** | https://huggingface.co/Wan-AI | **OK** | Poids autorisés commercialement |
| `FastVideo` / `FastMetal` / `rife-mlx` | **Apache-2.0** / **MIT** | https://github.com/hao-ai-lab/FastVideo | **OK** | FastMetal MLX = **T2V uniquement** |
| `taehv` / `taew2_2_super` | **MIT** | https://github.com/madebyollin/taehv | **OK** | Détection optionnelle ajoutée dans `fastmetal.py` |
| `mlx-taef` | **MIT** | https://github.com/IonDen/mlx-taef | **OK (opt-in)** | Aperçus live ~30 ms (`mflux>=0.24`, Pillow 13+) |
| `stable-diffusion.cpp` (`sd-cli`) | **MIT** | https://raw.githubusercontent.com/leejet/stable-diffusion.cpp/master/LICENSE | **OK (détection)** | Vérifié le 2026-12-17. Backend secondaire (CUDA/Vulkan) |
| `Blaizzy/mlx-video` | **MIT** | https://raw.githubusercontent.com/Blaizzy/mlx-video/main/LICENSE | **OK (expérimental)** | Vérifié le 2026-12-17. Poids Wan 2.2 Apache-2.0 ; non testé ici |
| `lpalbou/mlx-gen` | **MIT** | https://raw.githubusercontent.com/lpalbou/mlx-gen/main/LICENSE | **OK (veille)** | Vérifié le 2026-12-17. Non intégré directement |
| `Qwen/Qwen-Image-Edit-2511` (20B) | **Apache-2.0** | https://huggingface.co/Qwen/Qwen-Image-Edit-2511 | **OK (veille)** | 20B (~40 Go BF16) — hors M2 16 Go ; distinct de `Qwen-Image-2.1` |
| `OpenMOSS/MOSS-Image` (5B) | **Apache-2.0** | https://github.com/OpenMOSS/MOSS-Image/blob/main/LICENSE | **OK (veille)** | CUDA/Diffusers (oct. 2026), pas de support MLX |
| `Qwen3` / `Qwen2.5-{0.5,1.5,7,14,32}B` | **Apache-2.0** | Registre VYROLA | **OK** | Attention : `Qwen2.5-3B` et `72B` sont non-commerciaux |
| `LTX-2.3 / LTX-2.5` (Lightricks) | **LTX-2.x Community** (`<$10M` ARR) | Lightricks | **Conditionnel** | Externe uniquement (`~40 Go` MLX, clause filigrane/provenance) |
| `WanGP` | **WanGP Community 2.0** | WanGP | **Conditionnel** | §7.2 interdit l'encapsulation payante — outil externe uniquement |
| `ComfyUI` / `Piper` / `espeak-ng` | **GPL-3.0** | Dépôts officiels | **Conditionnel** | Exécutés comme processus externes uniquement |
| `Qwen-Image-2.1` | **Qwen Research License** | Alibaba Qwen | **BLOQUÉ** | Non-commercial (`commercial_status="non_commercial"`) |
| `FLUX.2-klein-9B / 9B-kv / dev` | **FLUX Non-Commercial** | Black Forest Labs | **BLOQUÉ** | Exclu par token dans `image_gen.py` |
| `MiniMax-H3` | **Restrictive** (exclut UE/UK/US/KR) | MiniMax | **EXCLU** | `commercial_status="excluded"` |
| `Kandinsky 6.0` (`kandinskylab`) | **MIT** (origine Sber/AIRI, CUDA) | GitHub | **EXCLU** | **Exclu par décision explicite utilisateur** |
