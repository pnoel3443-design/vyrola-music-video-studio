# VYROLA ULTIMATE — Final Ultra Premium Visual Design

- **Date** : 17 décembre 2026
- **Base** : commit `a1aa85b466ebca3d03b063db05b9b853f9bc4ca0` (UI Redesign v1 sur `arena/339e66be-vyrola-music-video-studio`)
- **Références visuelles officielles** : maquette `image-2.png` (`1670×941`) et planche nuancier/icônes `image-3.png` (`1592×342`), remplaçant intégralement l'ancienne référence `image-1.png`. *La maquette n'est jamais utilisée comme image de fond* : l'ensemble de l'interface est construit en vrais composants HTML/CSS/SVG/JS interactifs.
- **Branche** : `arena/339e66be-vyrola-music-video-studio` (`main` intact à `936e5a0da04205f8736eb259719f8a056da212d5`).
- **Périmètre strict** : finition visuelle ultra-premium et aperçu multi-appareils uniquement (`webapp/nexora.css`, `webapp/index.html`, `webapp/js/home.js`, `assets/vyrola/*`, `tests/test_vyrola_ui_redesign.py`, rapports). **Aucun moteur IA, aucun modèle, aucune route backend ni optimisation de performance modifié.**

## 1. Identité officielle & palette lumineuse (§4–§5)

- **Logo vectoriel SVG** : `V` biseauté rouge électrique lumineux, **`VYROLA`** (orthographe stricte, 0 occurrence `VYLORA`/`VIROLA`), badge pillule **`ULTIMATE`** lumineux, sous-titre **`AI VIDEO STUDIO`**. Également fourni en fichier autonome `assets/vyrola/logo-vyrola.svg` (`2 701 o`, `viewBox="0 0 260 68"`).
- **Signature bas de colonne** : symbole infini `∞` lumineux + **`POWERED BY NEXORA MAGIC AI ENGINE`**.
- **Palette conservée dans son intensité** (sans retour au monochrome quasi noir) :
  - Rouge électrique dominant `#FF003C`, rouge lumineux `#FF1744`, rouge intense `#FF0000` (et alias compatibilité `#ff0033` pour `test_vyrola_phase5.py`)
  - Violet électrique `#A855F7`, violet néon `#BF00FF`
  - Bleu électrique `#2979FF`, cyan lumineux `#00D9FF`
  - Vert lumineux `#00E5A0` (**uniquement** pour les états réellement opérationnels / terminés)
  - Or lumineux `#FFD700` (accents premium : `Studio Pro`, `Idées populaires`, `SITEVORYX`)
  - Fonds profonds dégradés noir `#05050B` / bleu nuit `#080F24` / obsidienne `#15151F`, blanc pur `#FFFFFF`
- **Surfaces Liquid Glass & effets légers** : cartes translucides avec bordures néon dégradées `::before` (`mask-composite: exclude` + bordure de secours), rubans lumineux SVG statiques et pellicule cinématographique diagonale en arrière-plan (aucune vidéo de fond, aucun moteur 3D, aucune animation permanente lourde). Respect de `@media (prefers-reduced-motion: reduce)`.
- **Modèle achat définitif (100 % local)** : aucun compteur de crédits, aucun abonnement obligatoire, aucun compte fictif, aucun lien CDN externe.

## 2. Architecture & composants (§6–§18)

| Zone | Implémentation (`webapp/index.html`, `webapp/nexora.css`, `webapp/js/home.js`) |
|---|---|
| **Barre latérale gauche (13 entrées conservées)** | 9 entrées principales (`Accueil`, `Nouvelle création`, `Mes projets`, `Storyboards`, `Médias`, `Modèles et styles`, `Montage Timeline`, `Historique`, `Paramètres`) + `Aide et ressources` + carte Liquid Glass (`Système local`, `Licence définitive`, `Studio Pro` couronne dorée). Icônes lumineuses colorées, élément actif en dégradé rouge à halo maîtrisé, rubans néon haut/bas, tiroir mobile sous `1180px`. |
| **Barre haute (honnête)** | Fil d'Ariane `Studio › [Nom éditable]`, état réel de sauvegarde (`Nouveau projet` → `Projet sauvegardé (HH:MM)` **uniquement** après sauvegarde réelle HTTP 200 ou lecture d'`updated_at`), pilule système démarrant sur `Vérification…` (vert `#00E5A0` `Système prêt` **uniquement** quand les composants requis sont détectés par `/api/vyrola/engines`), sélecteur `FR ▾` / `EN ▾`, aide, cloche notifications à badge numérique masqué à `0`, paramètres. Aucun faux bouton de fenêtre OS (`— □ ×`). |
| **Stepper 4 étapes** | `1 Votre idée` → `2 Storyboard` → `3 Validation` → `4 Création` avec connecteurs lumineux dégradés ; rouge actif, bleu/violet à venir, navigation libre vers les étapes déjà débloquées. |
| **Panneau de création** | Titre **`Que voulez-vous créer ?`** (`créer ?` rouge électrique), zone prompt bleu nuit à bordure rouge lumineuse, compteur `0 / 4000`, bouton d'agrandissement `#nx-prompt-expand`, imports `Texte`, `Images`, `Vidéo`, `Audio`, `Dictée`, bouton **`MAGIC PROMPT`** en dégradé violet électrique. **`Idées populaires`** : **toutes les 11 catégories conservées** avec icônes colorées (`TikTok`, `Reels`, `YouTube`, `Publicité`, `Produit`, `Story`, `Clip musical`, `Recette de cuisine`, `Court-métrage`, `Documentaire`, `Vidéo humour`) + bouton **`Charger l'exemple SITEVORYX`**. |
| **Paramètres & options avancées** | Icônes colorées sur chaque ligne : `Durée` (`5/10/15/30/60s` + `Perso` `5–3600s`), `Format` (`9:16`, `16:9`, `1:1`, `4:5`), `Style` (9 styles avec vignettes + perso), `Qualité` (`Automatique`, `Express`, `Turbo`, `Premium`, `Cinéma`), `Résolution` (`480p`, `HD 720p`, `Full HD 1080p`, `4K` — libellé français propre + distinction explicite génération native IA vs export redimensionné), `Son & texte`. **`Options avancées`** (`#nx-expert-panel`) repliées par défaut. CTA principal centré arrondi rouge électrique lumineux avec protection anti-double-lancement. |
| **Aperçu multi-appareils (`APERÇU MULTI-APPAREILS`)** | 4 sélecteurs visibles aux icônes colorées : **`Smartphone 9:16`** (cyan, encoche subtile), **`Tablette 4:5`** (violet), **`Ordinateur 16:9`** (bleu, moniteur + pied), **`Carré 1:1`** (rouge). Changement immédiat sans régénération et **sans jamais modifier silencieusement le format d'export du projet** (`syncFormat: false`). Quand l'appareil diffère du format d'export, une pastille discrète `#nx-export-mismatch` affiche `Export : X · Aperçu : Y`. Modes d'ajustement (`Adapter` `object-fit: contain` / `Recadrer` / `Remplir`) et zones de sécurité simulées masquées par défaut. |
| **Illustration d'accueil & bande de vignettes** | Illustration 3D cinéma intemporelle locale (`preview-welcome.webp`, clap/bobine/pellicule, 0 élément festif ou saisonnier) avec mention **`Votre création apparaîtra ici.`** et badge `ILLUSTRATION D'ACCUEIL`. Bande inférieure : avant création, 5 vignettes d'inspiration clairement étiquetées **`Exemples d'inspiration · Non générés`** (aucune fausse `S1..S5` ni durée `0:03`) + tuile `+ Importer` ; dès qu'un storyboard existe, remplacement automatique par les vraies scènes (`S1 · Ns`, bordure verte une fois rendue, tuile `Final`, `+ Ajouter`). |
| **Lecteur vidéo & Magic Live Preview** | Barre de transport `#nx-transport` **masquée tant qu'aucune vraie vidéo n'est chargée** (`hidden`). Une fois une vidéo chargée : lecture/pause, stop, barre rouge électrique cliquable/clavier, temps réel courant/total, muet, volume, plein écran. Étape 4 : pastilles colorées (`is-ai` violet, `is-active` bleu, `done` vert, `is-error` rouge), cartes scènes `.is-running`/`.is-done`/`.is-failed`, chrono réel, ETA uniquement si mesurée. |
| **Studio Pro & compatibilité** | `#nx-studio` conservé **strictement identique octet pour octet** (`132 453` caractères). `.nx-app` isolé face aux règles globales de `style.css` et `vyrola.css`. |

## 3. Nouveaux assets locaux (`assets/vyrola/`, `318 667 o` au total)

Inclus dans le packaging via `MANIFEST.in` (`recursive-include assets/vyrola *.webp *.png *.svg`) et servis sur `GET /assets/vyrola/{filename}` (`webapp/vyrola_routes.py:1558`). **Aucun modèle IA supplémentaire téléchargé.**

| Fichier | Format / Dimensions | Taille | Origine & note licence |
|---|---|---|---|
| `assets/vyrola/logo-vyrola.svg` | SVG (`260×68`) | `2 701 o` | Vectoriel original écrit à la main |
| `assets/vyrola/preview-welcome.webp` | WebP (`720×1280`) | `68 350 o` | Généré via `generate_image` (illustration cinéma intemporelle) — *vérifier les conditions d'usage commercial Arena avant distribution commerciale* |
| `assets/vyrola/preview-welcome-thumb.webp` | WebP (`360×240`) | `17 588 o` | Recadrage local (`Pillow`) de `preview-welcome` |
| `assets/vyrola/insp-nature.webp` | WebP (`768×432`) | `82 480 o` | Généré via `generate_image` — *à vérifier selon les CGU commerciales* |
| `assets/vyrola/insp-city.webp` | WebP (`768×432`) | `58 880 o` | Généré via `generate_image` — *à vérifier selon les CGU commerciales* |
| `assets/vyrola/insp-coast.webp` | WebP (`768×432`) | `52 266 o` | Généré via `generate_image` — *à vérifier selon les CGU commerciales* |
| `assets/vyrola/insp-travel.webp` | WebP (`768×432`) | `36 402 o` | Généré via `generate_image` — *à vérifier selon les CGU commerciales* |

*(Les 8 fichiers `.webp` d'origine dont `hero-studio.webp` restent servis en HTTP 200 pour compatibilité avec `tests/test_vyrola_phase5.py`, sans être affichés dans l'interface active.)*

## 4. Limite visuelle à connaître

- **Aucun navigateur réel** (`chromium`, `chrome`, `firefox`, `playwright`, `wkhtml*`) n'est installé dans le sandbox, et aucun téléchargement de binaire navigateur n'est autorisé. **L'interface n'a donc pas été ouverte ni comparée pixel-par-pixel dans un vrai navigateur** ; aucune capture d'écran n'a été fabriquée.
