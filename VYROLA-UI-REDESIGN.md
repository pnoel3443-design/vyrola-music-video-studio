# VYROLA ULTIMATE — Refonte UI Premium Finale

- **Date** : 17 décembre 2026
- **Base** : commit `b399dd78b2f74347eb25390e4d8d9295cb155b3f` (MISSION FINALE Phases 1–12 terminée)
- **Référence visuelle officielle** : maquette fournie par l'utilisateur (`3402×1904` Retina, viewport applicatif `1692×878` CSS — *non utilisée comme image de fond* ; entièrement reproduite en vrais composants HTML/CSS/JS interactifs).
- **Branche** : `arena/339e66be-vyrola-music-video-studio` (`main` intact à `936e5a0da04205f8736eb259719f8a056da212d5`).

## 1. Principes & identité officielle

- **Nom officiel** : **`VYROLA ULTIMATE`** (orthographe stricte `V-Y-R-O-L-A` — 0 occurrence de `VYLORA` ou `VIROLA` ; coquille présente sur la maquette corrigée).
- **Sous-titre** : **`AI VIDEO STUDIO`**.
- **Signature** : **`POWERED BY NEXORA MAGIC AI ENGINE`**.
- **Tagline** : *« Décrivez. Générez. Regardez. Publiez. »*.
- **Modèle achat définitif (100 % local)** : suppression complète de tout compteur de crédits (`0 crédits` retiré), bloc `AL / Mon compte` fictif, abonnement obligatoire ou limite artificielle dans `#nx-app`.
- **Aucune donnée fictive** : suppression d'`APERÇU FICTIF`, de la photo coucher de soleil et des compteurs sociaux (`12.5K`, `256`, `1.2K`) présents sur la maquette.
- **Mondo Studio Pro (`#nx-studio`)** : conservé **strictement intact octet pour octet** (`132 453` caractères identiques à `HEAD`), accessible via le lien discret `Studio Pro`.
- **Schéma protégé (`mmv/protected_scheme.py`)** : `0` violation.

## 2. Architecture 3 zones & palette fidèle à la maquette

| Zone / Élément | Implémentation (`webapp/index.html`, `webapp/nexora.css`, `webapp/js/home.js`) |
|---|---|
| **Palette & surfaces** | Fond `#030303`, barre latérale `#070707`, barre haute `#050505`, cartes `#0c0c0c` avec halo radial rouge subtil `#191010` en haut à gauche, séparateurs fins `#171717`–`#1d1d1d`, champ prompt `#070911` (bordure cramoisie discrète), pilules `#131521`, segments actifs `#1b0e0e` / inactifs `#090b13`, accent rouge électrique `#cf3835` / `#e64746` / `#ff0033`, Liquid Glass subtil (`backdrop-filter`). |
| **Barre latérale gauche (pleine hauteur, `248px`, repliable)** | 9 entrées permanentes : `Accueil`, `Nouvelle création`, `Mes projets`, `Storyboards`, `Médias`, `Modèles et styles`, `Montage Timeline`, `Historique`, `Paramètres`. Élément actif avec fond `#120909`, bordure rouge fine et barre lumineuse à droite. Pied de colonne : `Aide et ressources`, état du `Système local`, `Licence définitive` (modale licences), accès `Studio Pro`, signature `POWERED BY NEXORA MAGIC AI ENGINE`. Tiroir coulissant sous `1180px`. |
| **Barre haute (`62px`, colonne droite)** | Bouton repli menu, fil d'Ariane `Studio › [Nom du projet cliquable/éditable]`, état réel de sauvegarde (`Nouveau projet` / `Non enregistré` / `Sauvegarde…` / `Projet sauvegardé` / `Sauvegarde impossible`), pilule système en **langage simple sans nom technique de moteur** (`Vérification…` / `Système prêt` / `Préparation en cours` / `Génération en cours` / `Action nécessaire` — n'affiche jamais `Système prêt` si FFmpeg manque ou si un mode/moteur IA requis n'est pas installé), sélecteur `FR/EN`, aide, notifications (historique réel de session), paramètres. |
| **Barre de progression 4 étapes** | `1 Votre idée` → `2 Storyboard` → `3 Validation` → `4 Création`. Retour arrière libre sans perte de travail. 4 boutons d'action principaux rouges proportionnés : `Générer mon storyboard`, `Valider mon storyboard`, `Créer ma vidéo`, `Exporter ma vidéo` (protection anti-double-lancement). |
| **Étape 1 — `Que voulez-vous créer ?`** | Mot `créer` en rouge, sous-titre exact *« Décrivez votre idée. VYROLA imagine votre storyboard et vous accompagne jusqu'à la vidéo finale. »*. Grande zone redimensionnable (`4000` car., compteur, copier-coller, import `.txt/.md/.srt`, images, vidéo, audio, dictée vocale) + bouton **`MAGIC PROMPT`** discret (préserve marques/slogans/termes en majuscules). 11 capsules `Idées populaires` (`TikTok`, `Reels`, `YouTube`, `Publicité`, `Produit`, `Story`, `Clip musical`, `Recette de cuisine`, `Court-métrage`, `Documentaire`, `Vidéo humour`) + chargement démo `SITEVORYX`. Empilement horizontal : `Durée` (`5/10/15/30/60s` + perso `5–3600s`), `Format` (`9:16`, `16:9`, `1:1`, `4:5`), `Style` (menu déroulant 9 styles + miniatures + champ personnalisé), `Qualité` (`Automatique — recommandé`, `Express`, `Turbo`, `Premium`, `Cinéma` avec explication simple), `Résolution` (`480p`, `720p`, `1080p`, `4K` avec distinction claire résolution native IA vs export redimensionné), `Son & texte` (narration, sous-titres, musique). |
| **Options avancées (repliées par défaut)** | `<details id="nx-expert-panel">` : *« Options avancées — VYROLA choisit les meilleurs paramètres pour vous. »*. Regroupe moteur IA, modèle, seed, FPS, steps, qualité interne, encodeur texte (cache UMT5), décodage VAE, interpolation, quantification, gestion mémoire, marques protégées, paramètres JSON spécifiques au moteur, et raccourcis (`Image IA locale`, `Chaîne hybride`, `Pré-encoder UMT5`, `Profil de performance`, `Assistant d'installation`). |
| **Grand aperçu smartphone (colonne droite)** | Priorité visuelle permanente. Châssis sombre réaliste avec lueur discrète, adaptation automatique `9:16`, `16:9`, `1:1`, `4:5` sans déformation ni recadrage arbitraire (`object-fit: contain` par défaut). Menu `•••` : mode d'ajustement (`Adapter` / `Recadrer` / `Remplir`) et zones de sécurité optionnelles (`Aucune` / `TikTok` / `Reels` / `Shorts`, masquées par défaut et explicitement étiquetées *« Simulation · Zones … »*). État vide honnête : *« Votre création apparaîtra ici. »*. Lecteur vidéo complet : Lecture/Pause, Stop, barre de progression cliquable et navigable au clavier (`←`/`→`), temps courant/total, muet, volume, plein écran, sélecteur de scènes (`S1`, `S2`, …, `Montage final`). |
| **Étape 2 — Storyboard** | Cartes complètes **sans aucune troncature** (`.slice(0, 120)` définitivement absent), vignette réelle, durée éditable, état, bouton `Aperçu` synchronisé avec le smartphone, `Modifier`, `Durée`, réordre `↑`/`↓`, `Régénérer`, `Dupliquer`, `Verrouiller`, `Image IA`, `Supprimer` avec confirmation, `Vérifier marques`, annuler/rétablir, synchronisation `Montage Timeline`. |
| **Étape 3 — Validation** | Résumé visuel (format, durée, style, qualité), découpage complet des scènes, état réel du matériel local (`/api/vyrola/hardware`), répartition hybride IA vs caméra, estimation basée uniquement sur les mesures réelles (`/api/vyrola/performance/profile`, sinon *« Non mesuré sur cette machine »*), attestation des droits. |
| **Étape 4 — Création & Export** | Suivi temps réel (scènes terminées/total, chrono écoulé réel, barre indéterminée animée pendant un traitement sans pourcentage inventé, ETA réelle ou *« non mesuré »*, pastilles `Scénario / Storyboard / Scènes vidéo / Narration / Sous-titres / Montage final`), pause/annuler/reprendre/relancer par scène, lecture immédiate de chaque scène terminée. Panneau **Export professionnel** directement accessible : multi-formats `9:16 / 16:9 / 1:1 / 4:5`, ajustement, qualité export, choix de dossier local (`showDirectoryPicker` si supporté par le navigateur), **vérification réelle du fichier sur disque et lecture `Range: bytes=0-0` (HTTP 206/200) avant d'annoncer prêt**, téléchargement `.srt`, miniature `.png`, narration & musique séparées si disponibles, description & hashtags prêts à copier. |
| **Responsive** | Paliers `1380px`, `1180px`, `900px` et `1920px+` (du MacBook Air 13" au 4K) + `@media (prefers-reduced-motion: reduce)`. |

## 3. Corrections chirurgicales de connexion UI ↔ Backend

Uniquement les bugs empêchant la nouvelle UI de dialoguer avec les routes existantes (aucun moteur IA ni algorithme réécrit) :

1. **`mmv/vyrola/prompt_optimizer.py:160`** : `extract_protected_terms` référençait des variables inexistantes `subject`/`action`, provoquant silencieusement un `NameError` attrapé par `except Exception` qui désactivait la protection des noms de marque sous Ollama. Corrigé en `raw`.
2. **`mmv/vyrola/scenario.py` & `webapp/vyrola_routes.py`** : ajout du paramètre optionnel `duration: float | None = None` (`0.5–30.0 s`) sur `edit_scene()` et `SceneEditBody` avec recalcul automatique des horodatages et de `duration_seconds`.
3. **`webapp/vyrola_routes.py` (`montage_assemble`)** : copie du fichier `.srt` généré dans `vyrola/exports/{pid}-subtitles.srt` et retour de `subtitles_file` et `subtitles_url` pour un téléchargement direct depuis l'étape 4.
4. **`webapp/js/home.js`** :
   - Correction des payloads `move` (`{ scenario_id, index, offset }` au lieu de `from_index`/`to_index`), `duplicate` et `delete` (ajout de `offset: 0`) attendus par `SceneMoveBody` (évitait des erreurs HTTP 422).
   - Correction de `add` (`{ scenario_id, index }`) attendu par `SceneRegenBody`.
   - Correction de `/api/vyrola/export` : envoi de `quality` au lieu de `resolution`.
   - Vérification de lisibilité d'export via `GET` + `Range: bytes=0-0` (HTTP `206`/`200`) au lieu de `HEAD` (qui aurait renvoyé HTTP `405` sur un endpoint `@app.get` FastAPI).

## 4. Limite visuelle à connaître

- **Aucun navigateur réel** (`chromium`, `google-chrome`, `playwright`) n'est installé dans le sandbox Arena, et le téléchargement hors allowlist est bloqué. **Aucune capture d'écran n'a donc été fabriquée.**
- L'inspection visuelle finale au pixel (MacBook Air 13", écran standard, 4K) doit être effectuée localement après lancement de l'application (`./start.sh`).
