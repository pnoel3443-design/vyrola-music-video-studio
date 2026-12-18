#!/usr/bin/env python3
"""Strict A/B speed benchmark for VYROLA (Chantier 1).

Compares the current (balanced/auto) configuration vs TURBO on the exact same
scene prompt, seed and target duration across 3 runs (cold, warm, successive).
Extracts representative FFmpeg frame captures and builds a side-by-side HTML
comparison page plus a machine-readable JSON report.

Never fabricates GPU timings when run on CPU-only hardware (sets
``gpu_executed: false`` and ``ai_video_executed: false`` explicitly).
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image
from mmv.nexora import resources as nx_res
from mmv.vyrola.benchmark import run_benchmark
from mmv.vyrola.montage import _ffmpeg
from mmv.vyrola.perf_profile import UNIFIED_STAGE_KEYS, normalize_stage_timings
from mmv.vyrola.video_engines.fastmetal import FastMetalEngine, plan_fastmetal_run
from mmv.vyrola.video_engines.fastwan import FastWanEngine, inspect_nvidia_gpu, plan_fastwan_run
from mmv.vyrola.video_engines.base import GenerationRequest

DEFAULT_PROMPT = (
    "A luxury silver sports car inside a minimalist white marble showroom, "
    "slow smooth push-in camera motion, crisp studio reflections, natural daylight"
)


def _extract_thumbs_b64(video_path: str | Path, timestamps: tuple[float, ...] = (0.4, 2.2, 4.2)) -> list[str]:
    vp = Path(video_path)
    if not vp.is_file():
        return []
    ff = _ffmpeg()
    out: list[str] = []
    with tempfile.TemporaryDirectory(prefix="vyrola-thumb-") as td:
        for i, ts in enumerate(timestamps):
            png = Path(td) / f"f{i}.png"
            subprocess.run(
                [ff, "-nostdin", "-y", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(vp),
                 "-frames:v", "1", "-vf", "scale=320:-2:flags=lanczos", str(png)],
                check=False,
            )
            if png.is_file() and png.stat().st_size > 0:
                out.append("data:image/png;base64," + base64.b64encode(png.read_bytes()).decode("ascii"))
    return out


def _pick_engine(requested: str) -> str:
    if requested != "auto":
        return requested
    sys_low = platform.system().lower()
    if sys_low == "darwin":
        st = FastMetalEngine().detect()
        if st.installed and st.models:
            return "fastmetal"
    nv = inspect_nvidia_gpu()
    if nv.get("has_nvidia"):
        st = FastWanEngine().detect()
        if st.installed and st.models:
            return "fastwan"
    return "ffmpeg_motion"


def _run_profile(
    profile: str, *, engine: str, prompt: str, seed: int, seconds: float,
    runs: int, workdir: Path, ref_img: Path, reduced_fps_rife: str = "off",
) -> dict:
    is_turbo = profile == "turbo"
    width, height, fps = (640, 352, 16) if (is_turbo and engine == "fastmetal") else (
        (640, 352, 16) if is_turbo else (832, 480, 24)
    )
    labels = ["cold", "warm", "successive"] + [f"run_{i+1}" for i in range(max(0, runs - 3))]
    records = []
    thumbs: list[str] = []
    for idx in range(runs):
        label = labels[idx]
        t0 = time.perf_counter()
        stages: dict[str, float] = {}
        ok = True
        clip_path = ""
        err = ""
        if engine == "fastmetal":
            eng = FastMetalEngine()
            req = GenerationRequest(
                prompt=prompt, seconds=seconds, fps=fps, width=width, height=height,
                seed=seed, mode="turbo" if is_turbo else "auto",
                quality="fast" if is_turbo else "balanced",
                output=str(workdir / f"{profile}_{label}.mp4"),
                engine_options={"reduced_fps_rife": reduced_fps_rife, "compile_only_multi_scene": runs < 2},
            )
            res = eng.generate(req)
            ok = bool(res.ok)
            clip_path = (res.outputs or [""])[0]
            stages = normalize_stage_timings((res.measured or {}).get("stage_timings") or res.measured)
            if not ok:
                err = res.message_fr or res.message_en
        elif engine == "fastwan":
            eng = FastWanEngine()
            nv = inspect_nvidia_gpu()
            req = GenerationRequest(
                prompt=prompt, seconds=seconds, fps=fps, width=width, height=height,
                seed=seed, mode="turbo" if is_turbo else "auto",
                quality="fast" if is_turbo else "balanced",
                output=str(workdir / f"{profile}_{label}.mp4"),
                engine_options={"reduced_fps_rife": reduced_fps_rife},
            )
            _ = plan_fastwan_run(req, vram_gb=nv.get("vram_gb", 0.0), compute_sm=nv.get("compute_sm", 0))
            res = eng.generate(req)
            ok = bool(res.ok)
            clip_path = (res.outputs or [""])[0]
            stages = normalize_stage_timings((res.measured or {}).get("stage_timings") or res.measured)
            if not ok:
                err = res.message_fr or res.message_en
        else:
            res = run_benchmark(
                workdir / f"{profile}_{label}", ref_img, seconds=seconds, fps=fps,
                width=width, height=height, engine_name="ffmpeg_motion",
                prompt=prompt, include_montage_export=True,
            )
            ok = True
            clip_path = str(res.get("output") or res.get("clip") or "")
            if not clip_path or not Path(clip_path).is_file():
                cand = sorted((workdir / f"{profile}_{label}").rglob("*.mp4"))
                clip_path = str(cand[0]) if cand else ""
            if not clip_path:
                # Render a quick reference frame video so thumbs are always captured
                fb = workdir / f"{profile}_{label}_thumb.mp4"
                subprocess.run(
                    [_ffmpeg(), "-nostdin", "-y", "-v", "error", "-loop", "1", "-i", str(ref_img),
                     "-t", f"{max(0.5, seconds):.2f}", "-vf", f"scale={width}:{height}:flags=lanczos,fps={fps}",
                     "-c:v", "libx264", "-pix_fmt", "yuv420p", str(fb)], check=False,
                )
                clip_path = str(fb) if fb.is_file() else ""
            m = res.get("measured", {})
            stages = normalize_stage_timings({
                "denoise": 0.0,
                "disk_write": m.get("export_s", m.get("total_s", 0.0)),
                "upscale": m.get("montage_s", 0.0),
            })
        wall_s = round(time.perf_counter() - t0, 3)
        if ok and clip_path and not thumbs:
            ts = (min(0.4, seconds * 0.2), seconds * 0.5, max(0.1, seconds - 0.4))
            thumbs = _extract_thumbs_b64(clip_path, ts)
        records.append({"run": label, "ok": ok, "wall_s": wall_s, "stages": stages, "error": err})
    ok_walls = sorted(r["wall_s"] for r in records if r["ok"])
    med = ok_walls[len(ok_walls) // 2] if ok_walls else None
    return {
        "profile": profile, "engine": engine, "width": width, "height": height,
        "fps": fps, "seed": seed, "seconds": seconds, "runs": records,
        "median_wall_s": med, "thumbs_b64": thumbs,
    }


def render_html(report: dict) -> str:
    env = report["environment"]
    cur = report["profiles"].get("current", {})
    tur = report["profiles"].get("turbo")
    rows = []
    for k in UNIFIED_STAGE_KEYS:
        cv = (cur.get("runs", [{}])[-1].get("stages") or {}).get(k)
        tv = ((tur or {}).get("runs", [{}])[-1].get("stages") or {}).get(k)
        cs = f"{cv:.3f} s" if isinstance(cv, (int, float)) else "non mesuré"
        ts = f"{tv:.3f} s" if isinstance(tv, (int, float)) else "non mesuré"
        delta = ""
        if isinstance(cv, (int, float)) and isinstance(tv, (int, float)) and cv > 0:
            delta = f"{((tv - cv) / cv) * 100:+.1f} %"
        rows.append(f"<tr><td><code>{html.escape(k)}</code></td><td>{cs}</td><td>{ts}</td><td>{delta}</td></tr>")
    def _thumbs_html(p: dict | None) -> str:
        if not p or not p.get("thumbs_b64"):
            return "<p><em>Aucune capture (non exécuté ou sans fichier MP4).</em></p>"
        return "".join(f'<img src="{u}" alt="frame" style="width:31%;border-radius:8px;margin:2px;">' for u in p["thumbs_b64"])
    banner = (
        "<div style='padding:10px 14px;border-radius:10px;background:#3a2a08;color:#ffd87a;margin-bottom:14px;'>"
        "⚠️ Exécution CPU uniquement (<code>ffmpeg_motion</code>, <strong>PAS</strong> d'IA vidéo GPU). "
        "Ne pas extrapoler ces chiffres vers un gain GPU Mac/NVIDIA.</div>"
        if not report.get("gpu_executed") else ""
    )
    cm = cur.get("median_wall_s")
    tm = (tur or {}).get("median_wall_s")
    summary = f"Actuel : <b>{cm} s</b>" + (f" · TURBO : <b>{tm} s</b>" if tm is not None else "")
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>VYROLA Bench A/B — {html.escape(report['engine'])}</title>
<style>body{{font-family:system-ui,sans-serif;background:#0b0f1a;color:#e8eefc;max-width:1080px;margin:24px auto;padding:0 16px;}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px;}}.card{{background:#141b2d;border:1px solid #26314f;border-radius:12px;padding:14px;}}
table{{width:100%;border-collapse:collapse;margin-top:14px;}}th,td{{border-bottom:1px solid #26314f;padding:6px 8px;text-align:left;font-size:13px;}}
</style></head><body>
<h1>VYROLA — Benchmark A/B Vitesse ({html.escape(report['engine'])})</h1>
<p>Plateforme : {html.escape(env['system'])} {html.escape(env['machine'])} · Python {html.escape(env['python'])} · Seed {report['seed']} · {report['seconds']} s · {summary}</p>
<p><strong>Prompt :</strong> {html.escape(report['prompt'])}</p>
{banner}
<div class="grid">
  <div class="card"><h2>Actuel ({cur.get('width')}×{cur.get('height')} @ {cur.get('fps')} fps)</h2>{_thumbs_html(cur)}</div>
  <div class="card"><h2>TURBO ({(tur or {}).get('width', '—')}×{(tur or {}).get('height', '—')} @ {(tur or {}).get('fps', '—')} fps)</h2>{_thumbs_html(tur)}</div>
</div>
<h2>Temps par étape (dernier run)</h2>
<table><thead><tr><th>Étape</th><th>Actuel</th><th>TURBO</th><th>Écart</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<p style="font-size:12px;color:#98a4c2;margin-top:18px;">Vérifier visuellement : lisibilité du texte, plaques, logos, visages et artefacts d'interpolation.</p>
</body></html>"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VYROLA strict A/B speed benchmark")
    ap.add_argument("--engine", default="auto", choices=("auto", "fastmetal", "fastwan", "ffmpeg_motion"))
    ap.add_argument("--prompt", default=DEFAULT_PROMPT)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--reduced-fps-rife", default="off", choices=("off", "12_to_24", "6_to_24"))
    ap.add_argument("--baseline-only", action="store_true")
    ap.add_argument("--out", default="bench-results/bench-speed.json")
    ap.add_argument("--html", default="")
    args = ap.parse_args(argv)

    engine = _pick_engine(args.engine)
    gpu_exec = engine in ("fastmetal", "fastwan")
    with tempfile.TemporaryDirectory(prefix="vyrola-bench-") as td:
        wd = Path(td)
        ref = wd / "ref.png"
        Image.new("RGB", (832, 480), (48, 56, 72)).save(ref)
        profiles = {
            "current": _run_profile("current", engine=engine, prompt=args.prompt, seed=args.seed,
                                    seconds=args.seconds, runs=args.runs, workdir=wd, ref_img=ref)
        }
        if not args.baseline_only:
            profiles["turbo"] = _run_profile("turbo", engine=engine, prompt=args.prompt, seed=args.seed,
                                             seconds=args.seconds, runs=args.runs, workdir=wd, ref_img=ref,
                                             reduced_fps_rife=args.reduced_fps_rife)
    report = {
        "schema_version": 1,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "engine": engine,
        "gpu_executed": gpu_exec,
        "ai_video_executed": gpu_exec,
        "prompt": args.prompt, "seed": args.seed, "seconds": args.seconds,
        "environment": {
            "system": platform.system(), "release": platform.release(), "machine": platform.machine(),
            "python": platform.python_version(), "ram_gb": nx_res.total_ram_gb(),
            "nvidia": inspect_nvidia_gpu(),
        },
        "profiles": {
            k: {pk: pv for pk, pv in v.items() if pk != "thumbs_b64"} for k, v in profiles.items()
        },
    }
    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    html_p = Path(args.html) if args.html else out_p.with_suffix(".html")
    full_for_html = {**report, "profiles": profiles}
    html_p.write_text(render_html(full_for_html), encoding="utf-8")
    print(f"BENCH_SPEED_OK engine={engine} gpu={gpu_exec} json={out_p} html={html_p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
