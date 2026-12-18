# Préparation à un futur service hébergé (Hosting Readiness)

**Date :** 17 décembre 2026 · **Portée :** état des lieux et prérequis pour passer un jour d'un logiciel **100 % local** (+ GPU RunPod personnel optionnel) à un service SaaS multi-utilisateurs.

> ⚠️ **Avertissement important :** ce document est une **checklist d'ingénierie et de conformité préliminaire**. **Il ne constitue en aucun cas un avis juridique, fiscal ou réglementaire.** Avant d'ouvrir un service public ou commercial hébergé, faites valider votre architecture, vos licences et vos documents (CGU, politique de confidentialité, DPA, AI Act) par un avocat spécialisé.

---

## 1. État actuel (Chantier 4)

Aujourd'hui, VYROLA est **strictement local** :
- Aucun compte utilisateur, aucune base de données distante, aucun paiement.
- L'application écoute uniquement sur `localhost` et **ne doit jamais être exposée telle quelle sur Internet** *(pas d'auth par défaut, accès système de fichiers local)*.
- Le mode optionnel **« Rendu cloud »** (`mmv/vyrola/cloud_render.py`) est **désactivé par défaut** et sert uniquement à envoyer vos propres scènes `PREMIUM` vers **votre propre GPU loué (RunPod)** après estimation + consentement explicite.

---

## 2. Prérequis techniques avant ouverture publique

1. **Authentification & contrôle d'accès :**
   - Comptes utilisateurs (OIDC / OAuth2 ou e-mail vérifié + MFA), sessions signées, gestion des rôles (`user`, `admin`), séparation stricte des `project_id` par `tenant_id` sur **chaque** route API (contrôle d'autorisation serveur, jamais côté client).
   - Remplacer la gestion mono-utilisateur de `settings.json` / `store.home` par une base relationnelle (ex. PostgreSQL).
2. **File d'attente multi-utilisateurs & reprise :**
   - Séparer l'API Web stateless des workers GPU via un broker (ex. Redis + Celery/BullMQ ou temporal).
   - Conserver la **reprise idempotente par scène** (DAG) afin qu'un crash GPU ne refasse pas payer les scènes déjà rendues.
   - Gérer la préemption (Spot GPU), les timeouts stricts et le `fair queueing` (un gros utilisateur ne bloque pas les autres).
3. **Isolation des tâches & sécurité :**
   - Exécuter chaque rendu GPU / FFmpeg / extraction archive dans un conteneur isolé (réseau sortant bloqué, système de fichiers éphémère en lecture seule hors `/tmp/job`, utilisateur non-root, seccomp/gVisor).
   - Aucun partage de `/tmp` ou de caches de prompts entre utilisateurs.
   - Clés secrètes en coffre (Vault / KMS), rotation périodique, zéro secret dans les logs, journaux d'audit.
4. **Stockage & rétention :**
   - Stockage objet chiffré au repos (S3-compatible en UE, SSE-KMS) avec URLs présignées à durée courte.
   - Politique d'expiration automatique (ex. suppressions automatiques après 7/30 jours selon l'offre) et suppression immédiate sur demande.
5. **Quotas, facturation & plafonds de coût :**
   - Limites par utilisateur (nombre de jobs concurrents, secondes générées/jour, taille upload, bande passante).
   - Plafonds de dépense matérielle (kill-switch autoscaling GPU) pour éviter les dérives en cas d'abus ou de boucle.
   - Paiement tiers conforme PCI-DSS (ex. Stripe) + facturation TVA UE.
6. **Modération & lutte contre les abus :**
   - Filtrage des prompts et images d'entrée/sortie (CSAM, violence extrême, contenus illicites, usurpation d'identité), rate-limiting, détection de comptes jetables, canal de signalement (DSA UE).

---

## 3. RGPD, vie privée & obligations IA (Union européenne)

- **Hébergement des données :** privilégier des datacenters situés dans l'**EEE / UE** (France, Allemagne, Pays-Bas, etc.) pour le stockage, la base de données et les workers GPU. Si un sous-traitant hors UE est utilisé, encadrer le transfert (clauses contractuelles types / DPF + TIA — *à valider par un juriste*).
- **Base légale & minimisation :** définir la base légale de chaque traitement (exécution du contrat pour le rendu, consentement explicite pour toute réutilisation ; **ne jamais entraîner de modèle sur les vidéos des clients sans accord explicite séparé**).
- **Droits des personnes :** procédures d'accès, portabilité, rectification et **droit à l'effacement** (incluant sauvegardes selon cycle défini, images de référence et éventuels LoRA clients).
- **Documents obligatoires :** CGU / CGV, politique de confidentialité, registre des traitements, **DPA** (accord de sous-traitance) avec chaque hébergeur/fournisseur GPU, analyse d'impact (AIPD/DPIA) si traitement à risque.
- **Marquage des contenus générés par IA (transparence / AI Act UE) :**
  - Prévoir l'inscription de métadonnées lisibles par machine (ex. **Content Credentials / C2PA**) ou filigrane imperceptible/explicite selon les obligations applicables aux fournisseurs de systèmes d'IA générative en UE *(sans pour autant imposer une marque promotionnelle VYROLA sur l'usage local privé)*.

---

## 4. Licences en service hébergé (rappel de `docs/LICENSES_AUDIT.md`)

Avant toute mise en production SaaS, **vérifier chaque composant** *(re-vérifier à la date de lancement)* :

- **À privilégier (Apache-2.0 / MIT) :** code VYROLA, FastVideo, FastWan, Wan 2.1 / 2.2 (`TI2V-5B`, `A14B`), `sd.cpp`, LightX2V, `FLUX.2-klein-4B`, `umT5-XXL`, Qwen3 / Qwen2.5 (hors 3B/72B), TAEHV.
- **À EXCLURE du service hébergé :**
  - **WanGP / Wan2GP** *(WanGP Community License 2.0 — interdit l'emballage payant / service hébergé)*.
  - **MiniMax H3** et **HunyuanVideo 1.5** *(exclusions territoriales UE/R.-U./Corée du Sud)*.
  - **FLUX.2-klein-9B / FLUX.2-dev**, **Qwen-Image-2.1**, **Qwen2.5-3B / 72B** *(non-commercial)*.
- **À CONFIRMER avec un juriste :**
  - **LTX-2.x** *(seuil `< 10 M$` CA/an + conditions de la licence communautaire)*.
  - **Poids RIFE** associés à `rife-mlx`.
  - **FFmpeg** *(binaire LGPL vs GPL `libx264` si distribué ; en SaaS pur, vérifier les obligations exactes)*.
  - **CLUF NVIDIA** *(utiliser des GPU datacenter ex. A40/L40S/A100/H100 plutôt que GeForce grand public en centre de données)*.
  - **ComfyUI / Piper / espeak-ng** *(GPL-3.0)*.

---

## 5. Ordre de grandeur du coût réel par minute générée *(à mesurer !)*

> Les chiffres ci-dessous sont des **ordres de grandeur illustratifs** — **aucun n'est mesuré sur GPU réel ici**. Mesurez impérativement sur votre propre charge avant de fixer un prix.

| Poste de coût | Exemple indicatif (GPU A40 / L40S / A100 datacenter) | Remarque |
|---|---|---|
| **Calcul GPU brut** | `~0,44 $ à 1,89 $/h` selon GPU loué *(tarifs publics RunPod indicatifs)* | Ex. si 12 scènes de 5 s (= 1 min de vidéo) prennent 12 à 30 min GPU : **`~0,15 $ à 0,95 $/min`** — **non mesuré** |
| **Temps mort / démarrage à froid** | `+15 % à +40 %` | Chargement poids, scaling, files peu remplies |
| **Régénérations utilisateur** | `×1,5 à ×3` | Les clients relancent rarement 0 scène |
| **Stockage + bande passante (egress)** | `~0,02 $ à 0,10 $/min` | Selon rétention et téléchargements |
| **CPU / API / DB / modération / support / Stripe** | `~2,9 % + 0,25 €` (frais paiement) + infra fixe | À amortir sur le volume mensuel |

**Conclusion économique :** ne jamais tarifer uniquement sur le coût « GPU brut d'une scène réussie ». Inclure les temps morts, régénérations, stockage, frais bancaires et marge de sécurité — et valider chaque chiffre par un pilote fermé mesuré.
