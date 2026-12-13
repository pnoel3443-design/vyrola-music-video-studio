# VYROLA — Audit des licences commerciales (Phase 5, décembre 2026)

Objet : vérifier la compatibilité de chaque composant avec la vente de
VYROLA (objectif 49,99 € TTC, achat définitif) et de VIDEOLOOP AI ULTIMATE
(99,99 € TTC). **Aucun texte ci-dessous ne remplace l'avis d'un juriste** —
les points ⚠️ sont à faire valider avant mise en vente.

## 1. Synthèse

| Composant | Licence code | Licence poids/modèles | Redistribution par VYROLA | Usage commercial | Verdict |
|---|---|---|---|---|---|
| Code VYROLA / NEXORA | Apache 2.0 (projet) | — | ✅ | ✅ | ✅ |
| **Phosphene** (app Mac) | **MIT** | — | ❌ (l'utilisateur l'installe) | ✅ | ✅ intégrable (divulgation « uses Phosphene » respectée) |
| **LTX 2.5** (poids) | — | **LTX-2.x Community Licence** (11 août 2026) | ❌ (installé par Phosphene, 27,5 Go) | ✅ **sous conditions** | ⚠️ **voir §2 — non-concurrence + seuil 10 M$** |
| LTX-Video 2B 0.9.8 (futur FAST) | Apache 2.0 | OpenRail-M / LTXV Open Weights | ❌ | ✅ < 10 M$ CA | ✅ candidat documenté |
| **WanGP** (Windows) | WanGP Community License 2.0 | selon modèles | ❌ | ✅ sorties vendables avec crédit | ✅ sous réserve de la clause « pas de rebranding » et de la **divulgation UI+docs** |
| **Ollama** | MIT | selon modèles (llama3.2, qwen2.5vl) | ❌ | ✅ | ✅ |
| **ComfyUI** | **GPL-3.0** | selon modèles | ❌ appel API uniquement | ✅ | ✅ si VYROLA ne fait qu'appeler l'API locale (pas de copie de code GPL) |
| **FFmpeg** (imageio-ffmpeg n9.0.2) | LGPL/GPL (build statique avec libx264 GPL) | — | ⚠️ binaire fourni par imageio-ffmpeg | ✅ | ⚠️ build GPL : la distribution du binaire implique l'offre de source correspondante — à vérifier avec la façon dont nous embarquons `imageio-ffmpeg` |
| Piper (TTS, futur) | MIT | modèles MIT | possible | ✅ | ✅ |
| macOS `say` (TTS) | intégré macOS | voix Apple | ❌ | ✅ usage sur macOS | ✅ (pas de redistribution des voix) |
| whisper.cpp / faster-whisper (transcription) | MIT | MIT | ❌ | ✅ | ✅ |
| MiniMax H3 (option Phosphene) | — | Community excluant **UE**, R.-U., Corée du Sud, É.-U. | ❌ | ❌ en France | ❌ **interdit pour un utilisateur français** — jamais proposé par défaut |
| YuE2 (musique, Phosphene) | — | CC BY-NC 4.0 | ❌ | ❌ commercial | ❌ usage commercial interdit |
| Wav2Lip (phase 2) | — | non-commercial | ❌ | ❌ | ❌ écarté définitivement |
| **Assets graphiques** (Phase 5) | générés pour le projet | — | ✅ | ✅ | ✅ |
| Polices | pile système (Segoe UI / SF Pro / system-ui) | licences système | ❌ aucune police tierce embarquée | ✅ | ✅ |

## 2. ⚠️ POINTS BLOQUANTS À SIGNALER AVANT COMMERCIALISATION

1. **LTX-2.x Community Licence — clause de non-concurrence (Attachment A
   item 20)** : utiliser LTX-2.x dans un produit/service « qui concurrence,
   remplace ou substitue » l'offre commerciale de Lightricks (notamment
   **LTX Studio**) exige une licence commerciale séparée. VYROLA étant un
   générateur de vidéos IA, **un juriste doit valider** que l'intégration via
   Phosphene (moteur tiers, poids non redistribués, exécution locale chez
   l'utilisateur) reste dans les clous, ou il faudra négocier / basculer la
   référence Mac sur un autre modèle.
2. **LTX-2.x — seuil de 10 M$ de chiffre d'affaire annuel** : au-delà,
   licence commerciale payante obligatoire (idem LTXV Open Weights). En
   deçà, l'usage est autorisé sous la Community Licence, sous réserve de
   l'Attachment A (usages interdits + AUP des sorties).
3. **FFmpeg build statique GPL** : documenter l'offre de source
   (corresponding source) de la chaîne imageio-ffmpeg dans la livraison
   commerciale, ou privilégier un build LGPL sans x264.
4. **WanGP** : un produit commercial intégrant WanGP ne peut ni le revendre
   ni l'embarquer en marque blanche ; la mention « utilise WanGP » doit
   rester visible dans l'UI et la documentation (déjà fait).
5. **MiniMax H3** : exclu pour l'Union européenne — interface et registre de
   modèles affichent l'avertissement, aucun défaut vers H3.

## 3. Obligations d'attribution à conserver dans les livrables

- « Phosphene (MIT, mrbizarro) — rendu vidéo sur Mac lorsque installé. »
- « WanGP (DeepBeepMeep) — rendu vidéo sur Windows lorsque installé. »
- « Modèles LTX : Lightricks, LTX-2.x Community Licence / LTXV Open Weights. »
- FFmpeg et ses notices LGPL/GPL ; Ollama (MIT) ; Piper (MIT) si installé.

## 4. Règles commerciales respectées par la présente phase

- ✅ Achat définitif visé : aucun abonnement, aucun crédit, aucun frais par
  export introduit dans le code.
- ✅ Aucune API payante, aucun serveur IA à notre charge : tout est local.
- ✅ Aucun téléchargement automatique de modèles ; confirmation explicite.
- ✅ Aucun achat, paiement ou clé d'API nulle part dans le dépôt.

*Versions examinées : Phosphene docs API 5.2.x (déc. 2026) ; LTX-2.x
Community License 11 août 2026 (github.com/Lightricks/LTX-2/LICENSE.md) ;
LTX-Video v0.9.8 (github.com/Lightricks/LTX-Video, Apache 2.0 code) ;
WanGP Community License 2.0 ; ComfyUI GPL-3.0 ; Ollama MIT ; Piper MIT ;
imageio-ffmpeg 0.6.x (binaire FFmpeg n9.0.2).*
