# VYROLA — Suivi des correctifs d'audit (Phase 20 — 17 décembre 2026)

- **Baseline** : `836ea0e826d265fab24d678713d9032771125d42` (tag `pre-ultimate-audit-836ea0e`)
- **Branche** : `arena/339e66be-vyrola-music-video-studio` (non mergée dans `main`, non déployée)
- **Protected Scheme Mondo (23 fichiers, 7 textes, 3 comportements)** : `Validé réellement` (`mmv.protected_scheme.check() == []`)

## Matrice des 39 constats d'audit (`AUD-01` à `AUD-39`)

| ID | Constat | Phase | Commit | Statut honnête |
|---|---|---|---|---|
| AUD-01 | Balise `<header>` manquante / `</header>` orpheline | 2 | `dc9db5b` | `Validé réellement` |
| AUD-02 | `#notice` hors scope / masqué dans `#nx-studio` | 2 | `dc9db5b` | `Validé réellement` |
| AUD-03 | Retour depuis Studio Pro vers `#nx-app` | 2 | `dc9db5b` | `Validé réellement` |
| AUD-04 | `.nx-win-controls` factices remplacés par langue/plein écran | 2 | `dc9db5b` | `Validé réellement` |
| AUD-05 | Mapping des catégories `#nx-cats` | 2 | `dc9db5b` | `Validé réellement` |
| AUD-06 | Réglages ignorés (mode, qualité, cadrage, médias) | 2 | `dc9db5b` | `Validé réellement` |
| AUD-07 | Clés `data-i18n` manquantes (`nx.*`, `export.fit`) | 18 | `67ab3df` | `Validé réellement` (273/273, 0 manquante) |
| AUD-08 | Flux concurrents non unifiés + bouton download MP4 | 2 | `dc9db5b` | `Validé réellement` |
| AUD-09 | `project_id` non sécurisé dans `ProjectStore` | 3 | `184709e` | `Validé réellement` |
| AUD-10 | Écritures JSON non atomiques dans `ProjectStore` | 3 | `184709e` | `Validé réellement` |
| AUD-11 | Alias `"config"` vs `"configuration"` + `history.is_dir()` | 3 | `184709e` | `Validé réellement` |
| AUD-12 | `undoRedo` détruisait la pile redo + doublons d'historique | 3 | `184709e` | `Validé réellement` |
| AUD-13 | Imports images Windows (`\` et caractères spéciaux) | 3 | `184709e` | `Validé réellement` (Windows natif : `Implémenté mais non testé`) |
| AUD-14 | `uncastSinger()` ne supprimait pas le casting côté serveur | 2 | `dc9db5b` | `Validé réellement` |
| AUD-15 | `magic.js` (`style_id`, backend, `pollProgress`, `timeupdate`, waveform) | 3 | `184709e` | `Validé réellement` (rendu Mondo réel : `Implémenté mais non testé`) |
| AUD-16 | `/scenario/simple` produisait des prompts de clip musical | 4 | `6add8e6` | `Validé réellement` |
| AUD-17 | `_pick()` palier énergie `0.85+` inatteignable + `edit_scene`/`swap` | 4 | `6add8e6` | `Validé réellement` |
| AUD-18 | `ollama.py` timeout `3s`, clé `installed`, `temperature` | 4 | `6add8e6` | `Validé réellement` (serveur Ollama réel : `Implémenté mais non testé`) |
| AUD-19 | `safety.py` faux positifs FR (`traite`, `pieds nus`) + `ROMANTIC_CONTEXT` | 4 | `6add8e6` | `Validé réellement` |
| AUD-20 | `_safety_guard` & `identifier()` manquants sur plusieurs routes + `timeout` trim | 4 | `6add8e6` | `Validé réellement` |
| AUD-21 | Contournement attestation `ai_generated: false` + Prompt Optimizer absent | 4 | `6add8e6` | `Validé réellement` |
| AUD-22 | Séparation `exports/` vs `vyrola/exports/` | 5 | `2a6967e` | `Validé réellement` |
| AUD-23 | `/exports/sources` ignorait montages/rendus + pas de `?download=true` | 5 | `2a6967e` | `Validé réellement` |
| AUD-24 | `vyrola.js` sans lien direct MP4 | 5 | `2a6967e` | `Validé réellement` |
| AUD-25 | `export.py` sans fallback `imageio-ffmpeg`, `mute=True`, `source=None`, 480p/720p | 5 | `2a6967e` | `Validé réellement` |
| AUD-26 | `montage.py` `credits_text`, `-shortest`, `adelay`, `xfade`, normalisation, chemins Win | 5 | `2a6967e` | `Validé réellement` (Windows natif : `Implémenté mais non testé`) |
| AUD-27 | 3 systèmes de détection concurrents + 576 sondes sur `/nexora` | 6 | `306571e` | `Validé réellement` (0,064s / 0,001s caché) |
| AUD-28 | `scene/render` codait `FFmpegMotionEngine` en dur | 6 | `306571e` | `Validé réellement` |
| AUD-29 | `phosphene.py` 72 sondes non cachées + champs `engine`/`end_image`/`audio` | 6 | `306571e` | `Implémenté mais non testé` (pas de Mac/Phosphene) |
| AUD-30 | `wangp.py` Python système + `json.loads()` brut | 6 | `306571e` | `Implémenté mais non testé` (pas de Windows/WanGP) |
| AUD-31 | `loras/` compté entièrement comme `comfy_lipsync` | 6 | `306571e` | `Validé réellement` |
| AUD-32 | `diagnostics.py` sans AMD/Intel/VRAM/WSL2/RAM libre + home codé en dur | 8 | `234448a` | `Validé réellement` (Linux) / `Implémenté mais non testé` (Mac/Win) |
| AUD-33 | `resources.py` `os.statvfs` (cassé Windows) + `ram<=0` | 8 | `234448a` | `Validé réellement` |
| AUD-34 | `render_queue.py` sans worker réel + conservation des scènes supprimées | 12 | `6910c9f` | `Validé réellement` |
| AUD-35 | `voice.py` Piper sans `--model`, `say` sans `mkdir`/WAVE, Piper masqué, pas de GET | 14 | `2a7db6a` | `Validé réellement` (logique/mocks) / `Implémenté mais non testé` (OS TTS réel) |
| AUD-36 | `continuity.py` texte anglais dans `detail_fr` | 15 | `822da76` | `Validé réellement` |
| AUD-37 | Undo/Redo absent dans `#nx-pane-2` + bouton timeline branché | 18 | `67ab3df` | `Validé réellement` (DOM/JS ; navigateur réel non exécuté) |
| AUD-38 | `benchmark.py` ×24 trop bas + `estimates.py` ×4 trop bas | 19 | `8c80615` | `Validé réellement` |
| AUD-39 | `assets/vyrola/*.webp` absents du packaging, `start.ps1` sans `PYTHONPATH`, `install.bat` absent | 20 | Phase 20 | `Validé réellement` (fichiers) / `Implémenté mais non testé` (Windows natif) |
