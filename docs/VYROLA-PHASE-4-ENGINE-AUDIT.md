# VYROLA Phase 4 — Audit des moteurs vidéo & architecture d'intégration

*Document d'audit — décembre 2026. Toutes les affirmations proviennent de la
documentation officielle des projets (liens en fin de document) et de vérifications
dans ce dépôt. Rien n'est présenté comme testé s'il ne l'a pas été.*

---

## 1. Wan2GP / WanGP (Windows — NVIDIA / AMD)

| Critère | Vérifié | Détail |
|---|---|---|
| Dépôt | ✅ | github.com/deepbeepmeep/Wan2GP (« WanGP ») |
| Licence code | ✅ | **WanGP Community License 2.0** : usage local gratuit (domicile/travail), y compris sorties commerciales (crédit « WanGP » si vous vendez directement une sortie) ; **interdiction** de revendre/rebrander/intégrer WanGP dans un produit payant, API payante, SaaS ou OEM sans licence écrite |
| Tiers | ✅ | Le code et modèles tiers conservent leurs propres licences (ex. Wan 2.1/2.2 = Apache 2.0) |
| Divulgation intégration | ✅ | **Obligation explicite** : tout produit intégrant WanGP doit le divulguer dans l'UI **et** la documentation → respecté dans VYROLA (bandeau moteurs + ce document) |
| GPU | ✅ | NVIDIA GTX 10XX et plus (CUDA), **AMD RDNA 2-4** (soutenu), RTX Spark mémoire partagée |
| VRAM | ✅ | 4-6 GB min selon modèles, quantification INT8 / FP8 / GGUF / NVFP4 / Nunchaku ; Smart Streaming depuis le disque |
| I2V / T2V | ✅ | Wan 2.1/2.2 T2V/I2V/TI2V-5B, MiniMax H3, LTX-2/2.3/2.5, HunyuanVideo, Kandinsky, MAGI-2 |
| Images début/fin | ✅ | Drapeaux média S (start) / E (end) ; continuation vidéo (V) ; guides audio (A/B) |
| Durée | ✅ | `video_length` en secondes (« 10s »), arrondi au nombre d'images autorisé par le modèle ; `force_fps` |
| File d'attente | ✅ | Web Queue, batch (manifest), post-processing, remux audio |
| API d'intégration | ✅ | `shared/api.py` (in-process : `init(root=…)` → `submit_task(settings)` → événements progress/preview/stream → `result()`), API web v2.1, MCP (désactivé par défaut), **mode headless CLI** |
| Testé par VYROLA | ❌ | Non : aucune machine Windows/GPU dans l'environnement de build. **Adaptateur + bridge livrés, contrat testé ; validation matérielle = procédure reproductible (rapport final)** |

**Décision** : moteur retenu pour **Windows (NVIDIA + AMD)** via adaptateur
`mmv/vyrola/video_engines/wangp.py` + bridge JSON `wangp_bridge.py` exécuté
**dans l'environnement WanGP** (jamais importé dans VYROLA — pas de dépendance
lourde, gestion mémoire native conservée).

## 2. Phosphene (macOS — Apple Silicon)

| Critère | Vérifié | Détail |
|---|---|---|
| Dépôt | ✅ | github.com/mrbizarro/Phosphene + phosphene.video |
| Licence code | ✅ | **MIT** (application) |
| Licence modèles | ⚠️ | **Variable par modèle** : LTX-2.x Community Licence (utilisable UE) ; **MiniMax H3 Community Licence = EXCLUANT UE, R.-U., Corée du Sud, États-Unis** → pour un utilisateur français, H3 est **juridiquement indisponible** ; YuE2 (musique) = CC BY-NC 4.0 ; Ideogram 4 / FLUX.1 Krea / Bria = non-commercial. Phosphene impose l'acceptation de licence dans son UI (HTTP 451 sinon) — **VYROLA n'accepte jamais une licence à la place de l'utilisateur** |
| Matériel | ✅ | **Apple Silicon M1-M5, 16 Go+ de mémoire unifiée uniquement** (pas Intel Mac, pas Windows). MLX |
| I2V | ✅ | Mode « Image (animate your picture) », images de début **et** de fin, Keyframes (3-8), Extend, Lip-sync (voix/chant), Remix (Motion Control = copie le mouvement d'un clip guide), Remake (video-to-video), Upscale & Face Fix |
| Audio / lip-sync | ✅ annonces | Lip-sync documenté (Qwen3-TTS, YuE2) ; **jamais annoncé opérationnel par VYROLA sans notre propre test vidéo+audio** (règle permanente) |
| Éditeur | ✅ | Timeline intégrée, sous-titres SRT/gravés, `phosphene_open_cut` |
| API d'intégration | ✅ | **Un seul serveur local HTTP** (page web = app Mac = outils agent). Découverte : `PHOSPHENE_URL` → `~/.phosphene/servers/<port>.json` → ports 8198 (Pinokio), 8199 (dev), 8930-8999 (app). `GET /agents/info` = statut/engines ; jobs via `/queue/add`, `/status`, `/file` ; CLI + MCP (`phosphene_make_video`, `phosphene_wait`, `phosphene_fetch`, `phosphene_stop`…) |
| Benchmarks publics | ✅ | 3 587 Macs réels / 117 736 rendus (CC-BY-4.0) sur phosphene.video/benchmarks/ |
| Taille modèles | ✅ | Pack « Smallest » ~23-30 Go, « Compact » ~39 Go, « Full » ~75 Go — **jamais téléchargés par VYROLA** |
| Testé par VYROLA | ❌ | Non : pas de Mac dans l'environnement de build. Adaptateur HTTP livré, contrat testé ; validation = procédure reproductible |

**Décision** : moteur retenu pour **Mac Apple Silicon** via adaptateur HTTP
`mmv/vyrola/video_engines/phosphene.py` (stdlib uniquement, découverte de
serveur locale). Défaut moteur = **LTX** (licencié dans l'UE), jamais H3.

## 3. Comparaison avec les alternatives étudiées

| Option | Pourquoi retenue / écartée |
|---|---|
| **WanGP** (Win) | ✅ Retenu : licence gratuite claire, I2V + images début/fin, AMD + NVIDIA, API/headless documentés, optimisations VRAM vérifiées |
| **Phosphene** (Mac) | ✅ Retenu : MIT, natif MLX, API locale unique, animate-your-picture + start/end frames, benchmarks réels publics |
| ComfyUI + CogVideoX / LTX-2 | ⚖️ Conservé comme voie « Studio Pro » existante (comfy_sdk, phase 1) : très flexible mais pipeline/nœuds à maintenir ; moteurs graphiques requis ; moins simple que les deux ci-dessus pour le mode Magic |
| LTX-Desktop-WanGP | ➖ Démonstrateur tiers de l'API WanGP ; utile comme preuve du contrat d'API, pas un moteur distinct |
| Mochi-1 / Hunyuan / CogVideoX seuls (diffusers) | ➖ Possibles mais : VRAM élevée (24 Go+ pour Mochi), pas d'API produit, licences spécifiques ; couverts via WanGP/ComfyUI quand nécessaire |
| Wav2Lip (lip-sync) | ❌ Écarté (déjà en phase 2) : licence **non-commercial** |
| LatentSync 1.5 (Apache 2.0) / MuseTalk (MIT) | ⏳ Candidats lip-sync futurs, NVIDIA seulement — phase 4 : non intégrés (hors priorité, jamais annoncés opérationnels) |
| Services cloud payants (Runway, Kling API…) | ❌ Jamais sans consentement explicite + clé personnelle (règle permanente) |

**Moteur commun ?** Aucun moteur unique ne couvre Windows+NVIDIA+AMD **et**
Apple Silicon avec la même licence : l'architecture à **adaptateurs
indépendants** (contrat commun) est la méthode la plus simple et la plus
performante — chaque moteur garde sa gestion mémoire native, VYROLA reste
léger et ne recrée rien.

## 4. Architecture d'intégration retenue

```
mmv/vyrola/video_engines/
├── base.py             # contrat commun : detect() / capabilities() / GenerationRequest / GenerationResult
├── ffmpeg_motion.py    # rendu RÉEL de mouvement caméra (zoom/pan/drift) — fallback honnête, label « camera_animation »
├── phosphene.py        # adaptateur HTTP local (Apple Silicon) — jobs, statut, stop
├── wangp.py            # adaptateur WanGP (Windows) — détection d'installation, bridge
└── wangp_bridge.py     # s'exécute dans l'env WanGP (shared.api) — JSON stdio
```

- **Jamais de fusion des moteurs** : chaque adaptateur est indépendant.
- **Honnêteté** : chaque moteur expose les 7 statuts (installé et testé /
  installé non testé / compatible en théorie / non installé / non recommandé /
  incompatible / service externe payant). Sans moteur, le studio reste
  **entièrement utilisable** : storyboard, montage FFmpeg, audio, export.
- **Sécurité** : les étapes texte de Magic Safety restent essentielles et non
  désactivables sur toutes les routes d'import d'image, de description de
  mouvement et de rendu ; les étapes visuelles restent signalées « non
  vérifiées » sans détecteur installé.
- **Modèles** : registre `models_registry.py` (taille/licence/compatibilité/
  mémoire/statut de test **avant** tout téléchargement) ; **aucun
  téléchargement automatique** ; confirmation explicite requise ; dossier de
  modèles partagé prévu.

## 5. Sources officielles (décembre 2026)

- https://github.com/deepbeepmeep/Wan2GP (+ docs/API.md, LICENSE.txt, MODELS.md)
- https://github.com/mrbizarro/Phosphene (+ phosphene.video/docs/agent-tools/, docs/API.md, LICENSE)
- https://huggingface.co/Lightricks/LTX-2 (licence LTX-2.x Community)
- https://github.com/THUDM/CogVideoX (licence CogVideoX)
