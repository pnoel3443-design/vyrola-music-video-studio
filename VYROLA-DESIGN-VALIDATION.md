# VYROLA — DESIGN VALIDATION (Phase 5 — Ultra Premium rouge & noir)

**Maquette officielle conservée** : [`docs/design/vyrola-mockup-phase5.png`](docs/design/vyrola-mockup-phase5.png)
(référence permanente — l'image fournie le 2026-12-13, copiée telle quelle dans le dépôt).

## 1. Identité visuelle implémentée

| Exigence maquette | Implémenté | Où |
|---|---|---|
| Rouge YouTube incandescent #FF0033 | ✅ | `webapp/nexora.css` (`--nx-red`), boutons, pilules, halos |
| Noir obsidienne profond, dégradés rouges/noirs | ✅ | fond radial volumétrique + cartes Liquid Glass |
| Reflets chromés / métal (titre, bouton) | ✅ | dégradés `nx-title`, `nx-create` (ombre + inset métallique) |
| Halos lumineux, bordures néon | ✅ | `--nx-glow`, bordures `rgba(255,45,85,.28)` |
| Typographie puissante | ✅ | titres 800-900, letter-spacing, capitales |
| Microanimations, survols premium | ✅ | `translateY`, glows, transitions 0.16s + `prefers-reduced-motion` |
| Identité VYROLA rouge/noir (VIDEOLOOP reste bleu) | ✅ | thème isolé dans `nexora.css`, aucun impact sur les autres produits |
| Ne pas revenir à l'ancienne interface bleue | ✅ | variables bleues **remappées** en rouge partout (Studio Pro inclus) |

## 2. Éléments reproduits (structure de la maquette)

- **Barre supérieure** : logo VYROLA + « AI CONTENT CREATION STUDIO » ·
  Accueil / Projets / Bibliothèque / Modèles / Outils IA · pilule
  « Moteurs IA » (statut **réel**, jamais vert factice) · réglages ·
  commandes de fenêtre (cf. §4).
- **Menu latéral** : MAGIC CREATE (actif), Studio Pro, Clips Musicaux,
  Recettes Cuisine, Publicités, Courts-Métrages, Documentaires, Vidéos
  Humour, Mes Modèles, carte NEXORA MAGIC ENGINE. Chaque entrée ouvre une
  vraie fonctionnalité ou un panneau réel.
- **Illustration cinématographique** : créatrice avec casque audio rouge,
  clap, pellicule, bobine, reflets rouges — **asset recréé**
  (`assets/vyrola/hero-studio.webp`, 90 Ko) et masqué en dégradé pour
  l'intégration au fond (voir §5 pour les limites).
- **Zone centrale** : titre VYROLA métallique, slogan « Votre imagination
  devient une vidéo réelle. », parcours 3 étapes (CRÉATION → STORYBOARD →
  VIDÉO, navigation sans perte de projet), grande zone de saisie
  (1000 caractères, compteur, dictée 🎙, idées ✨), suggestions (Recette de
  crêpes, Clip musical, Bande-annonce, Documentaire), **6 catégories
  illustrées** (vraies miniatures WebP, jamais des emojis), paramètres
  (Durée · Format · Moteur IA · Narration + Résolution · Qualité · Musique ·
  Sous-titres), spectaculaire bouton MAGIC CREATE (halo circulaire, symbole
  lecture, animation de survol, état `busy` pendant les traitements réels).
- **Colonne droite** : lecteur vidéo (badge résolution **réelle** affichée
  depuis le fichier — jamais « 4K » affiché sans vidéo 4K), panneau
  NEXORA MAGIC ENGINE (illustration processeur + 5 statuts réels :
  Ollama, ComfyUI, Phosphene/LTX, Voix IA, FFmpeg), Projets récents
  (projets réels de l'API).
- **Barre inférieure** : Scénario IA · Images IA · Vidéos IA · Voix IA ·
  Musique IA · Sous-titres · Montage Auto (accès réels ou renvoi clair vers
  Studio Pro).

## 3. Catégories avancées

Tutoriels, présentations de produits, vidéos éducatives, histoires, animation,
réseaux sociaux, bandes-annonces, création libre : disponibles dans le sélecteur
de type de création de Magic Create / Studio Pro (type « personnalisé » + libellés
du menu latéral). Les 6 catégories principales portent de vraies miniatures.

## 4. ⚠️ Honnêteté obligatoire — validation visuelle

**Aucun navigateur n'est disponible dans l'environnement Arena** (ni Chromium,
ni Firefox, ni Playwright — vérifié le 2026-12-13). En conséquence :

- ❌ **La comparaison visuelle pixel-perfect avec la maquette n'a PAS été
  effectuée ici** — elle reste à réaliser sur votre Mac/Windows.
- ✅ Ce qui a été réellement vérifié dans Arena : contrats DOM (tous les
  éléments de la maquette présents et fonctionnels), palette CSS officielle,
  assets servis, responsive (media queries 1500/1280/1180 px), absence de
  JavaScript invalide, tests de non-régression.
- 🖥️ **Procédure de validation visuelle (2 minutes sur votre machine)** :
  1. `bash start.sh` (ou double-clic `Vyrola Studio.command`) → http://127.0.0.1:8091
  2. `npm i -D playwright && npx playwright install chromium`
  3. `node tools/design-shots.mjs` → captures **réelles** en 1920×1080,
     1440×900, 1280×720 + contrôle automatique des débordements et de la
     présence des zones (barre, sidebar, colonne droite, bouton).
  4. Comparer avec `docs/design/vyrola-mockup-phase5.png` ; tout écart
     important constaté doit être signalé pour correction.
- Commandes de fenêtre (─ □ ✕) : la maquette les montre ; dans le navigateur
  elles sont **clairement titrées « disponibles dans l'application de
  bureau »** (aucune fausse fonction).

## 5. Assets — ce qui est propre, ce qui est approché

| Asset | Chemin | Méthode | Fidélité |
|---|---|---|---|
| Maquette officielle | `docs/design/vyrola-mockup-phase5.png` | fournie, conservée intacte | référence |
| Logo VYROLA | SVG inline (`nx-logo-badge`) | recréé (triangle lecture) | fidèle |
| Hero (personnage, casque, clap, pellicule, bobine) | `assets/vyrola/hero-studio.webp` | **illustration générée originale** (pas d'extraction de la maquette — pas de copie d'œuvre) | proche (même composition), **pas pixel-identique au personnage de la maquette** |
| Processeur NEXORA | `assets/vyrola/nexora-chip.webp` | généré | fidèle à l'esprit |
| 6 miniatures catégories | `assets/vyrola/cat-*.webp` | générées (pancakes, concert, parfum, humour, caméra, lion) | fidèles à l'esprit |
| Effets lumineux | CSS pur (radiaux, glows, insets) | natif | ✅ pas de bibliothèque 3D |
| Polices | pile système (Segoe UI / SF Pro) | aucune police tierce | ✅ licence propre |

Tous les assets sont en **WebP** (340 Ko au total), le tout sans dépendance
graphique externe. Le personnage exact de la maquette n'est pas reproductible
licenciement/techniquement — signalé ici comme demandé.

## 6. Performance d'interface

- 340 Ko d'images, 0 bibliothèque JS tierce, 0 moteur 3D.
- Animations limitées aux propriétés GPU (`transform`, `opacity`),
  désactivées si `prefers-reduced-motion`.
- Chargement des assets uniquement sur la page d'accueil ; le Studio Pro
  garde son chargement différé (`ensureLazy` existant).
- Responsive : 3 colonnes ≥ 1180 px, empilement en dessous.
