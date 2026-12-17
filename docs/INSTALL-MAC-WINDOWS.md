# VYROLA ULTIMATE — Guide d'installation macOS & Windows

> **Principe fondamental** : 100 % local, achat unique, aucun compte ni abonnement obligatoire, **aucun téléchargement massif silencieux** (chaque modèle multi-Go demande votre confirmation explicite et les fichiers existants sont réutilisés automatiquement).

---

## 1. Installation rapide de l'application VYROLA

### macOS (Apple Silicon M1/M2/M3/M4, macOS 14+)
```bash
git clone https://github.com/pnoel3443-design/vyrola-music-video-studio.git
cd vyrola-music-video-studio
./install.sh
./start.sh
```
*(Ou double-cliquez sur `Vyrola Studio.command`.)*

### Windows 10 / 11 (natif — pas d'obligation WSL2)
```powershell
git clone https://github.com/pnoel3443-design/vyrola-music-video-studio.git
cd vyrola-music-video-studio
.\install.ps1   # ou install.bat
.\start.ps1     # ou Vyrola Studio.bat
```

Ouvrez ensuite l'interface dans votre navigateur (généralement `http://127.0.0.1:8000`) et cliquez sur **🪄 Assistant d'installation**.

---

## 2. Moteurs vidéo IA locaux (environnements isolés)

### macOS Apple Silicon — FastMetal-QAD (Apache-2.0)
Si vous possédez déjà `~/AI-ENGINES/FastVideo` et `~/AI-ENGINES/models/fastmetal/FastMetal-{1.3B,5B}-QAD`, **VYROLA les détecte et les réutilise automatiquement sans rien re-télécharger**.

Sinon (venv Python 3.12 **isolé** recommandé) :
```bash
mkdir -p ~/AI-ENGINES/models/fastmetal && cd ~/AI-ENGINES
git clone https://github.com/hao-ai-lab/FastVideo.git && cd FastVideo
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -e '.[mlx]'

# Choisissez un modèle (tailles complètes incluant UMT5-XXL ~11,4 Go) :
# 1.3B (~13,4 Go total, DiT 1,5 Go) :
hf download FastVideo/FastMetal-1.3B-QAD --local-dir ~/AI-ENGINES/models/fastmetal/FastMetal-1.3B-QAD
# 5B (~19,5 Go total, DiT 5,3 Go) :
hf download FastVideo/FastMetal-5B-QAD --local-dir ~/AI-ENGINES/models/fastmetal/FastMetal-5B-QAD
```
> **Variables optionnelles** : `VYROLA_FASTVIDEO_REPO`, `VYROLA_FASTVIDEO_MLX_VENV`, `VYROLA_FASTMETAL_MODELS`, `VYROLA_FASTMETAL_MODEL`.

### macOS Apple Silicon — Images IA locales via `mflux` (MIT, optionnel)
```bash
uv tool install mflux
# Modèles Apache-2.0 uniquement (NE PAS installer FLUX.2-klein-9B non commercial) :
# FLUX.2-klein-4B (~4,3 Go 4-bit) ou Z-Image-Turbo (~5,5 Go 4-bit)
```

### Windows natif — WanGP (NVIDIA GTX 10XX+ / AMD RDNA 2–4)
Installez **WanGP** séparément dans son propre dossier depuis son dépôt officiel (licence externe **WanGP Community License 2.0**, jamais embarquée dans VYROLA). VYROLA privilégie automatiquement les moteurs natifs Windows avant WSL2.

### Linux / Windows WSL2 — FastWan (CUDA 12.6/13.0, Apache-2.0)
Consultez l'assistant graphique **🪄 Assistant d'installation** pour les commandes exactes dans un venv isolé (`~/vyrola-engines/fastvideo/.venv`).

---

## 3. Scripts de validation locale
- **macOS** : `./tools/validate-local-mac.sh` (ajoutez `VYROLA_BENCH_SECOND_RUN=1` pour comparer nouveau prompt vs prompt caché).
- **Windows** : `.\tools\validate-local-windows.ps1`.
