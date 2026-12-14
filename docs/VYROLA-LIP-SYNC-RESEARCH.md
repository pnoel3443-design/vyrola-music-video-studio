# VYROLA — Magic Lip Sync : état de la recherche (12 décembre 2026)

> **Règle absolue du projet** : aucun moteur de lip-sync n'est annoncé
> « opérationnel » sans **un vrai test vidéo avec audio** sur le matériel
> cible. Ce document distingue soigneusement :
>
> - l'**animation de portrait** (un visage qui bouge à partir d'une vidéo
>   pilote ou d'un audio — ce n'est **pas** du lip-sync),
> - le **vrai lip-sync** (les lèvres suivent précisément l'audio chanté,
>   sans jamais modifier l'audio).

Sources consultées le 2 décembre 2026 (comparatifs publics de licences,
tailles de modèles et mesures VRAM) et fiche LatentSync de l'Open Source AI
Map. Les licences évoluent : **revérifier chaque `LICENSE` avant tout usage**.

---

## 1. Panorama honnête des moteurs (code + poids)

| Moteur | Type réel | Licence code | Licence poids | VRAM mesurée | macOS Apple Silicon | Windows | Chant (paroles rapides) | Identité |
|---|---|---|---|---|---|---|---|---|
| **LatentSync 1.5** (ByteDance) | **vrai lip-sync** vidéo+audio | Apache 2.0 | OpenRAIL++ (commercial avec restrictions) | ~8 GB (NVIDIA) | ❌ non officiel | ⚙️ théorique (GPU NVIDIA requis) | ⚠️ non vérifié (entraîné sur de la parole) | bonne (région bouche 512px) |
| **LatentSync 1.6** | **vrai lip-sync** | Apache 2.0 | OpenRAIL++ | ~18 GB | ❌ | ⚙️ théorique | ⚠️ non vérifié | très bonne (512×512) |
| **MuseTalk 1.5** (Tencent) | **vrai lip-sync** (inpainting latent) | MIT | poids utilisables y compris commercial | 4–8 GB (fp16) | ❌ non officiel | ⚙️ théorique (GPU NVIDIA) | ⚠️ non vérifié (anglais/chinois/japonais parlés) | correcte à 256×256 (cap de résolution) |
| **Wav2Lip** | **vrai lip-sync** | **non commercial** | **non commercial** (LRS2) | 2–11 GB | ❌ | ⚙️ | — | faible (visage 96×96) |
| **SadTalker** | portrait+audio → talking head (3DMM) | Apache 2.0 (hors tiers) | ⚠️ bundle HF inclut un checkpoint Wav2Lip non commercial | 3,2–8,5 GB | forks communautaires lents (CPU/MPS non vérifiés) | ⚙️ | ⚠️ | moyenne ; naturel vidéo inférieur ; **plus maintenu depuis 2023** |
| **LivePortrait** | **animation de portrait** (pilote = vidéo, **pas d'audio**) | MIT | ⚠️ modèles InsightFace **non commerciaux** | ~4,5 GB | forks MPS existants (non vérifiés) | ⚙️ | **n'est PAS du lip-sync** | excellente pour le mouvement |
| Hallo2 / EchoMimicV3 / Ditto / InfiniteTalk | audio → tête parlante | MIT / Apache 2.0 | variables | 8–18 GB (dev sur A100) | ❌ | ⚙️ | ⚠️ aucun test chant publié | variables |

**Légende** : ❌ = pas de support officiel · ⚙️ = compatible en théorie seulement ·
⚠️ = jamais vérifié sur du chant.

---

## 2. Conclusions pour VYROLA

1. **Wav2Lip est écarté** : licence strictement non commerciale (entraîné sur
   LRS2), visage 96×96. Non recommandé, même gratuit, pour tout clip diffusé.
2. **LivePortrait n'est pas du lip-sync** : il copie un mouvement depuis une
   vidéo pilote. Il reste utile (portrait vivant, émotions) mais ne peut pas
   faire chanter un personnage. Il est signalé comme tel dans la matrice moteurs.
3. **Options gratuites réalistes pour du vrai lip-sync** :
   - *Windows + GPU NVIDIA ≥ 8 GB* : **LatentSync 1.5** (meilleure qualité,
     poids OpenRAIL++) ou **MuseTalk** (MIT, plus léger, temps réel).
   - *Mac M2 16 GB* : **aucun chemin validé**. Aucun moteur ne supporte
     officiellement MPS ; un port PyTorch MPS est *théorique* et non vérifié.
     Statut affiché : « compatible en théorie — non installé ».
   - *Windows 8 GB* : MuseTalk en fp16 est le seul candidat *en théorie* ;
     la marge mémoire est trop juste pour être recommandée sans test.
4. **Le chant n'est vérifié nulle part** : tous ces modèles sont entraînés sur
   de la **parole** (LRS2, Aishell). Sur des paroles chantées rapides, la
   synchronisation des lèvres et la préservation d'identité ne sont **garanties
   par personne**. Un test vidéo+audio réel est exigé avant toute annonce.
5. **L'audio n'est jamais modifié** : tous ces moteurs rendent la vidéo pour
   suivre l'audio fourni ; VYROLA conservera la piste musicale intacte
   (le montage final repose sur la musique originale).
6. **Identité** : MuseTalk (256px) et LatentSync (512px) préservent l'identité
   *dans la mesure où le détecteur de visages le permet* — le détecteur
   InsightFace de LatentSync est lui-même sous licence recherche non
   commerciale : à remplacer/contrôler avant tout usage commercial.

## 3. Matrice de statuts VYROLA (labels des 7 statuts)

| Moteur | Mac M2 16 GB | Windows 11 + GPU NVIDIA 8 GB | Windows 11 8 GB sans GPU |
|---|---|---|---|
| LatentSync 1.5 | incompatible (pas de MPS) | **théorique** — installable, non testé ici | incompatible |
| MuseTalk | incompatible (pas de MPS) | **théorique** — MIT, léger | théorique (fp16, très juste) |
| Wav2Lip | non recommandé (licence) | non recommandé (licence) | non recommandé |
| SadTalker | théorique (forks lents, non maintenu) | théorique | non recommandé |
| LivePortrait | **installable en théorie** (animation seulement) | théorique | non recommandé |

Aucun de ces moteurs n'est « installé et testé » sur le Mac de validation :
aucun test vidéo réel n'a encore été exécuté. **Le mode scénario/storyboard et
Magic Concert restent entièrement utilisables sans lip-sync ni moteur vidéo.**

## 4. Étapes suivantes (réalistes, gratuites)

1. Sur le **Windows avec GPU** : installer ComfyUI + le nœud LatentSync 1.5
   (ou MuseTalk), tester un extrait chanté de 10 s, mesurer VRAM réelle,
   juger la tenue d'identité sur paroles rapides → remplir la colonne « testé ».
2. Sur le **Mac M2** : ne rien promettre ; suivre les ports communautaires
   MPS de MuseTalk/LatentSync ; documenter toute avancée avec preuve vidéo.
3. Intégration VYROLA prévue (quand un moteur passera le test) : scène →
   rendu vidéo → passe lip-sync → **montage final avec la piste musicale
   originale inchangée**, avec état « génération » par scène dans la timeline.

---
*Document de travail — Maximum Goose Laboratory · Apache 2.0 pour le code VYROLA.*
