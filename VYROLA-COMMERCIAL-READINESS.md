# VYROLA — Maturité commerciale (Phase 20 — 17 décembre 2026)

## Verdict global : **NON PRÊT POUR COMMERCIALISATION IMMÉDIATE** (`Partiellement fonctionnel`)

Conformément aux règles strictes du projet, VYROLA **n'est pas déclaré commercialement prêt** tant que les validations matérielles et juridiques ci-dessous ne sont pas complétées.

## 1. Ce qui est prêt (`Validé réellement`)

- Flux vidéo complet local de bout en bout (description → scénario non musical → storyboard → rendu animatique FFmpeg → sous-titres SRT → montage normalisé + `xfade` + `adelay` + générique → export multi-formats → téléchargement MP4 direct).
- Sécurité des identifiants, chemins, téléchargements, Magic Safety FR/EN, attestation export, blocage `MiniMax H3`, zéro clonage vocal, zéro dépense API automatique.
- Architecture modulaire unifiée (registre central caché, Magic Smart RAM, Persistent Queue avec worker séquentiel, Magic Content Factory, Magic Cache, Magic Characters, Magic Timeline, Magic Cinema Factory, Magic Smart Install, Magic Upscale).
- Préservation intégrale des 23 fichiers protégés Mondo Music Video 1.12.6.
- Parité i18n EN/FR (273/273 clés, 0 manquante).

## 2. Bloquants restants avant mise en vente (`Bloqué` / `Licence à vérifier` / `Implémenté mais non testé`)

1. **Validations matérielles réelles obligatoires** :
   - [ ] Exécuter `tools/validate-local-mac.sh` sur Mac Apple Silicon 16 Go et valider un rendu réel **FastMetal-1.3B/5B-QAD** (et/ou Phosphene LTX-2.5).
   - [ ] Exécuter `tools/validate-local-windows.ps1` sur PC Windows 10/11 (NVIDIA + AMD/Intel), valider `install.bat`, `start.ps1`, chemins Windows et **WanGP** / **FastWan** (WSL2).
   - [ ] Valider l'interface complète dans un vrai navigateur (Chrome/Safari/Edge).
2. **Validations juridiques & licences obligatoires** (voir `VYROLA-COMMERCIAL-LICENSES.md`) :
   - [ ] Relire les cartes Hugging Face exactes des poids `FastWan-QAD-*` et `FastMetal-*-QAD`.
   - [ ] Faire valider par avocat la clause **Attachment A** (non-concurrence) de `LTX-2.x` si mentionné.
   - [ ] Auditer l'ensemble des dépendances Python (`pip-licenses`, incluant `oap` et `open-prop-protocol`).
   - [ ] Statuer sur la distribution de **FFmpeg** (builds avec `libx264` = GPL) : laisser l'utilisateur installer via `brew`/`winget` ou fournir l'offre de source GPL.
   - [ ] Ne **jamais** embarquer `libespeak-ng` (GPL-3.0+, dépendance de `kokoro-onnx`), `OHF-Voice/piper1-gpl` (GPL-3.0), `ComfyUI` (GPL-3.0) ni `WanGP` (Community 2.0) dans un binaire fermé.
3. **Décisions produit optionnelles** :
   - [ ] Choisir un moteur TTS commercialement 100 % permissif sans `espeak-ng` si une voix neurale intégrée (hors OS `say`/SAPI) est souhaitée.
   - [ ] Signer/notariser les lanceurs macOS (Gatekeeper) et Windows (SmartScreen) avant distribution grand public.
