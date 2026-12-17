"""MAGIC TEXT & BRAND ACCURACY — exact spelling guard, crisp overlays & device mockups.

Solves two real bugs:
1. LLM/prompt rewriting mangling brand names (e.g. ``SITEVORYX`` → ``VORYX`` or
   ``SITEVORIX``). ``extract_protected_terms`` & ``enforce_exact_terms`` keep
   every brand/product name verbatim.
2. AI video diffusion generating garbled letters on screens, titles, or prices.
   ``sanitize_video_prompt_for_clean_text`` keeps the diffusion prompt free of
   in-video text requests while ``render_text_overlay``, ``render_screen_mockup``,
   and ``apply_overlays_ffmpeg`` composite razor-sharp Pillow RGBA overlays &
   perspective-warped real website screenshots via FFmpeg.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Common short ALL-CAPS words that are NOT brand names.
_STOP_UPPER = {
    "AI", "IA", "HD", "4K", "8K", "FR", "EN", "EU", "UE", "US", "UK", "TV",
    "FPS", "MP4", "PNG", "JPG", "SVG", "PDF", "CTA", "URL", "SEO", "API",
    "RAM", "GPU", "CPU", "SSD", "MAC", "IOS", "PC", "OK", "NO", "UN", "DE",
    "LA", "LE", "LES", "DES", "ET", "OU", "POUR", "AVEC", "SANS", "SUR",
    "THE", "AND", "FOR", "WITH", "NOT", "V2V", "T2V", "I2V", "T2I", "TTS",
}

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/SFNS.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FONT_CANDIDATES:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, max(10, int(size)))
            except OSError:
                continue
    return ImageFont.load_default()


def extract_protected_terms(text: str, *, extra_terms: list[str] | None = None) -> list[str]:
    """Identify ALL-CAPS brands (>= 4 chars), CamelCase names, and quoted terms."""
    found: list[str] = []
    seen_low: set[str] = set()

    def _add(tok: str) -> None:
        t = tok.strip(".,;:!?()[]{}'\"«»—-")
        if len(t) < 2:
            return
        if t.upper() in _STOP_UPPER:
            return
        low = t.lower()
        if low not in seen_low:
            seen_low.add(low)
            found.append(t)

    for t in extra_terms or []:
        _add(t)
    for m in re.findall(r"«([^»]{2,40})»|\"([^\"]{2,40})\"", text or ""):
        _add(m[0] or m[1])
    for m in re.findall(r"\b[A-Z][A-Z0-9]{3,}\b", text or ""):
        _add(m)
    for m in re.findall(r"\b[A-Z][a-z]+[A-Z][A-Za-z0-9]*\b", text or ""):
        _add(m)
    return found


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def enforce_exact_terms(text: str, protected_terms: list[str]) -> str:
    """Restore exact brand spelling if truncated or misspelled (e.g. ``VORYX`` → ``SITEVORYX``)."""
    if not text or not protected_terms:
        return text
    result = text
    # Sort longest first so shorter words do not partially override longer brands.
    for term in sorted({t.strip() for t in protected_terms if t and len(t.strip()) >= 4}, key=len, reverse=True):
        t_low = term.lower()
        # 1. Exact case-insensitive match → fix casing.
        result = re.sub(rf"\b{re.escape(term)}\b", term, result, flags=re.IGNORECASE)

        # 2. Check standalone word tokens for truncation (suffix/prefix >= 4 chars) or small typo.
        def _repl(match: re.Match) -> str:
            tok = match.group(0)
            low = tok.lower()
            if low == t_low:
                return term
            if len(low) < 4 or low in {s.lower() for s in _STOP_UPPER}:
                return tok
            # Only repair lookalike tokens (never ordinary short French/English words like "site").
            if low in ("site", "sites", "video", "studio", "magic", "turbo", "auto", "mode", "pro"):
                return tok
            # Suffix truncation (e.g. VORYX for SITEVORYX) when suffix is >= 5 chars and >= half length.
            if len(low) >= 5 and len(low) >= len(t_low) * 0.5 and (t_low.endswith(low) or t_low.startswith(low)):
                return term
            # Small edit distance (<= 1 for len <= 6, <= 2 for len >= 7) sharing first letter or >= 4-char core.
            max_dist = 2 if len(t_low) >= 7 else 1
            if abs(len(low) - len(t_low)) <= max_dist and _levenshtein(low, t_low) <= max_dist:
                if low[0] == t_low[0] or low[-3:] == t_low[-3:]:
                    return term
            return tok

        result = re.sub(r"\b[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9]{3,}\b", _repl, result)
    return result


def check_brand_accuracy(text: str, required_terms: list[str]) -> dict[str, Any]:
    """Verify every required term appears verbatim and flag any mangled variant."""
    missing = [t for t in required_terms if t and t not in (text or "")]
    repaired = enforce_exact_terms(text or "", required_terms)
    still_missing = [t for t in required_terms if t and t not in repaired]
    return {
        "ok": len(missing) == 0,
        "missing": missing,
        "corrected": repaired,
        "changed": repaired != (text or ""),
        "still_missing": still_missing,
    }


def sanitize_video_prompt_for_clean_text(prompt: str, overlay_texts: list[str] | None = None) -> dict[str, Any]:
    """Keep AI video diffusion prompts free of garbled-text generation requests."""
    cleaned = (prompt or "").strip()
    extracted = list(overlay_texts or [])
    for m in re.findall(r"(?:text|title|slogan|headline|CTA|affiche|écrit)\s*[:=]\s*[\"«]([^\"»]+)[\"»]", cleaned, flags=re.IGNORECASE):
        if m not in extracted:
            extracted.append(m)
    cleaned = re.sub(r"(?:with\s+)?(?:the\s+)?(?:text|title|slogan|headline|words|letters)\s*[:=]?\s*[\"«][^\"»]+[\"»]", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;-")
    guard = "clean unbranded surfaces, no garbled text, no random letters, no watermark"
    if guard not in cleaned.lower():
        cleaned = f"{cleaned}, {guard}" if cleaned else guard
    return {"video_prompt": cleaned, "overlay_texts": extracted}


def _wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> list[str]:
    words = (text or "").split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), cand, font=font)
        if bbox[2] - bbox[0] <= max_width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def render_text_overlay(
    output_path: str | Path,
    width: int,
    height: int,
    *,
    brand: str = "",
    title: str = "",
    subtitle: str = "",
    price: str = "",
    cta: str = "",
    logo_path: str | Path | None = None,
    position: str = "bottom",
    accent_rgb: tuple[int, int, int] = (239, 26, 45),
) -> Path:
    """Render a razor-sharp transparent RGBA PNG overlay (never blurred by AI)."""
    w, h = max(320, int(width)), max(320, int(height))
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    short = min(w, h)
    margin = max(28, int(short * 0.06))
    max_tw = w - margin * 2 - 48

    f_brand = _load_font(int(short * 0.036))
    f_title = _load_font(int(short * 0.062))
    f_sub = _load_font(int(short * 0.036))
    f_cta = _load_font(int(short * 0.038))

    # Measure vertical block height
    pad_x, pad_y = 28, 22
    gap = max(10, int(short * 0.018))
    title_lines = _wrap_lines(draw, title, f_title, max_tw) if title else []
    sub_lines = _wrap_lines(draw, subtitle, f_sub, max_tw) if subtitle else []

    def _line_h(font: Any) -> int:
        bb = draw.textbbox((0, 0), "AgÉy", font=font)
        return (bb[3] - bb[1]) + 6

    block_h = pad_y * 2
    if brand or price:
        block_h += _line_h(f_brand) + 12 + gap
    if title_lines:
        block_h += len(title_lines) * _line_h(f_title) + gap
    if sub_lines:
        block_h += len(sub_lines) * _line_h(f_sub) + gap
    if cta:
        block_h += _line_h(f_cta) + 22

    if position == "top":
        y0 = margin
    elif position == "center":
        y0 = max(margin, (h - block_h) // 2)
    else:
        y0 = max(margin, h - block_h - margin)

    # Glass card container
    card_box = [margin, y0, w - margin, y0 + block_h]
    draw.rounded_rectangle(card_box, radius=20, fill=(10, 12, 16, 205), outline=(255, 255, 255, 42), width=2)
    # Left electric-red accent bar
    draw.rounded_rectangle([margin, y0 + 14, margin + 7, y0 + block_h - 14], radius=4, fill=(*accent_rgb, 255))

    cy = y0 + pad_y
    cx = margin + pad_x + 8

    if brand or price:
        if brand:
            bb = draw.textbbox((0, 0), brand, font=f_brand)
            pw = (bb[2] - bb[0]) + 24
            ph = _line_h(f_brand) + 8
            draw.rounded_rectangle([cx, cy, cx + pw, cy + ph], radius=ph // 2, fill=(*accent_rgb, 240))
            draw.text((cx + 12, cy + 4), brand, font=f_brand, fill=(255, 255, 255, 255))
        if price:
            bb = draw.textbbox((0, 0), price, font=f_brand)
            pw = (bb[2] - bb[0]) + 24
            ph = _line_h(f_brand) + 8
            px = w - margin - pad_x - pw
            draw.rounded_rectangle([px, cy, px + pw, cy + ph], radius=ph // 2,
                                   fill=(255, 255, 255, 28), outline=(255, 255, 255, 90), width=1)
            draw.text((px + 12, cy + 4), price, font=f_brand, fill=(255, 255, 255, 255))
        cy += _line_h(f_brand) + 12 + gap

    for ln in title_lines:
        draw.text((cx, cy), ln, font=f_title, fill=(255, 255, 255, 255))
        cy += _line_h(f_title)
    if title_lines:
        cy += gap

    for ln in sub_lines:
        draw.text((cx, cy), ln, font=f_sub, fill=(224, 228, 236, 245))
        cy += _line_h(f_sub)
    if sub_lines:
        cy += gap

    if cta:
        bb = draw.textbbox((0, 0), cta, font=f_cta)
        cw = (bb[2] - bb[0]) + 34
        ch = _line_h(f_cta) + 16
        draw.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=12, fill=(*accent_rgb, 255))
        draw.text((cx + 17, cy + 8), cta, font=f_cta, fill=(255, 255, 255, 255))

    if logo_path and Path(logo_path).is_file():
        try:
            logo = Image.open(logo_path).convert("RGBA")
            lh = max(36, int(short * 0.08))
            lw = int(logo.width * lh / max(1, logo.height))
            logo = logo.resize((lw, lh), Image.Resampling.LANCZOS)
            canvas.alpha_composite(logo, (w - margin - lw, margin))
        except OSError:
            pass

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, format="PNG")
    return out


def _solve_perspective_coeffs(src_pts: list[tuple[float, float]], dst_pts: list[tuple[float, float]]) -> list[float]:
    """Solve the 8-coefficient PIL perspective homography (pure Python Gaussian elimination)."""
    matrix: list[list[float]] = []
    for (x, y), (u, v) in zip(dst_pts, src_pts):
        matrix.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y, u])
        matrix.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y, v])
    n = 8
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(matrix[r][col]))
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        div = matrix[col][col] or 1e-12
        for j in range(col, n + 1):
            matrix[col][j] /= div
        for r in range(n):
            if r == col:
                continue
            factor = matrix[r][col]
            for j in range(col, n + 1):
                matrix[r][j] -= factor * matrix[col][j]
    return [matrix[i][n] for i in range(n)]


def render_screen_mockup(
    screenshot_path: str | Path,
    output_path: str | Path,
    width: int = 1080,
    height: int = 1920,
    *,
    device: str = "laptop",
    tilt: float = 0.05,
    bg_rgb: tuple[int, int, int] = (11, 13, 18),
    accent_rgb: tuple[int, int, int] = (239, 26, 45),
) -> Path:
    """Composite a real screenshot cleanly into a perspective laptop or smartphone frame."""
    w, h = max(320, int(width)), max(320, int(height))
    canvas = Image.new("RGBA", (w, h), (*bg_rgb, 255))
    # Subtle radial red studio glow behind device
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([int(w * 0.12), int(h * 0.18), int(w * 0.88), int(h * 0.68)], fill=(*accent_rgb, 55))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(30, min(w, h) // 10)))
    canvas.alpha_composite(glow)

    shot = Image.open(screenshot_path).convert("RGBA")
    if device == "phone":
        fw = int(min(w * 0.62, h * 0.34))
        fh = int(fw * 1.95)
    else:
        fw = int(min(w * 0.82, h * 1.05))
        fh = int(fw * 0.62)

    bezel = max(12, fw // 30)
    frame = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    fd.rounded_rectangle([0, 0, fw - 1, fh - 1], radius=max(16, bezel * 2),
                         fill=(20, 22, 28, 255), outline=(120, 128, 142, 160), width=3)
    sw, sh = fw - bezel * 2, fh - bezel * 2
    shot_fit = shot.resize((sw, sh), Image.Resampling.LANCZOS)
    frame.paste(shot_fit, (bezel, bezel))

    if abs(tilt) > 0.002:
        dx = int(fh * tilt * 0.6)
        dy = int(fh * tilt)
        src = [(0.0, 0.0), (float(fw), 0.0), (float(fw), float(fh)), (0.0, float(fh))]
        dst = [(float(dx), float(dy)), (float(fw), 0.0), (float(fw), float(fh)), (float(dx), float(fh - dy))]
        coeffs = _solve_perspective_coeffs(src, dst)
        frame = frame.transform((fw, fh), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC)

    px = (w - fw) // 2
    py = int((h - fh) * 0.38)
    canvas.alpha_composite(frame, (px, py))

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out, format="PNG")
    return out


def apply_overlays_ffmpeg(
    video_in: str | Path,
    overlays: list[dict[str, Any]],
    video_out: str | Path,
    *,
    timeout: float = 300.0,
) -> Path:
    """Apply timed RGBA PNG overlays onto an MP4 via FFmpeg ``overlay`` filter."""
    from .video_engines.ffmpeg_motion import _ffmpeg
    valid = [o for o in (overlays or []) if o.get("path") and Path(o["path"]).is_file()]
    vin = Path(video_in)
    vout = Path(video_out)
    vout.parent.mkdir(parents=True, exist_ok=True)
    if not valid:
        import shutil
        if vin.resolve() != vout.resolve():
            shutil.copy2(vin, vout)
        return vout

    cmd = [_ffmpeg(), "-nostdin", "-y", "-v", "error", "-i", str(vin)]
    for o in valid:
        cmd += ["-i", str(o["path"])]
    filters = []
    cur = "[0:v]"
    for i, o in enumerate(valid, 1):
        start = float(o.get("start", 0.0) or 0.0)
        end = o.get("end")
        enable = f":enable='between(t,{start:.3f},{float(end):.3f})'" if end is not None else f":enable='gte(t,{start:.3f})'"
        nxt = f"[v{i}]"
        filters.append(f"{cur}[{i}:v]overlay=0:0:eof_action=repeat{enable}{nxt}")
        cur = nxt
    cmd += ["-filter_complex", ";".join(filters), "-map", cur, "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "copy", str(vout)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if res.returncode != 0 or not vout.is_file():
        raise ValueError(f"FFmpeg overlay failed: {res.stderr.strip()[:300]}")
    return vout
