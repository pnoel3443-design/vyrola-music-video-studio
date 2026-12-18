#!/usr/bin/env python3
"""Prepare and QC a local video LoRA dataset for VYROLA (Chantier 2).

- 100% local: NEVER uploads clips or connects to any network.
- Mandatory ``dataset_manifest.json`` with ``DROITS`` field per clip:
  refuses any clip missing ``DROITS`` (or where ``DROITS`` is empty/false/unknown).
- Normalizes duration, resolution, fps and 4n+1 frame count with FFmpeg.
- Runs automatic local QC: blur (Laplacian variance), darkness/overexposure,
  near-duplicate detection (dHash), internal scene cuts (frame delta spike),
  and corner edge-density flag for potential watermarks/burned-in text.
- Generates an HTML thumbnail report for manual review.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mmv.vyrola.montage import _ffmpeg

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
INVALID_RIGHTS = {"", "none", "unknown", "inconnu", "inconnus", "no", "non", "false", "todo", "?"}


def _dhash(img: Image.Image, size: int = 8) -> int:
    g = np.asarray(img.convert("L").resize((size + 1, size), Image.Resampling.BILINEAR), dtype=np.int16)
    diff = g[:, 1:] > g[:, :-1]
    bits = 0
    for b in diff.flatten():
        bits = (bits << 1) | int(bool(b))
    return bits


def _hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def _laplacian_var(gray: np.ndarray) -> float:
    if gray.shape[0] < 4 or gray.shape[1] < 4:
        return 0.0
    lap = (-4.0 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:])
    return float(lap.var())


def _corner_edge_ratio(gray: np.ndarray) -> float:
    """Heuristic for potential burned-in logos/text in the 4 outer corners (flag for human review)."""
    h, w = gray.shape
    ch, cw = max(8, h // 8), max(8, w // 6)
    corners = [gray[:ch, :cw], gray[:ch, -cw:], gray[-ch:, :cw], gray[-ch:, -cw:]]
    center = gray[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4]
    c_var = max(1.0, _laplacian_var(center))
    peak = max(_laplacian_var(c) for c in corners)
    return float(peak / c_var)


def validate_manifest_entry(entry: dict | None) -> tuple[bool, str]:
    if not isinstance(entry, dict):
        return False, "absent de dataset_manifest.json"
    rights = entry.get("DROITS", entry.get("droits", entry.get("rights", "")))
    if isinstance(rights, bool):
        return (True, "ok") if rights else (False, "champ DROITS = false")
    s = str(rights or "").strip()
    if s.lower() in INVALID_RIGHTS:
        return False, "champ DROITS manquant ou vide (obligatoire)"
    missing = [k for k in ("source", "author", "license", "date") if not str(entry.get(k) or "").strip()]
    if missing:
        return False, f"métadonnées manquantes : {', '.join(missing)}"
    return True, "ok"


def analyze_clip(video: Path, *, sample_fps: float = 2.0) -> dict:
    ff = _ffmpeg()
    with tempfile.TemporaryDirectory(prefix="vyrola-qc-") as td:
        subprocess.run(
            [ff, "-nostdin", "-y", "-v", "error", "-i", str(video),
             "-vf", f"fps={sample_fps},scale=320:-2:flags=lanczos", str(Path(td) / "f%03d.png")],
            check=False,
        )
        frames = sorted(Path(td).glob("f*.png"))
        if not frames:
            return {"ok": False, "flags": ["illisible"], "thumb_b64": "", "dhash": 0}
        grays = []
        laps = []
        lumas = []
        corner_ratios = []
        for fp in frames[:12]:
            im = Image.open(fp).convert("L")
            arr = np.asarray(im, dtype=np.float32)
            grays.append(arr)
            laps.append(_laplacian_var(arr))
            lumas.append(float(arr.mean()))
            corner_ratios.append(_corner_edge_ratio(arr))
        mid = Image.open(frames[len(frames) // 2]).convert("RGB")
        dh = _dhash(mid)
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
            tpath = Path(tf.name)
        mid.save(tpath, quality=75)
        thumb = "data:image/jpeg;base64," + base64.b64encode(tpath.read_bytes()).decode("ascii")
        tpath.unlink(missing_ok=True)
        diffs = [float(np.abs(grays[i + 1] - grays[i]).mean()) for i in range(len(grays) - 1)]
        flags: list[str] = []
        mean_luma = float(np.mean(lumas))
        med_lap = float(np.median(laps))
        max_diff = max(diffs) if diffs else 0.0
        max_corner = max(corner_ratios) if corner_ratios else 0.0
        if mean_luma < 28.0:
            flags.append("trop_sombre")
        elif mean_luma > 235.0:
            flags.append("surexpose")
        if med_lap < 35.0:
            flags.append("flou_possible")
        if max_diff > 42.0:
            flags.append("coupe_interne_possible")
        if max_corner > 6.5 and med_lap >= 20.0:
            flags.append("filigrane_ou_texte_coin_a_verifier")
        return {
            "ok": True, "flags": flags, "thumb_b64": thumb, "dhash": dh,
            "mean_luma": round(mean_luma, 1), "sharpness_var": round(med_lap, 1),
            "max_frame_diff": round(max_diff, 1), "corner_edge_ratio": round(max_corner, 2),
        }


def normalize_clip(src: Path, dst: Path, *, width: int, height: int, fps: int, frames: int) -> None:
    ff = _ffmpeg()
    dst.parent.mkdir(parents=True, exist_ok=True)
    vf = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={width}:{height},fps={fps},format=yuv420p")
    subprocess.run(
        [ff, "-nostdin", "-y", "-v", "error", "-i", str(src), "-vf", vf,
         "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
         "-movflags", "+faststart", str(dst)],
        check=True,
    )


def render_report(rows: list[dict], out_html: Path, meta: dict) -> None:
    cards = []
    for r in rows:
        st = r["status"]
        col = "#1f6f43" if st == "accepted" else ("#8a5a10" if st == "flagged" else "#7f2323")
        img = f'<img src="{r["thumb_b64"]}" style="width:100%;border-radius:6px;">' if r.get("thumb_b64") else "<div style='height:90px;background:#111;border-radius:6px;'></div>"
        flags = ", ".join(r.get("flags", [])) or "aucun"
        cards.append(
            f"<div class='card'>{img}"
            f"<div style='margin-top:6px'><b>{html.escape(r['file'])}</b> "
            f"<span class='tag' style='background:{col}'>{html.escape(st)}</span></div>"
            f"<div class='m'>DROITS : {html.escape(str(r.get('rights', '—')))}</div>"
            f"<div class='m'>Alertes QC : {html.escape(flags)}</div>"
            f"<div class='m'>Luma {r.get('mean_luma', '—')} · Netteté {r.get('sharpness_var', '—')} · Δ {r.get('max_frame_diff', '—')}</div>"
            f"</div>"
        )
    body = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>VYROLA — Rapport Dataset LoRA</title>
<style>body{{font-family:system-ui,sans-serif;background:#0b0f1a;color:#e8eefc;max-width:1200px;margin:20px auto;padding:0 16px;}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;}}
.card{{background:#141b2d;border:1px solid #26314f;border-radius:10px;padding:10px;font-size:12px;}}
.tag{{padding:2px 6px;border-radius:6px;font-size:11px;color:#fff;}}.m{{color:#a7b4d1;margin-top:2px;}}</style></head>
<body><h1>VYROLA — Contrôle qualité dataset LoRA</h1>
<p>Cible : {meta['width']}×{meta['height']} @ {meta['fps']} fps ({meta['frames']} frames) ·
Acceptés : <b>{meta['accepted']}</b> · À vérifier : <b>{meta['flagged']}</b> · Refusés (droits/illisible/doublon) : <b>{meta['rejected']}</b></p>
<div class="grid">{''.join(cards)}</div></body></html>"""
    out_html.write_text(body, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Prepare & QC local LoRA video dataset (mandatory DROITS manifest)")
    ap.add_argument("--input-dir", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--manifest", default="")
    ap.add_argument("--width", type=int, default=832)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--fps", type=int, default=16)
    ap.add_argument("--frames", type=int, default=49, help="Aligned to 4n+1 (49 = ~3s @ 16fps, 81 = 5s @ 16fps)")
    ap.add_argument("--strict-qc", action="store_true", help="Reject flagged clips instead of keeping them with warning")
    args = ap.parse_args(argv)

    if (args.frames - 1) % 4 != 0:
        args.frames = max(9, int(round((args.frames - 1) / 4)) * 4 + 1)

    in_dir = Path(args.input_dir)
    out_dir = Path(args.output_dir)
    clips_out = out_dir / "clips"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = Path(args.manifest) if args.manifest else (in_dir / "dataset_manifest.json")
    if not manifest_path.is_file():
        print(f"ERROR: dataset_manifest.json obligatoire introuvable : {manifest_path}", file=sys.stderr)
        return 2
    manifest_raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = {c["file"]: c for c in manifest_raw.get("clips", []) if isinstance(c, dict) and c.get("file")}

    seen_hashes: list[tuple[str, int]] = []
    rows: list[dict] = []
    counts = {"accepted": 0, "flagged": 0, "rejected": 0}
    for vp in sorted(p for p in in_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS):
        entry = entries.get(vp.name)
        ok_rights, reason = validate_manifest_entry(entry)
        if not ok_rights:
            counts["rejected"] += 1
            rows.append({"file": vp.name, "status": "rejected", "flags": [f"droits: {reason}"], "rights": ""})
            continue
        qc = analyze_clip(vp)
        if not qc["ok"]:
            counts["rejected"] += 1
            rows.append({"file": vp.name, "status": "rejected", "flags": qc["flags"], "rights": entry.get("DROITS")})
            continue
        dup_of = next((fn for fn, h in seen_hashes if _hamming(h, qc["dhash"]) <= 4), None)
        if dup_of:
            qc["flags"].append(f"doublon_proche_de:{dup_of}")
            counts["rejected"] += 1
            rows.append({**qc, "file": vp.name, "status": "rejected", "rights": entry.get("DROITS")})
            continue
        seen_hashes.append((vp.name, qc["dhash"]))
        if qc["flags"] and args.strict_qc:
            counts["rejected"] += 1
            rows.append({**qc, "file": vp.name, "status": "rejected", "rights": entry.get("DROITS")})
            continue
        status = "flagged" if qc["flags"] else "accepted"
        counts[status] += 1
        normalize_clip(vp, clips_out / (vp.stem + ".mp4"), width=args.width, height=args.height, fps=args.fps, frames=args.frames)
        rows.append({**qc, "file": vp.name, "status": status, "rights": entry.get("DROITS"),
                     "normalized": str(clips_out / (vp.stem + ".mp4"))})

    meta = {"width": args.width, "height": args.height, "fps": args.fps, "frames": args.frames, **counts}
    render_report(rows, out_dir / "qc_report.html", meta)
    clean_rows = [{k: v for k, v in r.items() if k != "thumb_b64"} for r in rows]
    (out_dir / "qc_report.json").write_text(json.dumps({"meta": meta, "clips": clean_rows}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"DATASET_PREP_OK accepted={counts['accepted']} flagged={counts['flagged']} rejected={counts['rejected']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
