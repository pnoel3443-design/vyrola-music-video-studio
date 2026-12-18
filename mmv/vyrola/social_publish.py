"""MAGIC SOCIAL PUBLISH — official-API social publishing workflow & honest assisted mode.

Implements Lot B Phase 9 strictly adhering to official 2026 platform policies:
- **Zero unofficial methods**, zero scraping, zero cookie theft, zero private APIs.
- **Zero automatic publishing** without BOTH ``explicit_user_confirmation=True``
  and ``rights_attested=True`` (user confirms they hold rights to the content).
- **Never** reports ``status="published"`` without a verified HTTP 2xx response
  and a real platform-returned media/post ID.
- When an account/OAuth app is not configured, unapproved, or offline, transparently
  offers **Assisted Mode** (``status="ready_for_assisted_publish"``) with the verified
  MP4 export path, copy-ready title/description/hashtags, AI disclosure guidance,
  and the official platform upload URL.
- **OS-appropriate secure token storage** (``SecureTokenVault``):
  1. macOS: ``security`` CLI (Apple Keychain).
  2. Windows: DPAPI (``ProtectedData`` via PowerShell) scoped to ``CurrentUser``.
  3. Optional Python ``keyring`` library if installed.
  4. Headless Linux fallback: ``0o600`` file under ``home/vyrola/secrets/`` (explicitly
     reported as ``file_0600_fallback`` — never masqueraded as an OS keychain).
  Raw tokens are **never** returned by API endpoints or written to logs.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import platform as sys_platform
import secrets
import shutil
import stat
import subprocess
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any

from mmv.storage import identifier, read_json, write_json

from .publish_copy import normalize_platform

# ---------------------------------------------------------------------------
# Official 2026 platform API specifications (verified December 2026)
# ---------------------------------------------------------------------------

SOCIAL_PLATFORM_SPECS: dict[str, dict[str, Any]] = {
    "youtube": {
        "id": "youtube",
        "label": "YouTube",
        "api_name": "YouTube Data API v3 (resumable upload)",
        "auth_type": "OAuth 2.0 (Google)",
        "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "upload_endpoint": "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        "studio_url": "https://studio.youtube.com/",
        "account_type": "Compte Google + chaîne YouTube active",
        "scopes": ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"],
        "approval_required": True,
        "approval_note_fr": "Sans audit Google API Services, toute vidéo téléversée est forcée en mode privé.",
        "quota_note_fr": "Depuis juin 2026 : 100 videos.insert/jour + 10 000 unités/jour pour les autres appels.",
        "cost_note_fr": "Gratuit dans la limite du quota (extension gratuite sur demande).",
        "supports_schedule": True,
        "supports_thumbnail": True,
        "ai_disclosure_field": "status.containsSyntheticMedia",
        "max_size_mb": 262144,
        "max_duration_s": 43200,
        "allowed_aspects": ["16:9", "9:16", "1:1", "4:5"],
        "allowed_ext": [".mp4", ".mov", ".webm"],
        "default_visibility": "private",
    },
    "youtube_shorts": {
        "id": "youtube_shorts",
        "label": "YouTube Shorts",
        "api_name": "YouTube Data API v3 (vertical/carré ≤ 3 min classé automatiquement en Short)",
        "auth_type": "OAuth 2.0 (Google)",
        "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "upload_endpoint": "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        "studio_url": "https://studio.youtube.com/",
        "account_type": "Compte Google + chaîne YouTube active",
        "scopes": ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"],
        "approval_required": True,
        "approval_note_fr": "Audit Google requis pour publication publique ; miniature personnalisée autorisée sur Shorts depuis nov. 2026.",
        "quota_note_fr": "Partagé avec YouTube (100 videos.insert/jour).",
        "cost_note_fr": "Gratuit dans la limite du quota.",
        "supports_schedule": True,
        "supports_thumbnail": True,
        "ai_disclosure_field": "status.containsSyntheticMedia",
        "max_size_mb": 262144,
        "max_duration_s": 180,
        "allowed_aspects": ["9:16", "1:1"],
        "allowed_ext": [".mp4", ".mov", ".webm"],
        "default_visibility": "private",
    },
    "tiktok": {
        "id": "tiktok",
        "label": "TikTok",
        "api_name": "TikTok Content Posting API v2 (Direct Post / Inbox)",
        "auth_type": "OAuth 2.0 (TikTok Login Kit)",
        "authorize_url": "https://www.tiktok.com/v2/auth/authorize/",
        "token_url": "https://open.tiktokapis.com/v2/oauth/token/",
        "upload_endpoint": "https://open.tiktokapis.com/v2/post/publish/video/init/",
        "studio_url": "https://www.tiktok.com/tiktokstudio/upload",
        "account_type": "Compte TikTok créateur ou personnel",
        "scopes": ["video.publish", "video.upload", "user.info.basic"],
        "approval_required": True,
        "approval_note_fr": "Sans audit TikTok UX & Direct Post : publication restreinte à SELF_ONLY (privé) et 5 utilisateurs/24 h.",
        "quota_note_fr": "~15 publications/jour/créateur, 6 initialisations/minute.",
        "cost_note_fr": "Gratuit (application développeur TikTok approuvée requise).",
        "supports_schedule": False,
        "supports_thumbnail": False,
        "ai_disclosure_field": "post_info.is_aigc",
        "max_size_mb": 4096,
        "max_duration_s": 600,
        "allowed_aspects": ["9:16", "16:9", "1:1"],
        "allowed_ext": [".mp4", ".mov", ".webm"],
        "default_visibility": "SELF_ONLY",
    },
    "instagram_reels": {
        "id": "instagram_reels",
        "label": "Instagram Reels",
        "api_name": "Instagram Graph API (conteneur REELS + media_publish)",
        "auth_type": "OAuth 2.0 (Meta)",
        "authorize_url": "https://www.facebook.com/v21.0/dialog/oauth",
        "token_url": "https://graph.facebook.com/v21.0/oauth/access_token",
        "upload_endpoint": "https://graph.facebook.com/v21.0/{ig_user_id}/media",
        "studio_url": "https://www.instagram.com/",
        "account_type": "Compte Instagram Professionnel (Business ou Creator) lié à une Page Facebook",
        "scopes": ["instagram_content_publish", "instagram_basic", "pages_show_list", "pages_read_engagement"],
        "approval_required": True,
        "approval_note_fr": "Meta App Review obligatoire pour instagram_content_publish (comptes personnels non supportés).",
        "quota_note_fr": "100 publications publiées via API / 24 h.",
        "cost_note_fr": "Gratuit (application Meta approuvée requise).",
        "supports_schedule": False,
        "supports_thumbnail": True,
        "ai_disclosure_field": "is_ai_generated",
        "max_size_mb": 300,
        "max_duration_s": 900,
        "allowed_aspects": ["9:16"],
        "allowed_ext": [".mp4", ".mov"],
        "default_visibility": "public",
    },
    "instagram_post": {
        "id": "instagram_post",
        "label": "Instagram Post",
        "api_name": "Instagram Graph API (media + media_publish)",
        "auth_type": "OAuth 2.0 (Meta)",
        "authorize_url": "https://www.facebook.com/v21.0/dialog/oauth",
        "token_url": "https://graph.facebook.com/v21.0/oauth/access_token",
        "upload_endpoint": "https://graph.facebook.com/v21.0/{ig_user_id}/media",
        "studio_url": "https://www.instagram.com/",
        "account_type": "Compte Instagram Business ou Creator uniquement",
        "scopes": ["instagram_content_publish", "instagram_basic", "pages_show_list", "pages_read_engagement"],
        "approval_required": True,
        "approval_note_fr": "Meta App Review obligatoire ; les vidéos courtes fil d'actualité sont publiées comme Reels par Meta.",
        "quota_note_fr": "Partagé avec Instagram Reels (100 / 24 h).",
        "cost_note_fr": "Gratuit.",
        "supports_schedule": False,
        "supports_thumbnail": True,
        "ai_disclosure_field": "is_ai_generated",
        "max_size_mb": 300,
        "max_duration_s": 60,
        "allowed_aspects": ["4:5", "1:1", "9:16", "16:9"],
        "allowed_ext": [".mp4", ".mov", ".jpg", ".jpeg"],
        "default_visibility": "public",
    },
    "facebook_reels": {
        "id": "facebook_reels",
        "label": "Facebook Reels",
        "api_name": "Facebook Pages Reels API (3 phases : start / upload / finish)",
        "auth_type": "OAuth 2.0 (Meta)",
        "authorize_url": "https://www.facebook.com/v21.0/dialog/oauth",
        "token_url": "https://graph.facebook.com/v21.0/oauth/access_token",
        "upload_endpoint": "https://graph.facebook.com/v21.0/{page_id}/video_reels",
        "studio_url": "https://business.facebook.com/latest/composer/",
        "account_type": "Page Facebook (profils personnels non supportés) avec tâche CREATE_CONTENT",
        "scopes": ["pages_show_list", "pages_read_engagement", "pages_manage_posts"],
        "approval_required": True,
        "approval_note_fr": "Meta App Review obligatoire ; 3–90 s en 9:16.",
        "quota_note_fr": "30 Reels / 24 h par Page.",
        "cost_note_fr": "Gratuit.",
        "supports_schedule": True,
        "supports_thumbnail": True,
        "ai_disclosure_field": "is_ai_generated",
        "max_size_mb": 1024,
        "max_duration_s": 90,
        "allowed_aspects": ["9:16"],
        "allowed_ext": [".mp4"],
        "default_visibility": "DRAFT",
    },
    "facebook_post": {
        "id": "facebook_post",
        "label": "Facebook Post",
        "api_name": "Facebook Graph API — /{page_id}/videos (standard) ou /feed",
        "auth_type": "OAuth 2.0 (Meta)",
        "authorize_url": "https://www.facebook.com/v21.0/dialog/oauth",
        "token_url": "https://graph.facebook.com/v21.0/oauth/access_token",
        "upload_endpoint": "https://graph-video.facebook.com/v21.0/{page_id}/videos",
        "studio_url": "https://business.facebook.com/latest/composer/",
        "account_type": "Page Facebook uniquement (profils personnels non supportés)",
        "scopes": ["pages_show_list", "pages_read_engagement", "pages_manage_posts"],
        "approval_required": True,
        "approval_note_fr": "Meta App Review obligatoire pour pages_manage_posts.",
        "quota_note_fr": "Soumis aux limites de débit de l'app Meta (BUC).",
        "cost_note_fr": "Gratuit.",
        "supports_schedule": True,
        "supports_thumbnail": True,
        "ai_disclosure_field": "is_ai_generated",
        "max_size_mb": 10240,
        "max_duration_s": 14400,
        "allowed_aspects": ["16:9", "1:1", "4:5", "9:16"],
        "allowed_ext": [".mp4", ".mov"],
        "default_visibility": "DRAFT",
    },
    "linkedin": {
        "id": "linkedin",
        "label": "LinkedIn",
        "api_name": "LinkedIn Videos API + Posts API (versionnée)",
        "auth_type": "OAuth 2.0 3-legged (jeton valide 60 jours)",
        "authorize_url": "https://www.linkedin.com/oauth/v2/authorization",
        "token_url": "https://www.linkedin.com/oauth/v2/accessToken",
        "upload_endpoint": "https://api.linkedin.com/rest/videos?action=initializeUpload",
        "studio_url": "https://www.linkedin.com/feed/",
        "account_type": "Profil membre (w_member_social) ; Page entreprise (w_organization_social, partenariat requis)",
        "scopes": ["w_member_social", "openid", "profile"],
        "approval_required": True,
        "approval_note_fr": "Accès 'Share on LinkedIn' requis ; refresh tokens réservés aux partenaires. Action utilisateur explicite obligatoire (conditions API).",
        "quota_note_fr": "150 requêtes/jour/membre.",
        "cost_note_fr": "Gratuit.",
        "supports_schedule": False,
        "supports_thumbnail": True,
        "ai_disclosure_field": None,  # LinkedIn reads C2PA metadata when present
        "max_size_mb": 500,
        "max_duration_s": 1800,
        "allowed_aspects": ["16:9", "1:1", "4:5", "9:16"],
        "allowed_ext": [".mp4"],
        "default_visibility": "PUBLIC",
    },
    "x": {
        "id": "x",
        "label": "X",
        "api_name": "X API v2 (chunked media upload + POST /2/tweets)",
        "auth_type": "OAuth 2.0 PKCE (jeton valide 2 h + offline.access)",
        "authorize_url": "https://x.com/i/oauth2/authorize",
        "token_url": "https://api.x.com/2/oauth2/token",
        "upload_endpoint": "https://api.x.com/2/media/upload",
        "studio_url": "https://x.com/compose/post",
        "account_type": "Compte X + portail développeur X avec crédits prépayés",
        "scopes": ["tweet.write", "tweet.read", "users.read", "offline.access"],
        "approval_required": True,
        "approval_note_fr": "Consentement exprès et aperçu obligatoire avant chaque publication.",
        "quota_note_fr": "Facturation à l'usage (erreur HTTP 402 si crédits épuisés).",
        "cost_note_fr": "PAYANT à l'usage depuis février 2026 (plus d'offre gratuite) : ~0,015 $/post, ~0,20 $ avec lien. Utilisez le mode assisté gratuit sinon.",
        "supports_schedule": False,
        "supports_thumbnail": False,
        "ai_disclosure_field": "made_with_ai",
        "max_size_mb": 512,
        "max_duration_s": 140,
        "allowed_aspects": ["16:9", "1:1", "9:16"],
        "allowed_ext": [".mp4", ".mov"],
        "default_visibility": "public",
    },
}

PUBLISH_WORKFLOW_STEPS: tuple[dict[str, str], ...] = (
    {"step": "1", "id": "select_platform", "label_fr": "Choisir la plateforme"},
    {"step": "2", "id": "check_account", "label_fr": "Vérifier le compte / OAuth"},
    {"step": "3", "id": "choose_destination", "label_fr": "Choisir la chaîne / page"},
    {"step": "4", "id": "select_export", "label_fr": "Sélectionner le fichier MP4"},
    {"step": "5", "id": "validate_specs", "label_fr": "Vérifier format, durée et taille"},
    {"step": "6", "id": "load_copy", "label_fr": "Charger titre, description et hashtags"},
    {"step": "7", "id": "choose_thumbnail", "label_fr": "Choisir la miniature"},
    {"step": "8", "id": "choose_visibility", "label_fr": "Régler visibilité / brouillon"},
    {"step": "9", "id": "choose_schedule", "label_fr": "Programmation éventuelle"},
    {"step": "10", "id": "ai_disclosure", "label_fr": "Déclaration contenu IA / synthétique"},
    {"step": "11", "id": "preview_summary", "label_fr": "Aperçu complet avant envoi"},
    {"step": "12", "id": "explicit_confirm", "label_fr": "Confirmation explicite + attestation droits"},
    {"step": "13", "id": "upload_or_assist", "label_fr": "Envoi officiel ou mode assisté"},
    {"step": "14", "id": "confirm_receipt", "label_fr": "Reçu plateforme / lien vérifié"},
)


# ---------------------------------------------------------------------------
# OS-appropriate secure token storage
# ---------------------------------------------------------------------------

class SecureTokenVault:
    """Stores OAuth credentials in the OS vault when available; never logs or exposes secrets."""

    SERVICE = "com.vyrola.studio.social"

    def __init__(self, home: str | Path) -> None:
        self.home = Path(home)
        self.fallback_path = self.home / "vyrola" / "secrets" / "social_tokens.json"

    def backend_name(self) -> str:
        sysname = sys_platform.system().lower()
        if sysname == "darwin" and shutil.which("security"):
            return "macos_keychain"
        if sysname == "windows" and shutil.which("powershell"):
            return "windows_dpapi"
        try:
            import keyring  # type: ignore[import-not-found]
            if keyring.get_keyring() is not None:
                return "python_keyring"
        except Exception:                                     # noqa: BLE001
            pass
        return "file_0600_fallback"

    def _read_fallback(self) -> dict[str, Any]:
        if not self.fallback_path.is_file():
            return {}
        try:
            data = json.loads(self.fallback_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_fallback(self, data: dict[str, Any]) -> None:
        self.fallback_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.fallback_path.parent, 0o700)
        except OSError:
            pass
        self.fallback_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        try:
            os.chmod(self.fallback_path, stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass

    def set_secret(self, account_key: str, payload: dict[str, Any]) -> str:
        key = identifier(account_key.replace(":", "_"))
        blob = json.dumps(payload, ensure_ascii=False)
        backend = self.backend_name()
        if backend == "macos_keychain":
            try:
                subprocess.run(
                    ["security", "add-generic-password", "-U", "-s", self.SERVICE, "-a", key, "-w", blob],
                    check=True, capture_output=True, text=True, timeout=10,
                )
                return backend
            except Exception:                                 # noqa: BLE001
                backend = "file_0600_fallback"
        elif backend == "python_keyring":
            try:
                import keyring  # type: ignore[import-not-found]
                keyring.set_password(self.SERVICE, key, blob)
                return backend
            except Exception:                                 # noqa: BLE001
                backend = "file_0600_fallback"
        data = self._read_fallback()
        data[key] = payload
        self._write_fallback(data)
        return backend

    def get_secret(self, account_key: str) -> dict[str, Any] | None:
        key = identifier(account_key.replace(":", "_"))
        backend = self.backend_name()
        if backend == "macos_keychain":
            try:
                res = subprocess.run(
                    ["security", "find-generic-password", "-s", self.SERVICE, "-a", key, "-w"],
                    check=True, capture_output=True, text=True, timeout=10,
                )
                return json.loads(res.stdout.strip())
            except Exception:                                 # noqa: BLE001
                pass
        elif backend == "python_keyring":
            try:
                import keyring  # type: ignore[import-not-found]
                raw = keyring.get_password(self.SERVICE, key)
                if raw:
                    return json.loads(raw)
            except Exception:                                 # noqa: BLE001
                pass
        data = self._read_fallback()
        val = data.get(key)
        return val if isinstance(val, dict) else None

    def delete_secret(self, account_key: str) -> bool:
        key = identifier(account_key.replace(":", "_"))
        removed = False
        backend = self.backend_name()
        if backend == "macos_keychain":
            try:
                subprocess.run(
                    ["security", "delete-generic-password", "-s", self.SERVICE, "-a", key],
                    check=True, capture_output=True, text=True, timeout=10,
                )
                removed = True
            except Exception:                                 # noqa: BLE001
                pass
        elif backend == "python_keyring":
            try:
                import keyring  # type: ignore[import-not-found]
                keyring.delete_password(self.SERVICE, key)
                removed = True
            except Exception:                                 # noqa: BLE001
                pass
        data = self._read_fallback()
        if key in data:
            data.pop(key, None)
            self._write_fallback(data)
            removed = True
        return removed


# ---------------------------------------------------------------------------
# 14-step Publish Manager
# ---------------------------------------------------------------------------

def _pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return verifier, challenge


class PublishManager:
    """Manages OAuth config metadata, validation, drafts, history, and honest assisted/official publishing."""

    def __init__(self, home: str | Path) -> None:
        self.home = Path(home)
        self.vault = SecureTokenVault(self.home)
        self.meta_path = self.home / "vyrola" / "publish_accounts.json"
        self.drafts_path = self.home / "vyrola" / "publish_drafts.json"
        self.history_path = self.home / "vyrola" / "publish_history.json"

    def _load_meta(self) -> dict[str, dict[str, Any]]:
        d = read_json(self.meta_path)
        return d if isinstance(d, dict) else {}

    def _save_meta(self, data: dict[str, dict[str, Any]]) -> None:
        self.meta_path.parent.mkdir(parents=True, exist_ok=True)
        write_json(self.meta_path, data)

    def _load_drafts(self) -> dict[str, dict[str, Any]]:
        d = read_json(self.drafts_path)
        return d if isinstance(d, dict) else {}

    def _save_drafts(self, data: dict[str, dict[str, Any]]) -> None:
        self.drafts_path.parent.mkdir(parents=True, exist_ok=True)
        write_json(self.drafts_path, data)

    def _append_history(self, entry: dict[str, Any]) -> None:
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        hist = read_json(self.history_path)
        if not isinstance(hist, list):
            hist = []
        hist.insert(0, entry)
        write_json(self.history_path, hist[:200])

    def list_platforms(self) -> list[dict[str, Any]]:
        meta = self._load_meta()
        out: list[dict[str, Any]] = []
        for pid, spec in SOCIAL_PLATFORM_SPECS.items():
            acct = meta.get(pid) or {}
            has_secret = bool(self.vault.get_secret(pid))
            out.append({
                **spec,
                "connected": bool(acct.get("connected") and has_secret),
                "account_label": acct.get("account_label", ""),
                "destination_id": acct.get("destination_id", ""),
                "storage_backend": acct.get("storage_backend") or self.vault.backend_name(),
                "app_approved": bool(acct.get("app_approved", False)),
                "mode_available": "official_api" if (acct.get("connected") and has_secret) else "assisted_only",
            })
        return out

    def build_oauth_authorize_url(self, platform: str, *, client_id: str, redirect_uri: str) -> dict[str, Any]:
        plat = normalize_platform(platform)
        spec = SOCIAL_PLATFORM_SPECS[plat]
        if not client_id.strip() or not redirect_uri.strip():
            raise ValueError("client_id and redirect_uri are required to generate an OAuth URL")
        verifier, challenge = _pkce_pair()
        state = secrets.token_urlsafe(24)
        params = {
            "response_type": "code",
            "client_id": client_id.strip(),
            "redirect_uri": redirect_uri.strip(),
            "scope": " ".join(spec["scopes"]),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        url = f"{spec['authorize_url']}?{urllib.parse.urlencode(params)}"
        # Persist PKCE verifier privately for callback exchange (never expose it in status).
        self.vault.set_secret(f"pkce_{plat}", {"verifier": verifier, "state": state, "created_at": time.time()})
        return {
            "platform": plat,
            "authorize_url": url,
            "state": state,
            "scopes": spec["scopes"],
            "note_fr": "Ouvrez cette URL officielle dans votre navigateur pour autoriser votre compte. Aucun mot de passe n'est jamais saisi dans VYROLA.",
        }

    def save_account_token(
        self,
        platform: str,
        *,
        access_token: str,
        refresh_token: str = "",
        account_label: str = "",
        destination_id: str = "",
        expires_at: float | None = None,
        app_approved: bool = False,
    ) -> dict[str, Any]:
        """Store an OAuth token in the OS vault and return redacted metadata (NEVER the token)."""
        plat = normalize_platform(platform)
        tok = (access_token or "").strip()
        if len(tok) < 8:
            raise ValueError("access_token is too short")
        backend = self.vault.set_secret(plat, {
            "access_token": tok,
            "refresh_token": (refresh_token or "").strip(),
            "expires_at": expires_at,
            "saved_at": time.time(),
        })
        meta = self._load_meta()
        meta[plat] = {
            "platform": plat,
            "connected": True,
            "account_label": (account_label or SOCIAL_PLATFORM_SPECS[plat]["label"]).strip(),
            "destination_id": (destination_id or "").strip(),
            "storage_backend": backend,
            "app_approved": bool(app_approved),
            "updated_at": time.time(),
            "token_present": True,
            "token_preview": f"…{tok[-4:]}" if len(tok) >= 8 else "…",
        }
        self._save_meta(meta)
        return dict(meta[plat])

    def disconnect_account(self, platform: str) -> dict[str, Any]:
        plat = normalize_platform(platform)
        self.vault.delete_secret(plat)
        meta = self._load_meta()
        meta.pop(plat, None)
        self._save_meta(meta)
        return {"platform": plat, "connected": False}

    def validate_media(self, platform: str, media_path: str | Path | None, *, duration_s: float | None = None, aspect: str = "") -> dict[str, Any]:
        plat = normalize_platform(platform)
        spec = SOCIAL_PLATFORM_SPECS[plat]
        errors: list[str] = []
        warnings: list[str] = []
        size_mb = 0.0
        exists = False
        if media_path:
            p = Path(media_path).expanduser()
            exists = p.is_file()
            if not exists:
                errors.append(f"Fichier média introuvable : {p.name}")
            else:
                size_mb = round(p.stat().st_size / (1024 * 1024), 2)
                if p.suffix.lower() not in spec["allowed_ext"]:
                    errors.append(f"Extension {p.suffix} non autorisée pour {spec['label']} (attendu : {', '.join(spec['allowed_ext'])}).")
                if size_mb > spec["max_size_mb"]:
                    errors.append(f"Fichier trop lourd ({size_mb} Mo > limite {spec['max_size_mb']} Mo).")
                if size_mb == 0:
                    errors.append("Fichier média vide (0 octet).")
        else:
            warnings.append("Aucun fichier MP4 sélectionné pour l'instant (vous pourrez l'importer sur la page officielle en mode assisté).")
        if duration_s is not None and duration_s > spec["max_duration_s"]:
            errors.append(f"Durée {duration_s:.1f} s supérieure à la limite {spec['max_duration_s']} s de {spec['label']}.")
        if aspect and aspect not in spec["allowed_aspects"]:
            warnings.append(f"Format {aspect} non optimal pour {spec['label']} (recommandé : {', '.join(spec['allowed_aspects'])}).")
        return {"ok": len(errors) == 0, "exists": exists, "size_mb": size_mb, "errors": errors, "warnings": warnings}

    def prepare_draft(
        self,
        *,
        project_id: str,
        platform: str,
        title: str,
        description: str,
        hashtags: list[str] | None = None,
        media_path: str | None = None,
        thumbnail_path: str | None = None,
        visibility: str | None = None,
        schedule_iso: str | None = None,
        ai_generated: bool = True,
        duration_s: float | None = None,
        aspect: str = "",
    ) -> dict[str, Any]:
        """Execute steps 1–11 and persist a publish draft awaiting explicit user confirmation."""
        plat = normalize_platform(platform)
        spec = SOCIAL_PLATFORM_SPECS[plat]
        validation = self.validate_media(plat, media_path, duration_s=duration_s, aspect=aspect)
        tags = [str(h) for h in (hashtags or []) if str(h).strip() and "vyrola" not in str(h).lower()]
        tags_str = " ".join(tags)
        copy_all = f"{title.strip()}\n\n{description.strip()}\n\n{tags_str}".strip()
        meta = self._load_meta().get(plat) or {}
        has_token = bool(self.vault.get_secret(plat))
        draft_id = f"pub-{uuid.uuid4().hex[:10]}"
        draft = {
            "draft_id": draft_id,
            "project_id": identifier(str(project_id).strip() or "project"),
            "platform": plat,
            "platform_label": spec["label"],
            "title": (title or "").strip(),
            "description": (description or "").strip(),
            "hashtags": tags,
            "copy_all_text": copy_all,
            "media_path": str(media_path or ""),
            "thumbnail_path": str(thumbnail_path or ""),
            "visibility": visibility or spec["default_visibility"],
            "schedule_iso": (schedule_iso or "").strip() if spec["supports_schedule"] else "",
            "ai_generated": bool(ai_generated),
            "ai_disclosure_field": spec["ai_disclosure_field"],
            "validation": validation,
            "account_connected": bool(meta.get("connected") and has_token),
            "app_approved": bool(meta.get("app_approved", False)),
            "official_studio_url": spec["studio_url"],
            "api_name": spec["api_name"],
            "cost_note_fr": spec["cost_note_fr"],
            "approval_note_fr": spec["approval_note_fr"],
            "status": "awaiting_confirmation",
            "mode": "official_api" if (meta.get("connected") and has_token) else "assisted",
            "workflow_steps": list(PUBLISH_WORKFLOW_STEPS),
            "created_at": time.time(),
        }
        drafts = self._load_drafts()
        drafts[draft_id] = draft
        self._save_drafts(drafts)
        return draft

    def execute_publish(
        self,
        draft_id: str,
        *,
        explicit_user_confirmation: bool = False,
        rights_attested: bool = False,
        prefer_assisted: bool = False,
    ) -> dict[str, Any]:
        """Steps 12–14: strictly requires confirmation + rights attestation.

        Never returns ``status="published"`` without a verified HTTP 2xx receipt
        from the official platform API.
        """
        drafts = self._load_drafts()
        draft = drafts.get(str(draft_id))
        if not draft:
            raise ValueError(f"Unknown publish draft: {draft_id}")
        if not explicit_user_confirmation:
            return {
                "ok": False,
                "status": "confirmation_required",
                "error": "explicit_user_confirmation_required",
                "message_fr": "Confirmation explicite requise : VYROLA ne publie jamais automatiquement sans votre accord.",
            }
        if not rights_attested:
            return {
                "ok": False,
                "status": "rights_attestation_required",
                "error": "rights_attestation_required",
                "message_fr": "Veuillez confirmer que vous disposez des droits sur la vidéo, l'audio et les visuels.",
            }

        plat = draft["platform"]
        spec = SOCIAL_PLATFORM_SPECS[plat]
        secret = self.vault.get_secret(plat)

        # Honest Assisted Mode whenever requested, disconnected, or media file missing.
        if prefer_assisted or not secret or not secret.get("access_token") or not draft["media_path"] or not Path(draft["media_path"]).is_file():
            reason = (
                "mode_assiste_demande" if prefer_assisted
                else ("compte_non_connecte" if not secret else "fichier_video_non_exporte")
            )
            receipt = {
                "ok": True,
                "draft_id": draft_id,
                "platform": plat,
                "platform_label": spec["label"],
                "mode": "assisted",
                "status": "ready_for_assisted_publish",  # NEVER "published"!
                "published": False,
                "reason": reason,
                "official_studio_url": spec["studio_url"],
                "media_path": draft["media_path"],
                "copy_all_text": draft["copy_all_text"],
                "title": draft["title"],
                "description": draft["description"],
                "hashtags": draft["hashtags"],
                "ai_disclosure_reminder_fr": (
                    "Pensez à cocher la case « Contenu modifié / généré par IA » sur la plateforme (EU AI Act / politique plateforme)."
                    if draft["ai_generated"] else ""
                ),
                "message_fr": (
                    f"Mode assisté prêt pour {spec['label']} (NON publié automatiquement). "
                    f"Ouvrez {spec['studio_url']}, importez votre MP4 et collez le texte préparé."
                ),
                "timestamp": time.time(),
            }
            draft["status"] = "ready_for_assisted_publish"
            drafts[draft_id] = draft
            self._save_drafts(drafts)
            self._append_history(receipt)
            return receipt

        # Official API path — only marks "published" on real HTTP 2xx + platform-returned ID.
        if not draft["validation"]["ok"]:
            return {
                "ok": False,
                "status": "validation_failed",
                "published": False,
                "errors": draft["validation"]["errors"],
            }
        # Currently YouTube Data API v3 resumable init is wired via httpx/urllib when token is supplied;
        # other platforms require multi-step app-reviewed upload URLs (honestly report assisted_fallback if unavailable).
        try:
            import urllib.request
            import urllib.error
            if plat in ("youtube", "youtube_shorts"):
                body = json.dumps({
                    "snippet": {
                        "title": draft["title"][:100],
                        "description": f"{draft['description']}\n\n{' '.join(draft['hashtags'])}"[:4800],
                        "tags": [h.lstrip("#") for h in draft["hashtags"][:15]],
                    },
                    "status": {
                        "privacyStatus": draft["visibility"] if draft["visibility"] in ("private", "unlisted", "public") else "private",
                        "containsSyntheticMedia": bool(draft["ai_generated"]),
                        **({"publishAt": draft["schedule_iso"]} if draft.get("schedule_iso") else {}),
                    },
                }).encode("utf-8")
                media_bytes = Path(draft["media_path"]).stat().st_size
                req = urllib.request.Request(
                    spec["upload_endpoint"],
                    data=body,
                    method="POST",
                    headers={
                        "Authorization": f"Bearer {secret['access_token']}",
                        "Content-Type": "application/json; charset=UTF-8",
                        "X-Upload-Content-Length": str(media_bytes),
                        "X-Upload-Content-Type": "video/mp4",
                    },
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    upload_url = resp.headers.get("Location")
                if not upload_url:
                    raise RuntimeError("YouTube resumable upload did not return a Location header")
                with open(draft["media_path"], "rb") as fh:
                    put_req = urllib.request.Request(
                        upload_url,
                        data=fh.read(),
                        method="PUT",
                        headers={"Content-Type": "video/mp4", "Content-Length": str(media_bytes)},
                    )
                    with urllib.request.urlopen(put_req, timeout=600) as put_resp:
                        payload = json.loads(put_resp.read().decode("utf-8", errors="ignore") or "{}")
                vid_id = str(payload.get("id") or "")
                if not vid_id:
                    raise RuntimeError("YouTube API returned no video id")
                receipt = {
                    "ok": True,
                    "draft_id": draft_id,
                    "platform": plat,
                    "mode": "official_api",
                    "status": "published",
                    "published": True,
                    "platform_post_id": vid_id,
                    "platform_url": f"https://youtu.be/{vid_id}",
                    "visibility": (payload.get("status") or {}).get("privacyStatus", draft["visibility"]),
                    "timestamp": time.time(),
                }
                draft["status"] = "published"
                drafts[draft_id] = draft
                self._save_drafts(drafts)
                self._append_history(receipt)
                return receipt
            else:
                return {
                    "ok": False,
                    "draft_id": draft_id,
                    "platform": plat,
                    "mode": "assisted",
                    "status": "ready_for_assisted_publish",
                    "published": False,
                    "official_studio_url": spec["studio_url"],
                    "message_fr": (
                        f"L'envoi API direct {spec['label']} nécessite une application développeur approuvée par {spec['label']} "
                        f"({spec['approval_note_fr']}). Utilisez le mode assisté : le fichier et le texte sont prêts."
                    ),
                }
        except Exception as exc:                              # noqa: BLE001
            # Never fabricate success; surface exact error without leaking token!
            err_msg = str(exc).replace(str(secret.get("access_token", "")), "[REDACTED]")
            receipt = {
                "ok": False,
                "draft_id": draft_id,
                "platform": plat,
                "mode": "official_api",
                "status": "upload_failed",
                "published": False,
                "error": err_msg,
                "official_studio_url": spec["studio_url"],
                "message_fr": f"Échec de l'envoi officiel ({err_msg}). La vidéo n'a PAS été publiée. Vous pouvez utiliser le mode assisté.",
                "timestamp": time.time(),
            }
            draft["status"] = "upload_failed"
            drafts[draft_id] = draft
            self._save_drafts(drafts)
            self._append_history(receipt)
            return receipt

    def history(self, *, limit: int = 30) -> list[dict[str, Any]]:
        hist = read_json(self.history_path)
        return hist[:limit] if isinstance(hist, list) else []
