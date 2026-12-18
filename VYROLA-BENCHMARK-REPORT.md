# VYROLA — Rapport de benchmarks (Lot B, Phase 14)

- **Date (UTC) :** 2026-12-18T18:48:58Z
- **Environnement d'exécution :** `Linux-6.1.158+-x86_64-with-glibc2.36`, 2 vCPUs, **CPU uniquement** (aucun GPU, aucun Apple Silicon, aucun MLX/Metal/CUDA).
- **FFmpeg :** `imageio-ffmpeg` `ffmpeg-linux-x86_64-v9.0.2`.
- **Règle d'honnêteté :** Les mesures ci-dessous proviennent uniquement d'exécutions réelles sur ce CPU Linux. **Aucun gain CPU n'est présenté comme un gain GPU.** Les temps GPU/MLX sur Mac M2 ou Windows NVIDIA restent à exécuter localement avec les scripts fournis.

---

## 1. Résultats réels — `tools/bench-lot-b-suite.py` (CPU Linux, 2 vCPUs)

Durée totale de la suite : **`3,1928 s`**.

| Benchmark | Mesure brute | Détail / Verdict |
|---|---|---|
| Vérification runtime des encodeurs HW | **`0,0891 s`** | Compilés : `h264_nvenc`, `h264_qsv`, `h264_amf` → **vérifiés runtime : `[]`** → repli `libx264` (`software_only: true`) |
| Contenu éditorial 9 plateformes × 12 langues (108 paires) — froid | **`0,4571 s`** | `4,233 ms / paire` (mode déterministe, 0 Ollama) |
| Contenu éditorial 108 paires — cache persistant | **`0,1103 s`** | `108/108` hits (**accélération `4,15×`**) |
| Export 4 formats 1 passe **avec filigrane dynamique alternant** (clip 2 s `640×360` → 4× `720p`) | **`2,1512 s`** | `16:9` `84 632 o`, `9:16` `58 341 o`, `1:1` `63 697 o`, `4:5` `63 797 o` (`ok: true`) |
| Contrôle de raccords (10 images `512×288`, 9 coupes) | **`0,2123 s`** | Métriques auxiliaires uniquement |
| Surcharge `StageProfiler` (1 span + sauvegarde JSON) | **`0,0008 s`** | Négligeable |
| IPC stdio `FastMetalWorkerClient` (`--dry-run`) | **`0,0333 s`** | `start` + `ping` + `stop` (`ok: true`, sans MLX) |

---

## 2. Montée en charge DAG (`MAGIC PARALLEL RENDER ENGINE`) — **orchestration uniquement (`simulated_gpu_execution: true`)**

> Ces chiffres mesurent **uniquement** le temps de construction/planification du graphe DAG en mémoire CPU, **pas** le rendu vidéo GPU.

| Durée cible | Scènes | Nœuds DAG | Chapitres | Temps de construction DAG |
|---:|---:|---:|---:|---:|
| 5 s | 1 | 5 | 1 | `0,196 ms` |
| 15 s | 3 | 11 | 1 | `0,118 ms` |
| 30 s | 6 | 20 | 1 | `0,157 ms` |
| 60 s | 12 | 38 | 1 | `0,258 ms` |
| 300 s (5 min) | 60 | 186 | 5 | `1,413 ms` |
| 1 800 s (30 min) | 360 | 1 111 | 30 | `7,981 ms` |
| 3 600 s (1 h) | 720 | 2 221 | 60 | `17,117 ms` |
| 7 200 s (2 h) | 720 | 2 241 | 80 | `18,521 ms` |

---

## 3. Rappel des benchmarks FFmpeg CPU du Lot A1 (non ré-exécutés, même bac à sable)

- Sondage parallèle 10×1 s : `0,149 s → 0,073 s` (`2,04×`).
- Montage 10×1 s + 2 pistes audio + ducking (`-c:v copy`) : `4,619 s → 0,569 s` (`8,12×`).
- Export 4 formats 1 passe (`13 317 944 o` identiques octet pour octet, `libx264 veryfast CRF 6`) : `4,517 s → 3,629 s` (`1,24×`).

---

## 4. Benchmarks **NON EXÉCUTÉS** dans ce bac à sable (à lancer localement)

- Image simple FLUX.2-klein-4B 4-bit (MFLUX 0.24, M2 16 Go)
- Édition de référence FLUX.2-klein-4B (M2 16 Go)
- FastMetal 1.3B vs 5B (5 s / 15 s / 30 s, froid / tiède / successif, RAM & swap sur M2 16 Go)
- Encodage matériel `h264_videotoolbox` (Mac) et `h264_nvenc` / `h264_amf` / `h264_qsv` (Windows)
- Démo complète SITEVORYX 30 s hybride avec vos captures réelles (cible `< 5 min` non prouvée)

### Commandes reproductibles

**macOS (MacBook Air M2 16 Go+) :**
```bash
PYTHONPATH=. .venv/bin/python tools/bench-lot-b-suite.py --out home/vyrola/profiles/bench-mac.json
PYTHONPATH=. .venv/bin/python tools/bench-fastmetal-m2.py --runs 3 --mode turbo --aspect 16:9 --seconds 5 --seed 42 --out home/vyrola/profiles/bench-m2-fm.json
```

**Windows 10/11 (PowerShell) :**
```powershell
powershell -ExecutionPolicy Bypass -File tools\bench-windows.ps1
```
