# Guide de préparation d'un dataset LoRA « Style Vyrola »

**Statut :** préparation uniquement *(aucun téléchargement ni entraînement n'est lancé automatiquement)*.  
**Avertissement :** ce guide technique ne constitue pas un avis juridique. **Vérifiez vos droits** avant d'entraîner sur n'importe quelle vidéo.

---

## 1. Cas pilote : publicité voiture de luxe en showroom

Objectif : capturer une **signature visuelle cohérente** (lumière rasante, reflets propres sur marbre/carrosserie, mouvements de caméra fluides et lents, contraste maîtrisé) — et **non** copier un modèle de véhicule précis.

- **Volume recommandé :** **30 à 200 clips** propres de **3 à 5 secondes** chacun (en dessous de 25 : sur-apprentissage rapide ; au-dessus de 200 : gain marginal et coût plus élevé).
- **Variété indispensable :** variez les angles (large, 3/4, bas, détail), les éclairages (jour doux, studio sombre, néons subtils), les mouvements (travelling avant, latéral, orbite lente) et les teintes de carrosserie/décors pour que le LoRA généralise.
- **Un seul plan par clip :** coupez toute transition ou coupe franche interne (`prepare_dataset.py` signale les coupes suspectes).
- **À EXCLURE impérativement :**
  - logos/emblèmes/marques tierces reconnaissables (ou floutés/masqués avant import),
  - plaques d'immatriculation réelles,
  - visages ou personnes identifiables sans autorisation écrite explicite (droit à l'image),
  - clips téléchargés sur Internet / YouTube / TikTok sans licence commerciale autorisant l'entraînement IA,
  - vidéos avec filigranes, sous-titres incrustés, bandes noires ou compression forte.

---

## 2. Manifeste de droits obligatoire (`dataset_manifest.json`)

Placez vos clips bruts dans un dossier local (ex. `lora-datasets/showroom-raw/`, **ignoré par Git**) et copiez `tools/lora/dataset_manifest.example.json` en `dataset_manifest.json`.  
Chaque clip doit renseigner `source`, `author`, **`DROITS`**, `license` et `date`. **Tout clip sans `DROITS` est refusé automatiquement** par `prepare_dataset.py`.

---

## 3. Flux en 4 étapes (100 % local jusqu'à l'entraînement)

```bash
# 1. Normalisation FFmpeg + contrôle qualité + rapport HTML
python tools/lora/prepare_dataset.py \
  --input-dir lora-datasets/showroom-raw \
  --output-dir lora-datasets/showroom-ready \
  --width 832 --height 480 --fps 16 --frames 49
# Ouvrez lora-datasets/showroom-ready/qc_report.html et supprimez tout clip douteux.

# 2. Légendes .txt 100 % locales (Ollama vision sur 127.0.0.1 — refuse toute URL externe)
python tools/lora/caption_local.py \
  --clips-dir lora-datasets/showroom-ready/clips \
  --trigger VYR_SHOWROOM_LUX

# 3. Vérifier l'outil selon la version EXACTE du modèle (Wan 2.1 ≠ Wan 2.2 !)
# - Wan 2.1 1.3B / A14B -> kohya-ss/musubi-tuner v0.3.6 (config_wan21_musubi.toml)
# - Wan 2.2 TI2V-5B     -> ostris/ai-toolkit ou DiffSynth-Studio (config_wan22_5b_aitoolkit.yaml)
#   (musubi-tuner v0.3.6 ne supporte PAS Wan 2.2 TI2V-5B !)

# 4. Simulation & estimation de coût AVANT tout envoi / lancement (ESSAI COURT obligatoire)
python tools/lora/train_wan_runpod.py --base wan21_1_3b --mode short-test --target runpod --dry-run
```

---

## 4. Pourquoi PAS sur Mac 16 Go, et compatibilité des formats

- **Entraînement :** un LoRA vidéo Wan nécessite typiquement **≥ 24 Go de VRAM NVIDIA** *(ex. RTX 4090 / A40 / L40S, ou 16 Go avec `blocks_to_swap` + FP8 mais très lent)* et **32–64 Go de RAM système**. **Ne pas entraîner sur Mac 16 Go** → utilisez un PC NVIDIA `>= 24 Go` ou RunPod (`--target runpod`).
- **Incompatibilité Wan 2.1 vs Wan 2.2 :** l'architecture diffère (et le VAE 16×16×4 de `TI2V-5B` aussi). Un LoRA entraîné sur Wan 2.1 **ne se charge pas** sur Wan 2.2.
- **Format `.safetensors` (NVIDIA) vs Mac MLX (FastMetal QAD) :**
  - Les moteurs **NVIDIA** (`fastwan`, `wangp`) et **`sd_cpp`** chargent directement le `.safetensors` (mode `PREMIUM` ; **désactivé par défaut**).
  - **FastMetal-QAD** (Mac MLX, poids quantifiés INT8 + distillés 3 étapes) **ne charge pas de LoRA directement**. Options sur Mac :
    1. tester le LoRA via **`sd.cpp` (Metal)** *(non testé réellement ici)*,
    2. **fusionner** le LoRA dans les poids de base **avant** distillation/quantification MLX *(opération lourde sur GPU NVIDIA)*,
    3. réserver le LoRA au rendu **Windows/NVIDIA** ou au **mode Cloud PREMIUM optionnel** (Chantier 4).
  - Sur les modèles **distillés/quantifiés `TURBO`**, un LoRA standard peut casser la distillation ou le rythme 3 étapes : le registre marque donc `Style Vyrola` en **`PREMIUM uniquement` / `NVIDIA uniquement`**.

---

## 5. Évaluation & intégration dans VYROLA

```bash
python tools/lora/eval_lora.py \
  --lora ~/.vyrola/loras/vyrola_showroom_wan21_1_3b.safetensors \
  --engine sd_cpp --seed 42 --out bench-results/eval-lora.json
```

Une fois validé, placez le fichier `.safetensors` dans `<dossier VYROLA>/loras/`. Ouvrez **Modèles et styles**, activez **« Style Vyrola »** et ajustez le curseur de force (`0.0` à `1.0`). Le mot-clé déclencheur `VYR_SHOWROOM_LUX` est ajouté automatiquement au prompt.
