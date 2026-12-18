"""Watermark / creator-signature overlay generator (text or logo, 5 modes).

Supports:
- ``fixed`` — static corner/center placement (``top_left``, ``top_right``,
  ``bottom_left``, ``bottom_right``, ``center``).
- ``dynamic`` — cycles smoothly across the 4 corners every ``interval_s``.
- ``random`` — deterministic seeded corner hops every ``interval_s`` (reproducible).
- ``floating`` — slow smooth diagonal/sinusoidal drift staying inside safe margins.
- ``smart`` — analyzes sampled video frames with Pillow edge/variance detection
  to place the watermark in the quietest, least visually cluttered corner.

Renders crisp RGBA PNGs via Pillow (logo image or text with subtle drop shadow)
and outputs FFmpeg ``filter_complex`` overlay expressions.
"""
from __future__ import annotations

import hashlib
import random
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

WATERMARK_MODES = ("fixed", "dynamic", "random", "floating", "smart")
POSITIONS = ("top_left", "top_right", "bottom_left", "bottom_right", "center")


def _load_font(size_px: int) -> ImageFont.ImageFont:
    for candidate in (
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSDisplay.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        p = Path(candidate)
        if p.is_file():
            try:
                return ImageFont.truetype(str(p), max(12, size_px))
            except OSError:
                pass
    return ImageFont.load_default()


ALLOWED_LOGO_EXTENSIONS = (".png", ".svg", ".webp", ".jpg", ".jpeg")


def _rasterize_svg_logo(svg_path: Path, out_png: Path, *, max_dim: int = 1024) -> Path:
    """Convert an SVG logo to transparent PNG via cairosvg / rsvg-convert / inkscape / macOS qlmanage."""
    import shutil as _shutil
    import subprocess as _subprocess

    out_png.parent.mkdir(parents=True, exist_ok=True)
    try:
        import cairosvg  # type: ignore[import-not-found]
        cairosvg.svg2png(url=str(svg_path), write_to=str(out_png), output_width=max_dim)
        if out_png.is_file() and out_png.stat().st_size > 0:
            return out_png
    except Exception:                                         # noqa: BLE001
        pass
    for bin_name, args_fn in (
        ("rsvg-convert", lambda b: [b, "-w", str(max_dim), "-f", "png", "-o", str(out_png), str(svg_path)]),
        ("inkscape", lambda b: [b, str(svg_path), "--export-type=png", f"--export-width={max_dim}", f"--export-filename={out_png}"]),
    ):
        exe = _shutil.which(bin_name)
        if exe:
            try:
                _subprocess.run(args_fn(exe), check=True, capture_output=True, timeout=20)
                if out_png.is_file() and out_png.stat().st_size > 0:
                    return out_png
            except Exception:                                 # noqa: BLE001
                pass
    ql = _shutil.which("qlmanage")
    if ql:
        try:
            _subprocess.run([ql, "-t", "-s", str(max_dim), "-o", str(out_png.parent), str(svg_path)], check=True, capture_output=True, timeout=15)
            ql_out = out_png.parent / f"{svg_path.name}.png"
            if ql_out.is_file() and ql_out.stat().st_size > 0:
                ql_out.replace(out_png)
                return out_png
        except Exception:                                     # noqa: BLE001
            pass
    raise ValueError(
        "Impossible de convertir le logo SVG sur cette machine (installez cairosvg ou librsvg, ou importez le logo en PNG/JPG/WebP)."
    )


def render_watermark_png(
    output_png: str | Path,
    *,
    video_width: int = 1280,
    video_height: int = 720,
    text: str = "",
    logo_path: str | Path | None = None,
    size_pct: float = 12.0,
    opacity: float = 0.72,
    rotation: float = 0.0,
) -> tuple[Path, int, int]:
    """Create an RGBA PNG stamp (from ``logo_path`` or ``text``) sized to ``size_pct`` of video width."""
    out = Path(output_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    target_w = max(48, min(int(video_width * 0.65), int(video_width * max(3.0, min(45.0, float(size_pct))) / 100.0)))
    alpha_scale = max(0.05, min(1.0, float(opacity)))

    lp = Path(logo_path).expanduser() if logo_path else None
    if lp and lp.is_file() and lp.suffix.lower() == ".svg":
        lp = _rasterize_svg_logo(lp, out.parent / f"{out.stem}-svg.png", max_dim=max(256, target_w * 2))
    if lp and lp.is_file() and lp.suffix.lower() in (".png", ".webp", ".jpg", ".jpeg"):
        with Image.open(lp) as im:
            rgba = im.convert("RGBA")
            scale = target_w / max(1, rgba.width)
            new_h = max(16, int(round(rgba.height * scale)))
            stamp = rgba.resize((target_w, new_h), Image.Resampling.LANCZOS)
    else:
        label = (text or "").strip()
        if not label:
            raise ValueError("Watermark requires either text or a valid PNG/SVG/WebP/JPG logo file.")
        font_px = max(16, int(round(target_w / max(4, len(label) * 0.58))))
        font = _load_font(font_px)
        probe = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        draw = ImageDraw.Draw(probe)
        bbox = draw.textbbox((0, 0), label, font=font)
        tw = max(16, bbox[2] - bbox[0])
        th = max(16, bbox[3] - bbox[1])
        pad = max(8, font_px // 4)
        stamp = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
        sd = ImageDraw.Draw(stamp)
        # Subtle soft drop shadow for legibility on both light and dark footage.
        sd.text((pad + 2 - bbox[0], pad + 2 - bbox[1]), label, font=font, fill=(0, 0, 0, 185))
        sd.text((pad - bbox[0], pad - bbox[1]), label, font=font, fill=(255, 255, 255, 245))
        if stamp.width > target_w * 1.4:
            scale = (target_w * 1.4) / stamp.width
            stamp = stamp.resize((int(stamp.width * scale), max(16, int(stamp.height * scale))), Image.Resampling.LANCZOS)

    if abs(float(rotation or 0.0)) > 0.5:
        stamp = stamp.rotate(float(rotation), expand=True, resample=Image.Resampling.BICUBIC)

    # Apply requested opacity to the alpha channel only.
    r, g, b, a = stamp.split()
    a = a.point(lambda px: int(round(px * alpha_scale)))
    stamp = Image.merge("RGBA", (r, g, b, a))
    stamp.save(out, format="PNG")
    return out, stamp.width, stamp.height


def _corner_xy(pos: str, vw: int, vh: int, sw: int, sh: int, margin: int) -> tuple[int, int]:
    m = max(4, min(margin, min(vw, vh) // 4))
    if pos == "top_left":
        return m, m
    if pos == "top_right":
        return max(m, vw - sw - m), m
    if pos == "bottom_left":
        return m, max(m, vh - sh - m)
    if pos == "center":
        return max(0, (vw - sw) // 2), max(0, (vh - sh) // 2)
    return max(m, vw - sw - m), max(m, vh - sh - m)


def detect_quietest_corner(video_path: str | Path, *, ffmpeg: str = "ffmpeg") -> str:
    """Sample up to 3 frames and pick the corner with lowest visual edge energy."""
    import numpy as np
    from .export import resolve_ffmpeg

    exe = resolve_ffmpeg(ffmpeg)
    with tempfile.TemporaryDirectory(prefix="vyrola-wm-smart-") as td:
        pattern = str(Path(td) / "f%02d.png")
        subprocess.run(
            [exe, "-nostdin", "-y", "-v", "error", "-i", str(video_path),
             "-vf", "fps=1,scale=320:-2", "-frames:v", "3", pattern],
            capture_output=True, text=True, timeout=60,
        )
        frames = sorted(Path(td).glob("f*.png"))
        if not frames:
            return "bottom_right"
        scores = {"top_left": 0.0, "top_right": 0.0, "bottom_left": 0.0, "bottom_right": 0.0}
        for fp in frames:
            with Image.open(fp) as im:
                gray = im.convert("L")
                edges = np.asarray(gray.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
                h, w = edges.shape
                ch, cw = max(8, h // 4), max(8, w // 4)
                scores["top_left"] += float(edges[:ch, :cw].mean())
                scores["top_right"] += float(edges[:ch, w - cw:].mean())
                scores["bottom_left"] += float(edges[h - ch:, :cw].mean())
                scores["bottom_right"] += float(edges[h - ch:, w - cw:].mean())
        return min(scores, key=lambda k: scores[k])


def build_schedule(
    mode: str,
    *,
    position: str = "bottom_right",
    duration: float = 10.0,
    interval_s: float = 3.0,
    seed: int = 42,
    smart_corner: str = "bottom_right",
) -> list[dict[str, Any]]:
    """Return a deterministic placement timeline (shared by FFmpeg & frontend preview)."""
    m = (mode or "fixed").strip().lower()
    if m not in WATERMARK_MODES:
        m = "fixed"
    pos = position if position in POSITIONS else "bottom_right"
    step = max(1.0, min(60.0, float(interval_s or 3.0)))
    dur = max(1.0, float(duration or 10.0))
    corners = ["bottom_right", "bottom_left", "top_left", "top_right"]

    if m == "fixed":
        return [{"t": 0.0, "position": pos}]
    if m == "smart":
        return [{"t": 0.0, "position": smart_corner if smart_corner in POSITIONS else "bottom_right"}]
    if m == "floating":
        return [{"t": 0.0, "position": "floating"}]
    if m == "dynamic":
        return [{"t": round(i * step, 2), "position": corners[i % 4]} for i in range(max(1, int(dur // step) + 1))][:32]
    # random (deterministic seeded)
    rng = random.Random(int(seed or 42))
    out: list[dict[str, Any]] = []
    prev = ""
    for i in range(min(32, max(1, int(dur // step) + 1))):
        choices = [c for c in corners if c != prev] or corners
        pick = rng.choice(choices)
        prev = pick
        out.append({"t": round(i * step, 2), "position": pick})
    return out


def overlay_expressions(
    mode: str,
    *,
    vw: int, vh: int, sw: int, sh: int,
    position: str = "bottom_right",
    margin_pct: float = 3.0,
    interval_s: float = 3.0,
    seed: int = 42,
    duration: float = 10.0,
    smart_corner: str = "bottom_right",
) -> tuple[str, str]:
    """Build FFmpeg ``overlay=x=...:y=...`` expressions for any of the 5 modes."""
    m = (mode or "fixed").strip().lower()
    margin = max(6, int(round(min(vw, vh) * max(0.5, min(15.0, float(margin_pct))) / 100.0)))
    step = max(1.0, min(60.0, float(interval_s or 3.0)))

    if m == "fixed":
        x, y = _corner_xy(position, vw, vh, sw, sh, margin)
        return str(x), str(y)
    if m == "smart":
        x, y = _corner_xy(smart_corner, vw, vh, sw, sh, margin)
        return str(x), str(y)
    if m == "floating":
        max_x = max(0, vw - sw - margin * 2)
        max_y = max(0, vh - sh - margin * 2)
        return (
            f"{margin}+{max_x}*(0.5+0.5*sin(t*0.55))",
            f"{margin}+{max_y}*(0.5+0.5*cos(t*0.41))",
        )
    sched = build_schedule(m, position=position, duration=duration, interval_s=step, seed=seed)
    coords = [_corner_xy(item["position"], vw, vh, sw, sh, margin) for item in sched]
    if len(coords) == 1:
        return str(coords[0][0]), str(coords[0][1])
    # Build nested if(lt(t,...), val, ...) expression
    def _nest(axis: int) -> str:
        expr = str(coords[-1][axis])
        for i in range(len(coords) - 2, -1, -1):
            t_next = sched[i + 1]["t"]
            expr = f"if(lt(t\\,{t_next:.2f})\\,{coords[i][axis]}\\,{expr})"
        return expr
    return _nest(0), _nest(1)


def apply_watermark(
    input_video: str | Path,
    output_video: str | Path,
    config: dict[str, Any],
    *,
    ffmpeg: str = "ffmpeg",
    timeout: int = 3600,
) -> dict[str, Any]:
    """Burn a watermark onto ``input_video`` and write ``output_video`` via FFmpeg."""
    from .export import AUDIO_ENCODE_ARGS, VIDEO_ENCODE_ARGS, probe_media, resolve_ffmpeg

    src = Path(input_video)
    dst = Path(output_video)
    if not src.is_file():
        raise ValueError("Input video not found for watermarking")
    if not config or not config.get("enabled"):
        return {"applied": False, "output": str(src)}

    exe = resolve_ffmpeg(ffmpeg)
    info = probe_media(src, exe)
    vw = info.get("width") or 1280
    vh = info.get("height") or 720
    dur = info.get("duration") or 10.0
    mode = str(config.get("mode") or "fixed").strip().lower()
    smart_corner = detect_quietest_corner(src, ffmpeg=exe) if mode == "smart" else "bottom_right"
    seed_raw = config.get("seed")
    if seed_raw is None:
        seed = int(hashlib.sha256(src.name.encode("utf-8")).hexdigest()[:8], 16)
    else:
        seed = int(seed_raw)

    with tempfile.TemporaryDirectory(prefix="vyrola-wm-") as td:
        stamp_path, sw, sh = render_watermark_png(
            Path(td) / "stamp.png",
            video_width=vw, video_height=vh,
            text=str(config.get("text") or ""),
            logo_path=config.get("logo_path"),
            size_pct=float(config.get("size_pct") or 12.0),
            opacity=float(config.get("opacity") or 0.72),
            rotation=float(config.get("rotation") or 0.0),
        )
        x_expr, y_expr = overlay_expressions(
            mode, vw=vw, vh=vh, sw=sw, sh=sh,
            position=str(config.get("position") or "bottom_right"),
            margin_pct=float(config.get("margin_pct") or 3.0),
            interval_s=float(config.get("interval_s") or 3.0),
            seed=seed, duration=dur, smart_corner=smart_corner,
        )
        dst.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            exe, "-nostdin", "-y", "-v", "error",
            "-i", str(src), "-i", str(stamp_path),
            "-filter_complex", f"[0:v][1:v]overlay=x='{x_expr}':y='{y_expr}':shortest=1[vout]",
            "-map", "[vout]",
        ]
        v_args = list(VIDEO_ENCODE_ARGS)
        if config.get("fast_preset"):
            v_args[v_args.index("slow")] = "veryfast"
        cmd += v_args
        if info.get("has_audio"):
            cmd += ["-map", "0:a?"] + AUDIO_ENCODE_ARGS
        else:
            cmd += ["-an", "-movflags", "+faststart"]
        cmd.append(str(dst.resolve()))
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if proc.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
            raise ValueError(f"Watermark FFmpeg failed: {(proc.stderr or '').strip()[:400]}")

    return {
        "applied": True,
        "mode": mode,
        "smart_corner": smart_corner if mode == "smart" else "",
        "output": str(dst),
        "bytes": dst.stat().st_size,
        "stamp_size": [sw, sh],
        "schedule": build_schedule(
            mode,
            position=str(config.get("position") or "bottom_right"),
            duration=dur,
            interval_s=float(config.get("interval_s") or 3.0),
            seed=seed,
            smart_corner=smart_corner,
        ),
    }
