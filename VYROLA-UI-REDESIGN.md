# VYROLA ULTIMATE — Refonte UI officielle (Phase 7)

- **Date** : 17 décembre 2026
- **Référence utilisée** : **Spécification textuelle de la section 11** de MISSION FINALE (aucune nouvelle image de maquette n'a été jointe au message ; seule l'ancienne maquette Phase 5 `docs/design/vyrola-mockup-phase5.png` — contenant la femme au casque à retirer — était présente dans le dépôt).

## 1. Changements appliqués

| Élément | Avant (`379e58e`) | Après (Phase 7) |
|---|---|---|
| Visuel femme au casque (`hero-studio.webp`) | Affiché en arrière-plan invasif à gauche (`.nx-hero-art`) | **Retiré** de l'interface active (remplacé par un halo radial obsidienne/rouge subtil `.nx-stage-glow` ; fichier conservé sur disque uniquement pour compatibilité de route). |
| Identité visuelle | `VYROLA` · `NEXORA MAGIC ENGINE` | `VYROLA ULTIMATE` · taglines *« Décrivez. Générez. Regardez. Publiez. »* & *« LA PUISSANCE DE L'IA. LA SIMPLICITÉ D'UN CLIC. »* · signature **`NEXORA AI ENGINE`**. Palette rouge électrique `#FF0033`, noir profond `#0a0507`, Liquid Glass (`backdrop-filter`), reflets métalliques. |
| Barre haute | 5 onglets | **7 onglets** : `Accueil`, `Créer`, `Projets`, `Bibliothèque`, `Modèles`, `Outils IA`, `Paramètres` + pilule moteurs + bouton **Assistant d'installation (🪄)** + langue + plein écran. |
| Barre latérale | Catégories + Studio Pro | `Générateur IA` (`MAGIC CREATE`), `Montage Timeline`, `Scénario et Script`, `Voix et Narration`, `Musique et Sons`, `Images et Plans`, `Effets et Transitions`, `Formats et Export`, `Modèles Premium` + accès `Studio Pro (Mondo)`. |
| Espace central | Décalé à droite (`margin-left: clamp(...)`) | Centré (`max-width: 940px; margin: 0 auto`), responsive macOS/Windows. |
| Modes de création | Menu déroulant seul | **5 cartes visuelles** (`AUTO` recommandé par défaut, `MAGIC EXPRESS`, `MAGIC TURBO`, `MAGIC PREMIUM`, `MAGIC CINEMA`) synchronisées avec `#nx-mode`. |
| Options techniques | Moteur IA / résolution / qualité exposés directement | Repliées par défaut dans `<details class="nx-expert">` (*Options avancées / Expert*). Mode `AUTO` actif par défaut. |
| Aperçu (colonne droite) | 16:9 fixe + miniature cuisine par défaut | **Aperçu adaptatif** (`data-aspect="9:16|16:9|4:5|1:1"`), **cadre smartphone** (encoche + bordure métallique) en `9:16`, fond neutre `VYROLA ULTIMATE`, `object-fit: contain` (aucun recadrage abusif), badge réel (`VIDÉO IA` vs `CAMÉRA — PAS IA`), **sélecteur de scène** (`S1`, `S2`, …, `Final`). |
| Storyboard & rendu | Descriptions tronquées (`.slice(0, 120)`), pas de réordre/suppression | Descriptions **complètes non tronquées**, réordre `↑`/`↓`, durée éditable, ajout scène, suppression **avec confirmation**, verrouillage, régénération, bouton **🎨 Image IA locale**, bouton **✓ Vérifier marques**, et **Magic Live Preview** (lecture de chaque scène dès qu'elle est prête + chrono écoulé réel + ETA réelle ou *« non mesuré »*). |
| Panneau Export | Absent (bouton montage uniquement) | Onglet/étape **4 — Export** dédié (`TikTok/Reels/Shorts 9:16`, `YouTube 16:9`, `Instagram Feed 4:5`, `Instagram/LinkedIn 1:1`, attestation droits, export multi-formats sans déformation). |

## 2. Niveau de preuve visuel
- **Contrats DOM / CSS / JS** : **réellement testés** (`test_vyrola_phase5.py`, `test_vyrola_mission_finale.py`, `node --check webapp/js/home.js`).
- **Captures navigateur réel (Chromium / Safari / Edge)** : **non exécutées dans le sandbox Arena** (aucun binaire Chromium/Playwright installé et CDN Playwright bloqué par l'allowlist réseau). À vérifier visuellement sur macOS et Windows lors de la validation locale (ou comparer avec votre image de maquette officielle si vous la fournissez ultérieurement).
