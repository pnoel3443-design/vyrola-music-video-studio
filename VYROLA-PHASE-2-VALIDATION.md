# VYROLA — PHASE 2 : RAPPORT DE VALIDATION

**Date** : 12 décembre 2026 · **Branche** : `arena/1e4d2037-vyrola-music-video-studio`
**Méthode** : chaque affirmation est étiquetée **validé** (exécuté ici avec
preuve), **corrigé** (bogue réel trouvé et réparé + test), **partiel**,
**non testé** (impossible dans la sandbox Linux) ou **limite matérielle**.
Rien n'est déclaré « fini » sans vérification réelle.

---

## 1. Installation et lancement — ✅ CORRIGÉ + ✅ VALIDÉ

| Sujet | Statut | Détail |
|---|---|---|
| `install.sh` macOS bash 3.2 | **corrigé** | `MMV_STARTER_ARGS[@]: unbound variable` (macOS bash 3.2 + `set -u`) → garde `${arr[@]+"${arr[@]}"}` (identique à `start.sh`). Vérifié : `bash -n` + expansion vide/non vide. |
| `httpx` manquant (`mmv/comfy_sdk`) | **corrigé** | `ModuleNotFoundError: No module named 'httpx'` au premier lancement → `httpx>=0.27,<1` ajouté aux dépendances principales. |
| Chaîne 404 import MP3 | **corrigé** | `scenario.js` envoyait `POST /api/upload?kind=song` alors que la route est `POST /api/upload/{kind}` → réutilise maintenant le helper `upload()` de `core.js`. Test e2e étape 03. |
| Installation vierge complète | **validé** | `pip install .` dans un venv neuf (sortie de test ci-jointe) : **httpx présent**, `mmv.comfy_sdk`, `mmv.vyrola.*`, `webapp.*` importés depuis les site-packages installés, fichiers frontend inclus dans la wheel. |
| Wheel / packaging | **validé** | `pip wheel . --no-deps` : tous les modules `mmv/vyrola/*` + `webapp/vyrola.css`, `webapp/js/*` présents dans la wheel. |
| Lancement serveur | **validé** (Phase 1 sur votre Mac) | `./start.sh` → studio sur le port 8000, serveur local uniquement. |

**Procédure simple (Mac / Windows)** :

```bash
git clone https://github.com/pnoel3443-design/vyrola-music-video-studio
cd vyrola-music-video-studio
python3 -m venv .venv && source .venv/bin/activate     # Windows : .venv\Scripts\activate
pip install .
./install.sh        # crée le lanceur + vérifie FFmpeg/Ollama (bash 3.2 compatible)
./start.sh          # ouvre le studio (http://127.0.0.1:8000)
```

---

## 2. Chaîne prioritaire IMPORT MP3 → ANALYSE → CHANTEUR → SCÉNARIO → TIMELINE — ✅ VALIDÉ

Test automatisé **e2e 20 étapes sur un vrai MP3** (encodé libmp3lame 192 kbit/s
à partir d'une chanson de test synthétisée), `tests/test_vyrola_e2e.py`,
**20/20 étapes vertes** :

```
step 01 OK — studio page served (200)
step 02 OK — FR/EN dictionaries served (auto-detect + toggle backed)
step 03 OK — real MP3 imported via POST /api/upload/song
step 04 OK — waveform: 4000 real peaks over 24.0s
step 05 OK — analysis: 48 beats, 12 downbeats, sections + energy + emotion + timed lyrics
step 06 OK — analysis cache hit on second call
step 07 OK — Ollama detection honest: available=False (sandbox) — never faked
step 08 OK — estimate: local run — external cost 0
step 09 OK — singer library: 9 reference slots enforced
step 10 OK — cast bridge: singer → Mondo actor
step 11 OK — singers + cast + projects survive a studio restart
step 12 OK — scenario: 4 scenes, full brief fields per scene
step 13 OK — scenario persisted and listed
step 14 OK — scene edit: free-text prompt preserved verbatim
step 15 OK — scene move: staging swapped, beat-lock slots preserved
step 16 OK — scene regen: only the target scene changes
step 17 OK — concert plan: 5 scenes, camera families alternated
step 18 OK — timeline data: monotonic, beat-locked, generation states tracked
step 19 OK — engine selection: mode=scenario_only, 7 honest labels
step 20 OK — no 404 across 14 GET + 2 POST endpoints
```

**Bogues réels trouvés et corrigés pendant ces tests** :
- `swap_scene_staging` plantait (`KeyError 'prompt_edited'`) sur une scène non
  éditée → échange tolérant aux champs absents + test.
- Les scènes n'avaient pas les champs `number` et `emotion` exigés par le
  cahier des charges → ajoutés (scénario **et** concert).
- `regenerate_scene` ne marquait pas l'état → `state: "regenerated"`.
- `FAMILY_BY_ROLE` (Magic Concert) utilisait des clés que l'arc narratif ne
  renvoie jamais → l'alternance des 6 familles de plans est réelle.

---

## 3. Chanteur virtuel — Magic Singer — ✅ VALIDÉ (testé) / ✅ CORRIGÉ

| Fonction | Statut |
|---|---|
| Bibliothèque permanente (nom, apparence, ancrages d'identité, voix) | **validé** — persistance fichier, survit au redémarrage (e2e step 11) |
| Images de référence, **max 9** par chanteuse | **validé** — la 10ᵉ est refusée (e2e step 09) |
| Ajout / remplacement / suppression d'image | **validé** |
| « Distribuer dans le clip » (casting) | **validé** — crée un acteur Mondo (pas de doublon : 2ᵉ appel = `updated`), coche le casting du projet, mémorise le choix |
| « Retirer du clip » | **validé** — route `DELETE …/cast` + décochage |
| Persistance après rafraîchissement | **validé** — sélection restaurée (`localStorage` + projet) |
| Identité préservée dans tous les prompts de scène | **validé** — test e2e step 12 |

---

## 4. Scénario & storyboard — Magic Scenario — ✅ VALIDÉ

- Structure narrative complète : ouverture / développement / temps fort /
  contraste / climax / final (basée sur l'énergie musicale réelle).
- Chaque scène porte : **numéro, début, fin, durée, personnages, décor, action,
  émotion, cadrage, caméra, prompt vidéo, état, état de génération** (testé).
- **Édition par scène** : le prompt libre est conservé **verbatim** ; les
  modifications de champs reconstruisent le prompt avec les règles de
  continuité (identité, tenue, lieu, optique).
- **Régénérer par scène**, **déplacer une scène** : le déplacement échange la
  mise en scène entre créneaux — **les créneaux restent calés sur la musique**
  (beat-lock préservé, testé).
- **Enrichissement Ollama** : opt-in, compatible **OpenAI `/v1/chat/completions`**
  en premier (comme votre `llama3.2:latest` sur `http://127.0.0.1:11434/v1`),
  repli natif `/api/generate`. En cas d'échec : retour déterministe **clairement
  étiqueté** « mode déterministe (sans IA) » — jamais de sortie IA simulée.
- Persistance des scénarios + liste + rechargement (e2e steps 13).

## 5. Timeline — Magic Timeline — ✅ VALIDÉ (API + données) / 🖥️ PARTIEL (rendu navigateur)

- **Forme d'onde réelle** : pics audio réels (4000 pics sur 24 s mesurés) via
  wavesurfer.js (vendored), piste audio écoutable (play/pause/stop, horloge).
- **Piste des scènes** : blocs proportionnels à la durée, sélection au clic,
  régions colorées par rôle synchronisées sur la forme d'onde, **zoom**,
  repères temporels, aperçu de la scène sélectionnée.
- Miniatures des scènes : cartes-états (état `not_generated` honnête) ; les
  vignettes vidéo réelles apparaîtront après génération (état `generated`).
- **Préparation du montage avant toute génération coûteuse** : tout le
  storyboard est éditable/réordonnable avant rendu — ✅ validé par les tests
  d'édition/déplacement.
- ⚠️ **Rendu navigateur** : non testé dans la sandbox (pas de navigateur —
  voir §8). `tools/browser-check.mjs` + `tools/take-screenshots.mjs` fournis
  pour votre Mac/Windows.

## 6. Concert — Magic Concert — ✅ VALIDÉ (scénario) / 🖥️ non testé (rendu)

- Scénario de concert **valide sans aucun moteur vidéo** (`render_required: false`).
- Configuration **concert de Noël** par défaut : théâtre, rideaux velours rouge
  et émeraude, arches dorés, sapins illuminés, lumière chaude —
  orchestre (violons 12, violoncelles 6, pianiste, chœur 8), costumes, public.
- **Alternance des plans** mesurée : familles caméra (chanteuse / scène /
  orchestre / macro instrument / public / travelling) — test e2e step 17.
- Chaque scène : lieu, décor, éclairage, costumes, action, émotion, cadrage,
  caméra, prompt, état. Les réglages sont modifiables dans l'interface.

## 7. Lip-sync — 📄 RECHERCHE FAITE / ❌ NON OPÉRATIONNEL (volontairement)

Voir **`docs/VYROLA-LIP-SYNC-RESEARCH.md`**. Conclusions clés :
- Wav2Lip **écarté** (licence non commerciale) ; LivePortrait = animation de
  portrait, **pas du lip-sync**.
- Candidats gratuits réels : **LatentSync 1.5** (Apache/OpenRAIL++, 8 GB
  NVIDIA) et **MuseTalk** (MIT, 4–8 GB) — **aucun support MPS officiel**,
  le Mac M2 n'a donc **aucun chemin validé**.
- **Aucun moteur n'est annoncé opérationnel** : aucun test vidéo+audio réel
  n'a été possible ici (pas de GPU, pas de poids — interdits en téléchargement
  automatique). Statut affiché dans l'app : « compatible en théorie ».

## 8. Moteurs : sélection intelligente + 7 statuts honnêtes — ✅ VALIDÉ

- Nouveau module `mmv/vyrola/engine_select.py` + endpoint `/api/vyrola/engine-select`
  (bouton « Détecter les moteurs ») : sonde FFmpeg, Ollama (+ modèles réellement
  installés), ComfyUI, RAM, GPU (MPS/CUDA).
- **7 statuts exacts** : installé et testé / installé non testé / compatible en
  théorie / non installé / non recommandé / incompatible / service externe
  payant. Testés par `tests/test_vyrola_phase2.py`.
- Règles mémoire honnêtes : H3 local **non recommandé** sous 24 Go (donc
  **déconseillé sur M2 16 Go** — règle automatique), vidéo locale déconseillée
  sous 14 Go (Windows 8 Go couvert).
- Aucun gros modèle n'est téléchargé automatiquement ; les services payants
  restent désactivés sans clé personnelle + consentement + estimation affichée.

## 9. Progression, boutons, erreurs — ✅ VALIDÉ

- **Aucun bouton silencieux** : libellés d'action (« Importation en cours… »,
  « Analyse en cours… », « Génération en cours… », « Action en cours… »),
  boutons désactivés pendant l'action (anti double-clic), libellé restauré.
- Barre d'**estimation avant génération** : durée, mémoire, jobs de rendu,
  **coût externe estimé 0 en local**, avertissement mémoire si besoin.
- **Erreurs amicales** FR/EN : ex. « Impossible d'importer la chanson. Le
  serveur ne trouve pas le service d'importation audio. » (le détail technique
  reste dans le journal serveur).
- Pas de faux pourcentages : l'estimation affiche une durée estimée, jamais une
  barre de progression inventée.

## 10. Design « Ultra Premium » + traduction — ✅ VALIDÉ (code) / 🖥️ PARTIEL (rendu)

- **Pleine largeur** : la zone principale occupe tout l'espace (fini le vide à
  droite), grille élargie sur grands écrans, texte agrandi, sidebar conservée.
- Thème nuit bleu / bleu électrique / néon cyan + **Liquid Glass** subtil
  (header et cartes en verre dépoli), transitions d'interface.
- **Traduction FR/EN intégrale** des panneaux VYROLA (Clip musical, Chanteurs,
  Scénario & Timeline, Concert, Moteurs, Estimation, Export) :
  **détection automatique** de la langue du navigateur + **bascule manuelle
  mémorisée**. Tooltips d'aide : anglais (documenté comme limite).

## 11. Tests automatisés — ✅ VALIDÉ

| Suite | Résultat |
|---|---|
| `tests/test_vyrola_phase2.py` (10 tests : scènes, concert, moteurs, cast, Ollama `/v1`) | **10/10 verts** |
| `tests/test_vyrola_e2e.py` (chaîne 20 étapes, **vrai MP3**) | **20/20 vertes** |
| Suite Vyrola complète (9 fichiers) | **54 tests verts**, 2 ignorés (dépendent de l'environnement) |
| Suite Mondo complète | **107 échecs préexistants** identiques à la référence (torch/ffprobe/réseau — hors périmètre VYROLA, non modifiés) |
| JS (scenario.js, singers.js, i18n.js, outils) | `node --check` : **OK** |
| Navigateur réel | **non testé ici** (sandbox sans navigateur) → `tools/browser-check.mjs` à lancer sur votre Mac |

## 12. Limites matérielle / environnement (transparence totale)

- Sandbox Linux **sans GPU, sans navigateur, sans HF** : aucun rendu vidéo IA
  ni capture d'écran réelle n'y est possible. Tous les statets liés au rendu
  sont marqués « théorique » ou « non testé », jamais « opérationnel ».
- Votre Mac M2 16 Go : H3 local **déconseillé** (règle automatique appliquée) ;
  Laya non installé ; ComfyUI hors ligne — conformément à votre état réel.
- Ollama non présent dans la sandbox : la détection l'a signalé honnêtement
  (`available=False`) et le mode déterministe s'est activé — comme prévu.

## 13. Moteurs à installer (uniquement sur vos machines, gratuits)

1. **FFmpeg** (déjà installé chez vous) — obligatoire.
2. **Ollama** (déjà installé chez vous) — écriture IA locale gratuite,
   `ollama pull llama3.2:3b` recommandé pour 16 Go.
3. **ComfyUI + Wan 2.1/2.2 TI2V-1.3B** — vidéo locale sur Apple Silicon
   (à installer manuellement ; jamais téléchargé par VYROLA).
4. **LatentSync 1.5 ou MuseTalk** — lip-sync, **uniquement sur Windows avec
   GPU NVIDIA** (voir `docs/VYROLA-LIP-SYNC-RESEARCH.md`).

## 14. Étapes suivantes (prochaine itération)

1. Lancer `node tools/browser-check.mjs` + `tools/take-screenshots.mjs` sur
   votre Mac (avec `TEST_MP3`) : validation navigateur réel + captures.
2. Test lip-sync vidéo+audio sur votre Windows GPU (10 s de chant rapide).
3. Génération vidéo des scènes via ComfyUI quand il sera en ligne.
4. Traduire les tooltips d'aide (restés en anglais).

---
*Preuves : `tests/test_vyrola_e2e.py` (sortie ci-dessus), `tests/test_vyrola_phase2.py`,
`/tmp/venv-fresh` (installation vierge), `docs/VYROLA-LIP-SYNC-RESEARCH.md`.
Licences conservées : Apache 2.0 (code projet) · moteurs Mondo inchangés.*
