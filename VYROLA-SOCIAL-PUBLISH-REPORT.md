# VYROLA — Rapport Contenu Éditorial & Publication Sociale (Lot B, Phases 8 & 9)

- **Date (UTC) :** 2026-12-18
- **Modules :** `mmv/vyrola/publish_copy.py`, `mmv/vyrola/social_publish.py`, `webapp/vyrola_routes.py`, `webapp/js/home.js` (`openModal("publish")`)
- **Statut :** Implémenté et testé localement (9 plateformes × 12 langues, cache, coffre `0600`, garde-fous de confirmation, mode assisté). **Envois HTTP OAuth réels externes bloqués** (absence d'applications développeur approuvées et de jetons utilisateur dans le bac à sable).

---

## 1. Contenu éditorial (Phase 8 — `MAGIC SOCIAL CONTENT ENGINE`)

- **9 destinations officielles :** `youtube`, `youtube_shorts`, `tiktok`, `instagram_reels`, `instagram_post`, `facebook_reels`, `facebook_post`, `linkedin`, `x` (alias rétrocompatibles `instagram` → `instagram_reels`, `facebook` → `facebook_reels`, `twitter` → `x`).
- **12 langues vérifiées :** `fr, en, de, es, it, pt, nl, pl, ar, zh, ja, ko` (listes de hashtags thématiques et plateformes complètes pour les 12 langues, avec préservation Unicode/RTL).
- **Validateur anti-calques & anti-contradictions** (`is_valid_hashtag_for_lang`) : rejette `#LuxusPersonnalisé`, `#ArgentRouge` (couleurs contradictoires absentes du brief), `#VYROLA`, et tout hashtag hors-script.
- **Nettoyage des descriptions** (`_strip_prompt_directives`) : retire les consignes internes (*« sans texte »*, *« sans narration »*, *« sans logo »*, *« mouvement lent »*) des descriptions destinées au public.
- **Actualisation automatique & protection des éditions manuelles :** changer de plateforme ou de langue dans l'UI charge le cache ou régénère automatiquement ; si l'utilisateur a modifié un champ manuellement (`state.publishDirty`), une confirmation est demandée avant écrasement.
- **Cache persistant** (`home/vyrola/publish_cache/<project_id>.json`) indexé par `(project_id, platform, language, desc_lang, hashtag_lang, content_version)`.
- **Aucune tendance fictive :** mention explicite qu'aucune API de tendances temps réel n'est connectée.

---

## 2. Matrice officielle des API de publication sociale (décembre 2026)

| Plateforme | API officielle | Auth / Type de compte | Approbation / Audit | Limites & quotas clés | Coût API | Déclaration IA |
|---|---|---|---|---|---|---|
| **YouTube & Shorts** | YouTube Data API v3 (`uploadType=resumable`) | OAuth 2.0 Google / Chaîne YouTube | Audit Google requis pour **public** (sinon privé forcé) | Juin 2026 : 100 `videos.insert`/j + 10 000 unités/j ; Shorts ≤ 3 min ; miniature perso Shorts OK (nov. 2026) | Gratuit | `status.containsSyntheticMedia` |
| **TikTok** | Content Posting API v2 (Direct Post / Inbox) | OAuth 2.0 Login Kit / Compte créateur ou perso | Audit TikTok UX requis (sinon `SELF_ONLY`, 5 users/24 h) | ~15 posts/j/créateur, 6 init/min, ≤ 10 min, ≤ 4 Go, légende ≤ 2 200 UTF-16 | Gratuit | `post_info.is_aigc` |
| **Instagram Reels / Post** | Instagram Graph API (`/media` + `/media_publish`) | OAuth 2.0 Meta / **Business ou Creator** lié à une Page FB | Meta App Review obligatoire (comptes perso refusés) | 100 publications/24 h ; Reels 3 s–15 min, ≤ 300 Mo, ≤ 30 hashtags | Gratuit | `is_ai_generated` |
| **Facebook Reels / Post** | Facebook Pages Reels API (`/video_reels`, 3 phases) & `/videos` | OAuth 2.0 Meta / **Page Facebook** (`CREATE_CONTENT`) | Meta App Review obligatoire (profils perso refusés) | Reels 9:16, 3–90 s, 30/24 h | Gratuit | `is_ai_generated` |
| **LinkedIn** | Videos API + Posts API (versionnée) | OAuth 2.0 3-legged (60 j) / Profil membre (`w_member_social`) ou Page (partenaire) | Accès « Share on LinkedIn » ; action utilisateur explicite obligatoire | 150 req/j/membre, MP4 3 s–30 min, 75 Ko–500 Mo, texte ≤ 3 000 car. | Gratuit | Aucun champ (lit C2PA) |
| **X** | X API v2 (chunked media + `POST /2/tweets`) | OAuth 2.0 PKCE (2 h + `offline.access`) / Portail dev | Consentement exprès + aperçu obligatoires | 280 car. (25 000 Premium) ; HTTP 402 si crédits épuisés | **PAYANT** à l'usage depuis fév. 2026 (~0,015 $/post, ~0,20 $ avec lien) | `made_with_ai` |

> **Conformité EU AI Act (art. 50, applicable depuis le 2 août 2026) :** la case de déclaration « contenu généré / modifié par IA » est cochée par défaut dans la modale de publication et rappelée en mode assisté.

---

## 3. Flux sécurisé en 14 étapes (`PublishManager`)

1. Choix plateforme → 2. Vérification compte/OAuth → 3. Choix chaîne/page → 4. Sélection MP4 → 5. Validation format/durée/taille → 6. Chargement titre/desc/hashtags → 7. Miniature → 8. Visibilité/brouillon → 9. Programmation → 10. Déclaration IA → 11. Aperçu complet → 12. **Confirmation explicite + attestation des droits** → 13. Envoi officiel ou mode assisté → 14. Reçu plateforme vérifié.

### Sécurité des jetons (`SecureTokenVault`)
- **macOS :** Trousseau d'accès Apple (`security add/find/delete-generic-password`).
- **Windows :** DPAPI `CurrentUser` (PowerShell) / `keyring`.
- **Linux headless (repli explicite) :** fichier `home/vyrola/secrets/social_tokens.json` en permissions `0o600` (signalé comme `file_0600_fallback`, jamais présenté comme un trousseau OS).
- **Zéro fuite :** aucun jeton brut n'est renvoyé par les routes HTTP ni inscrit dans les messages d'erreur (`[REDACTED]`).
- **Zéro faux succès :** `execute_publish` ne renvoie `status="published"` (`published=True`) **qu'après** une réponse HTTP 2xx officielle avec identifiant de média réel (YouTube resumable upload câblé). Dans tous les autres cas, le statut retourné est `ready_for_assisted_publish` (`published=False`), `confirmation_required`, `rights_attestation_required` ou `upload_failed`.
