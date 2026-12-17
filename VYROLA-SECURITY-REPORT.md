# VYROLA — Rapport de sécurité & modération (Phase 20 — 17 décembre 2026)

| Contrôle | Détail | Statut |
|---|---|---|
| **Traversée de chemins (`project_id`, `singer_id`, `film_id`, `char_id`, `set_id`)** | Validation systématique par `mmv.storage.identifier()` sur `ProjectStore`, `RenderQueue`, `TimelineStore`, `CinemaStore`, `CharacterStore`, `POST /projects`, `/queue/*`, `/scene/render`, `/montage`. | `Validé réellement` |
| **Téléchargements & fichiers statiques** | `Path(filename).name != filename` + `inside()` sur `/exports/{filename}`, `/renders/{filename}`, `/narration/{filename}`, `/images/file/{filename}`. | `Validé réellement` |
| **Écritures atomiques JSON** | `mmv.storage.write_json` utilisé dans tous les stores VYROLA (évite les fichiers corrompus en cas de coupure). | `Validé réellement` |
| **Magic Safety — faux positifs FR** | `traite` remplacé par expressions explicites de trafic ; `_BENIGN_NU` (`pieds nus`, `à l'œil nu`, etc.) retiré avant le contrôle ; `ROMANTIC_CONTEXT` ne déclasse plus `DOWNGRADEABLE`. | `Validé réellement` |
| **Magic Safety — couverture routes** | `_safety_guard` ajouté sur `ollama/generate` (entrée + sortie), `POST/PUT /singers`, `montage` (générique + sous-titres), `export/batch`, `voice/speak`, `voice/dialogue`, `prompts/optimize`, `content/create`, `characters`, `sets`, `cinema`. | `Validé réellement` |
| **Attestation export** | Contournement `ai_generated: false` bloqué : `if not value.attested and (value.ai_generated or not value.dry_run): raise ValueError(...)`. Modération visuelle automatique honnêtement déclarée absente (`visual_checked: false`). | `Validé réellement` |
| **Timeout sous-processus** | `timeout=120` ajouté sur `magic/trim` ; timeouts explicites sur FFmpeg, Ollama, Phosphene, WanGP, FastWan, FastMetal. | `Validé réellement` |
| **Exclusion modèles non autorisés** | `minimax_h3` bloqué dans `models_registry.confirm_download()` (HTTP 400). Aucun clonage vocal (`voice_cloning_supported: false`). | `Validé réellement` |
| **Secrets & clés API** | Aucune clé API dans le dépôt, les rapports ni le ZIP. Aucun appel payant sans clé et approbation explicite de l'utilisateur. | `Validé réellement` |
| **Points résiduels à surveiller** | Le serveur local écoute pour usage poste de travail (`127.0.0.1` par défaut, pas d'authentification multi-utilisateur). Ne pas exposer directement sur Internet sans reverse-proxy authentifié. | `Partiellement fonctionnel` (mono-utilisateur local par conception) |
