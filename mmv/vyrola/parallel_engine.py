"""MAGIC PARALLEL RENDER ENGINE — universal scene/chapter DAG scheduler (5 s -> 1 h+).

Applies to **every** video duration (5 s, 15 s, 30 s, 1 min, 5 min, 30 min, 1 h+):
- Splits scenes into balanced chapters automatically (1 chapter for short clips,
  multiple chapters for long-form films; scales cleanly without loading everything).
- Builds a persistent dependency DAG (``prompt -> image -> qa -> video``, parallel
  ``voice``, then ``chapter`` assembly, then ``final`` assembly) stored as JSON
  under ``home/vyrola/parallel/<project_id>.json``.
- Separates bounded **GPU** and **CPU** worker pools:
  - **NEVER** schedules two concurrent heavy GPU tasks on a single-GPU machine,
    an Apple Silicon Mac with <= 24 GB unified memory, or under elevated/critical
    memory pressure.
  - Overlaps lightweight CPU tasks (prompt prep, TTS narration, pixel QA,
    visual inspection sheets, finished-chapter assembly) alongside the single
    active GPU job.
  - Phase-prioritizes GPU tasks (``image`` grouped by reference before ``video``)
    so the engine never thrash-reloads ``mflux`` and ``FastMetal`` alternately.
- Reuses completed nodes (``output_path`` exists + matching ``input_hash``).
- Recovers interrupted runs (stale ``running`` nodes revert to ``pending``).
- Supports selective regeneration of individual scenes (invalidates only the
  selected scene's nodes plus its chapter and final assembly).
- Includes an extensible ``WorkerBackend`` interface (``LocalWorkerBackend`` and
  an opt-in ``RemoteLanWorkerBackend`` contract — **disabled by default**, never
  advertised as tested).
"""
from __future__ import annotations

import concurrent.futures
import os
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable

from mmv.storage import identifier, read_json, write_json

from .cache import MagicCache, cache_key

NODE_STATES = ("pending", "running", "done", "failed", "cancelled", "skipped")

# Lower number = scheduled earlier within the same resource pool.
# Grouping images before videos prevents bouncing between mflux and FastMetal weights.
STAGE_PRIORITY = {
    "prompt": 10,
    "voice": 15,
    "image": 20,
    "qa": 25,
    "video": 30,
    "chapter": 40,
    "assemble": 50,
}

_DAG_LOCK = threading.RLock()
_ACTIVE_STOPS: dict[str, threading.Event] = {}


class WorkerBackend(ABC):
    """Extensible execution backend contract (local or future multi-node LAN)."""

    name: str = "abstract"

    @abstractmethod
    def is_available(self) -> bool: ...

    @abstractmethod
    def execute(self, node: dict[str, Any], handler: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]: ...


class LocalWorkerBackend(WorkerBackend):
    name = "local"

    def is_available(self) -> bool:
        return True

    def execute(self, node: dict[str, Any], handler: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        return handler(node)


class RemoteLanWorkerBackend(WorkerBackend):
    """Opt-in multi-machine LAN worker stub (disabled by default; not yet tested)."""

    name = "remote_lan"

    def __init__(self, endpoint_url: str = "", *, enabled: bool = False, api_token: str = "") -> None:
        self.endpoint_url = (endpoint_url or "").strip().rstrip("/")
        self.enabled = bool(enabled and self.endpoint_url)
        self.api_token = api_token
        self.status = "disabled" if not self.enabled else "configured_untested"

    def is_available(self) -> bool:
        return False

    def execute(self, node: dict[str, Any], handler: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        raise NotImplementedError(
            "RemoteLanWorkerBackend is an extensible architecture hook (disabled by default in v1). "
            "Run tasks via LocalWorkerBackend."
        )


def compute_worker_budgets(
    *,
    ram_gb: float = 16.0,
    vram_gb: float = 0.0,
    gpu_count: int = 1,
    cpu_count: int = 0,
    pressure_level: str = "normal",
    is_apple_silicon: bool = False,
) -> dict[str, int]:
    """Compute safe concurrent ``gpu_slots`` and ``cpu_slots`` without saturating RAM."""
    cpus = int(cpu_count or os.cpu_count() or 4)
    pressure = (pressure_level or "normal").strip().lower()
    ram = float(ram_gb or 0.0)
    vram = float(vram_gb or 0.0)
    gpus = max(0, int(gpu_count or 0))

    # GPU concurrency: strictly 1 unless dedicated multi-GPU station with headroom.
    if gpus == 0 and not is_apple_silicon:
        gpu_slots = 1   # Serial slot for CPU-bound fallback generation
    elif pressure in ("elevated", "critical"):
        gpu_slots = 1
    elif is_apple_silicon:
        # Unified memory architecture: single Metal GPU -> never run 2 heavy DiTs simultaneously
        # (prevents OOM/swap thrashing even on 64 GB unless explicitly overridden by user).
        gpu_slots = 1
    elif gpus >= 2 and ram >= 32.0 and vram >= 12.0:
        gpu_slots = min(gpus, 4)
    else:
        gpu_slots = 1

    # CPU concurrency for overlapping lightweight tasks (TTS, QA, prompts, chapter concat).
    if pressure == "critical" or ram < 6.0:
        cpu_slots = 1
    elif pressure == "elevated" or ram < 12.0:
        cpu_slots = min(2, max(1, cpus // 2))
    elif ram < 24.0:
        cpu_slots = min(3, max(2, cpus // 2))
    else:
        cpu_slots = min(6, max(2, cpus // 2))

    return {"gpu_slots": gpu_slots, "cpu_slots": cpu_slots, "pressure_level": pressure}


def split_into_chapters(
    scenes: list[dict[str, Any]],
    *,
    max_scenes_per_chapter: int = 12,
    max_chapter_seconds: float = 90.0,
) -> list[dict[str, Any]]:
    """Group scenes into balanced chapters for any duration (5 s -> 1 h+)."""
    if not scenes:
        return []
    chapters: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []
    cur_sec = 0.0
    for i, sc in enumerate(scenes):
        dur = float(sc.get("seconds") or sc.get("duration") or 5.0)
        if cur and (len(cur) >= max_scenes_per_chapter or (cur_sec + dur) > max_chapter_seconds):
            cid = f"ch-{len(chapters) + 1:03d}"
            chapters.append({
                "chapter_id": cid,
                "index": len(chapters),
                "title": cur[0].get("chapter_title") or f"Chapter {len(chapters) + 1}",
                "scene_ids": [str(s.get("scene_id") or f"sc-{s.get('index', k) + 1:03d}") for k, s in enumerate(cur)],
                "duration_seconds": round(cur_sec, 2),
            })
            cur = []
            cur_sec = 0.0
        entry = dict(sc)
        entry.setdefault("index", i)
        entry.setdefault("scene_id", f"sc-{i + 1:03d}")
        cur.append(entry)
        cur_sec += dur
    if cur:
        cid = f"ch-{len(chapters) + 1:03d}"
        chapters.append({
            "chapter_id": cid,
            "index": len(chapters),
            "title": cur[0].get("chapter_title") or f"Chapter {len(chapters) + 1}",
            "scene_ids": [str(s["scene_id"]) for s in cur],
            "duration_seconds": round(cur_sec, 2),
        })
    return chapters


def _dag_path(home: Path, project_id: str) -> Path:
    pid = identifier(str(project_id).strip())
    d = Path(home) / "vyrola" / "parallel"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{pid}.json"


def _node_input_hash(stage: str, payload: dict[str, Any]) -> str:
    return cache_key({"stage": stage, "payload": payload})


def build_production_dag(
    project_id: str,
    scenes: list[dict[str, Any]],
    *,
    chapters: list[dict[str, Any]] | None = None,
    needs_images: bool = True,
    needs_video: bool = True,
    needs_voice: bool = False,
    needs_qa: bool = True,
    include_final_assembly: bool = True,
    mode: str = "auto",
    aspect: str = "16:9",
) -> dict[str, Any]:
    """Construct the dependency DAG dictionary for a production (5 s -> 1 h+)."""
    pid = identifier(str(project_id).strip())
    norm_scenes: list[dict[str, Any]] = []
    for i, sc in enumerate(scenes):
        entry = dict(sc)
        entry.setdefault("index", i)
        entry.setdefault("scene_id", f"sc-{i + 1:03d}")
        norm_scenes.append(entry)

    chaps = chapters or split_into_chapters(norm_scenes)
    nodes: dict[str, dict[str, Any]] = {}

    def _add(nid: str, stage: str, resource: str, deps: list[str], payload: dict[str, Any],
             *, scene_id: str = "", scene_index: int = -1, chapter_id: str = "", sort_group: str = "") -> None:
        nodes[nid] = {
            "id": nid,
            "stage": stage,
            "resource": resource,
            "deps": list(deps),
            "scene_id": scene_id,
            "scene_index": scene_index,
            "chapter_id": chapter_id,
            "sort_group": sort_group,
            "payload": payload,
            "input_hash": _node_input_hash(stage, payload),
            "state": "pending",
            "output_path": "",
            "meta": {},
            "elapsed_s": 0.0,
            "attempts": 0,
            "error": "",
            "updated_at": 0.0,
        }

    scene_to_chapter = {sid: ch["chapter_id"] for ch in chaps for sid in ch["scene_ids"]}
    for sc in norm_scenes:
        sid = str(sc["scene_id"])
        sidx = int(sc["index"])
        cid = scene_to_chapter.get(sid, "ch-001")
        ref_group = str(sc.get("reference_key") or sc.get("reference_image") or "")
        # Optional scene-to-scene anchor dependency (e.g. scene 2 edits scene 1 output)
        ref_scene_dep = str(sc.get("reference_from_scene_id") or "").strip()

        p_nid = f"prompt:{sid}"
        _add(p_nid, "prompt", "cpu", [], {
            "scene_id": sid, "prompt": sc.get("prompt", ""), "narration": sc.get("narration", ""),
            "mode": mode, "aspect": aspect, "seconds": sc.get("seconds", 5.0),
        }, scene_id=sid, scene_index=sidx, chapter_id=cid)

        last_visual_dep = p_nid
        if needs_images:
            i_deps = [p_nid]
            if ref_scene_dep and ref_scene_dep != sid:
                i_deps.append(f"image:{ref_scene_dep}")
            i_nid = f"image:{sid}"
            _add(i_nid, "image", "gpu", i_deps, {
                "scene_id": sid, "prompt": sc.get("image_prompt") or sc.get("prompt", ""),
                "reference_image": sc.get("reference_image", ""),
                "reference_images": sc.get("reference_images", []),
                "reference_from_scene_id": ref_scene_dep,
                "seed": sc.get("seed", 42 + sidx * 17),
                "mode": mode, "aspect": aspect,
            }, scene_id=sid, scene_index=sidx, chapter_id=cid, sort_group=ref_group)
            last_visual_dep = i_nid
            if needs_qa:
                q_nid = f"qa:{sid}"
                _add(q_nid, "qa", "cpu", [i_nid], {"scene_id": sid},
                     scene_id=sid, scene_index=sidx, chapter_id=cid)

        if needs_voice and str(sc.get("narration") or "").strip():
            v_txt_nid = f"voice:{sid}"
            _add(v_txt_nid, "voice", "cpu", [p_nid], {
                "scene_id": sid, "narration": sc.get("narration", ""),
                "language": sc.get("narration_language") or sc.get("language") or "fr",
            }, scene_id=sid, scene_index=sidx, chapter_id=cid)

        if needs_video:
            vid_res = "cpu" if str(sc.get("engine") or "").lower() in ("ffmpeg", "ffmpeg_motion") else "gpu"
            vid_nid = f"video:{sid}"
            _add(vid_nid, "video", vid_res, [last_visual_dep], {
                "scene_id": sid, "prompt": sc.get("prompt", ""),
                "seconds": sc.get("seconds", 5.0), "engine": sc.get("engine", "auto"),
                "motion": sc.get("motion", ""), "mode": mode, "aspect": aspect,
                "existing_clip": sc.get("video_clip") or sc.get("existing_clip") or "",
            }, scene_id=sid, scene_index=sidx, chapter_id=cid)

    chapter_nids: list[str] = []
    if needs_video and include_final_assembly:
        for ch in chaps:
            cid = ch["chapter_id"]
            c_deps = [f"video:{sid}" for sid in ch["scene_ids"] if f"video:{sid}" in nodes]
            for sid in ch["scene_ids"]:
                if f"voice:{sid}" in nodes:
                    c_deps.append(f"voice:{sid}")
            cnid = f"chapter:{cid}"
            _add(cnid, "chapter", "cpu", c_deps, {"chapter_id": cid, "scene_ids": ch["scene_ids"]},
                 chapter_id=cid, scene_index=ch["index"])
            chapter_nids.append(cnid)
        if chapter_nids:
            _add("assemble:final", "assemble", "cpu", chapter_nids, {
                "project_id": pid, "chapters": [c["chapter_id"] for c in chaps], "aspect": aspect,
            })

    # Drop dangling deps (e.g. reference_from_scene_id pointing to unknown scene)
    for node in nodes.values():
        node["deps"] = [d for d in node["deps"] if d in nodes]

    total_duration = round(sum(float(s.get("seconds") or s.get("duration") or 5.0) for s in norm_scenes), 2)
    return {
        "project_id": pid,
        "mode": mode,
        "aspect": aspect,
        "total_duration_seconds": total_duration,
        "scene_count": len(norm_scenes),
        "chapters": chaps,
        "nodes": nodes,
        "created_at": time.time(),
        "updated_at": time.time(),
        "status": "pending",
    }


def summarize_dag(dag: dict[str, Any]) -> dict[str, Any]:
    nodes = list((dag.get("nodes") or {}).values())
    counts = {s: 0 for s in NODE_STATES}
    by_stage: dict[str, dict[str, int]] = {}
    for n in nodes:
        st = n.get("state", "pending")
        counts[st] = counts.get(st, 0) + 1
        sg = n.get("stage", "other")
        bucket = by_stage.setdefault(sg, {"total": 0, "done": 0, "running": 0, "failed": 0, "pending": 0})
        bucket["total"] += 1
        if st in bucket:
            bucket[st] += 1
    total = len(nodes)
    done = counts["done"] + counts["skipped"]
    final_node = (dag.get("nodes") or {}).get("assemble:final") or {}
    return {
        "project_id": dag.get("project_id", ""),
        "status": dag.get("status", "pending"),
        "mode": dag.get("mode", "auto"),
        "scene_count": dag.get("scene_count", 0),
        "chapter_count": len(dag.get("chapters") or []),
        "total_duration_seconds": dag.get("total_duration_seconds", 0.0),
        "total_nodes": total,
        "done_nodes": done,
        "counts": counts,
        "by_stage": by_stage,
        "progress": round(done / total, 4) if total else 0.0,
        "final_output": final_node.get("output_path", ""),
        "updated_at": dag.get("updated_at", 0.0),
    }


class ParallelRenderEngine:
    """Persistent, resumable, memory-safe DAG execution engine."""

    def __init__(self, home: str | Path, *, backend: WorkerBackend | None = None) -> None:
        self.home = Path(home)
        self.cache = MagicCache(self.home)
        self.backend = backend or LocalWorkerBackend()

    def load(self, project_id: str) -> dict[str, Any] | None:
        with _DAG_LOCK:
            data = read_json(_dag_path(self.home, project_id))
            return data if isinstance(data, dict) else None

    def save(self, dag: dict[str, Any]) -> dict[str, Any]:
        with _DAG_LOCK:
            dag["updated_at"] = time.time()
            write_json(_dag_path(self.home, dag["project_id"]), dag)
            return dag

    def create_or_resume(self, project_id: str, scenes: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        """Create a DAG or resume an existing one, preserving unchanged ``done`` nodes."""
        with _DAG_LOCK:
            fresh = build_production_dag(project_id, scenes, **kwargs)
            prev = self.load(project_id)
            if prev and isinstance(prev.get("nodes"), dict):
                prev_nodes = prev["nodes"]
                for nid, node in fresh["nodes"].items():
                    old = prev_nodes.get(nid)
                    if not old:
                        continue
                    old_state = old.get("state")
                    if old_state == "running":
                        # Crash recovery: never leave stale running tasks stuck.
                        node["state"] = "pending"
                        node["attempts"] = int(old.get("attempts", 0))
                    elif old_state == "done" and old.get("input_hash") == node["input_hash"]:
                        out = str(old.get("output_path") or "")
                        if not out or Path(out).is_file():
                            node["state"] = "done"
                            node["output_path"] = out
                            node["meta"] = dict(old.get("meta") or {})
                            node["elapsed_s"] = float(old.get("elapsed_s", 0.0))
                            node["attempts"] = int(old.get("attempts", 0))
            return self.save(fresh)

    def invalidate_scene(self, project_id: str, scene_id: str, *, include_image: bool = True,
                         include_video: bool = True, include_voice: bool = False) -> dict[str, Any]:
        """Mark only one scene (plus its downstream chapter & final assembly) for regeneration."""
        with _DAG_LOCK:
            dag = self.load(project_id)
            if not dag:
                raise KeyError(f"No parallel DAG found for project {project_id}")
            nodes = dag["nodes"]
            seeds: set[str] = set()
            if include_image:
                seeds.add(f"image:{scene_id}")
                seeds.add(f"qa:{scene_id}")
            if include_video:
                seeds.add(f"video:{scene_id}")
            if include_voice:
                seeds.add(f"voice:{scene_id}")
            # Transitively reset downstream dependents (including other scenes referencing this scene)
            to_reset: set[str] = {s for s in seeds if s in nodes}
            changed = True
            while changed:
                changed = False
                for nid, node in nodes.items():
                    if nid not in to_reset and any(d in to_reset for d in node.get("deps") or []):
                        to_reset.add(nid)
                        changed = True
            for nid in to_reset:
                nodes[nid]["state"] = "pending"
                nodes[nid]["error"] = ""
            dag["status"] = "pending"
            return self.save(dag)

    def refine_scenes(
        self,
        project_id: str,
        scene_ids: list[str],
        *,
        target_mode: str = "premium",
        include_image: bool = True,
        include_video: bool = True,
    ) -> dict[str, Any]:
        """Upgrade selected draft scenes to native ``premium``/``cinema`` quality and invalidate them."""
        mode = target_mode if target_mode in ("premium", "cinema", "auto", "turbo") else "premium"
        with _DAG_LOCK:
            dag = self.load(project_id)
            if not dag:
                raise KeyError(f"No parallel DAG found for project {project_id}")
            nodes = dag["nodes"]
            targets = {str(s).strip() for s in (scene_ids or []) if str(s).strip()}
            if not targets:
                targets = {str(n.get("scene_id") or "") for n in nodes.values() if n.get("scene_id")}
            to_reset: set[str] = set()
            for sid in targets:
                for stage, enabled in (("image", include_image), ("video", include_video), ("qa", include_image)):
                    nid = f"{stage}:{sid}"
                    if enabled and nid in nodes:
                        node = nodes[nid]
                        pl = dict(node.get("payload") or {})
                        if stage in ("image", "video"):
                            pl["mode"] = mode
                            pl["refined"] = True
                            node["payload"] = pl
                            node["input_hash"] = _node_input_hash(stage, pl)
                        to_reset.add(nid)
            changed = True
            while changed:
                changed = False
                for nid, node in nodes.items():
                    if nid not in to_reset and any(d in to_reset for d in node.get("deps") or []):
                        to_reset.add(nid)
                        changed = True
            for nid in to_reset:
                nodes[nid]["state"] = "pending"
                nodes[nid]["error"] = ""
            dag["mode"] = mode
            dag["status"] = "pending"
            return self.save(dag)

    def cancel(self, project_id: str) -> dict[str, Any]:
        pid = identifier(str(project_id).strip())
        ev = _ACTIVE_STOPS.get(pid)
        if ev is not None:
            ev.set()
        try:
            from .video_engines import fastmetal
            fastmetal.stop_all_active()
        except Exception:                                     # noqa: BLE001
            pass
        try:
            from .magic_image_engine import release_for_heavy_video
            release_for_heavy_video()
        except Exception:                                     # noqa: BLE001
            pass
        with _DAG_LOCK:
            dag = self.load(pid)
            if dag:
                for n in dag["nodes"].values():
                    if n["state"] in ("pending", "running"):
                        n["state"] = "cancelled"
                dag["status"] = "cancelled"
                self.save(dag)
                return summarize_dag(dag)
        return {"project_id": pid, "status": "cancelled"}

    def run(
        self,
        project_id: str,
        handlers: dict[str, Callable[[dict[str, Any], dict[str, dict[str, Any]]], dict[str, Any]]],
        *,
        stop_event: threading.Event | None = None,
        on_update: Callable[[dict[str, Any]], None] | None = None,
        gpu_slots: int | None = None,
        cpu_slots: int | None = None,
    ) -> dict[str, Any]:
        """Execute pending DAG nodes with separate bounded GPU and CPU worker pools."""
        pid = identifier(str(project_id).strip())
        ev = stop_event or threading.Event()
        _ACTIVE_STOPS[pid] = ev
        started = time.perf_counter()

        from mmv.nexora import resources as nx_res
        mp = nx_res.memory_pressure()
        budgets = compute_worker_budgets(
            ram_gb=float(nx_res.total_ram_gb() or 16.0),
            pressure_level=str(mp.get("level") or "normal"),
        )
        g_slots = max(1, int(gpu_slots if gpu_slots is not None else budgets["gpu_slots"]))
        c_slots = max(1, int(cpu_slots if cpu_slots is not None else budgets["cpu_slots"]))

        with _DAG_LOCK:
            dag = self.load(pid)
            if not dag:
                raise KeyError(f"No DAG for project {pid}")
            dag["status"] = "running"
            self.save(dag)

        def _notify(snapshot: dict[str, Any]) -> None:
            if on_update:
                try:
                    on_update(snapshot)
                except Exception:                             # noqa: BLE001
                    pass

        try:
            with (
                concurrent.futures.ThreadPoolExecutor(max_workers=g_slots, thread_name_prefix="vyrola-gpu") as gpu_pool,
                concurrent.futures.ThreadPoolExecutor(max_workers=c_slots, thread_name_prefix="vyrola-cpu") as cpu_pool,
            ):
                in_flight: dict[concurrent.futures.Future, str] = {}
                gpu_running = 0
                cpu_running = 0

                while True:
                    # Submit ready nodes without exceeding pool budgets
                    changed = False
                    snap: dict[str, Any] | None = None
                    with _DAG_LOCK:
                        nodes = dag["nodes"]
                        ready: list[dict[str, Any]] = []
                        if not ev.is_set():
                            # Repeat skip propagation so multi-hop downstream nodes (chapter -> assemble) skip cleanly.
                            prop = True
                            while prop:
                                prop = False
                                for node in nodes.values():
                                    if node["state"] != "pending":
                                        continue
                                    deps = node.get("deps") or []
                                    if any(nodes[d]["state"] in ("failed", "cancelled", "skipped") for d in deps):
                                        node["state"] = "skipped"
                                        node["error"] = "upstream_failed_or_cancelled"
                                        changed = True
                                        prop = True
                            for node in nodes.values():
                                if node["state"] == "pending" and all(nodes[d]["state"] == "done" for d in (node.get("deps") or [])):
                                    ready.append(node)
                        ready.sort(key=lambda n: (
                            STAGE_PRIORITY.get(n["stage"], 99),
                            str(n.get("sort_group") or ""),
                            int(n.get("scene_index", -1)),
                            n["id"],
                        ))
                        made_noop = False
                        for node in ready:
                            res = node.get("resource", "cpu")
                            if res == "gpu" and gpu_running >= g_slots:
                                continue
                            if res == "cpu" and cpu_running >= c_slots:
                                continue
                            handler = handlers.get(node["stage"])
                            if handler is None:
                                node["state"] = "done"
                                node["meta"] = {"noop": True}
                                made_noop = True
                                changed = True
                                continue
                            node["state"] = "running"
                            node["attempts"] = int(node.get("attempts", 0)) + 1
                            dep_outputs = {
                                d: {"output_path": nodes[d].get("output_path", ""), "meta": dict(nodes[d].get("meta") or {})}
                                for d in node.get("deps") or []
                            }
                            node_copy = dict(node)
                            pool = gpu_pool if res == "gpu" else cpu_pool
                            if res == "gpu":
                                gpu_running += 1
                            else:
                                cpu_running += 1
                            fut = pool.submit(self._run_one, node_copy, dep_outputs, handler)
                            in_flight[fut] = node["id"]
                            changed = True
                        if changed:
                            self.save(dag)
                            snap = summarize_dag(dag)
                    if snap is not None:
                        _notify(snap)

                    if not in_flight:
                        if made_noop and not ev.is_set():
                            continue
                        break

                    done_futs, _ = concurrent.futures.wait(
                        list(in_flight.keys()),
                        timeout=0.5,
                        return_when=concurrent.futures.FIRST_COMPLETED,
                    )
                    for fut in done_futs:
                        nid = in_flight.pop(fut)
                        with _DAG_LOCK:
                            node = dag["nodes"][nid]
                            if node.get("resource", "cpu") == "gpu":
                                gpu_running = max(0, gpu_running - 1)
                            else:
                                cpu_running = max(0, cpu_running - 1)
                            try:
                                outcome = fut.result()
                            except Exception as exc:          # noqa: BLE001
                                outcome = {"ok": False, "error": f"{type(exc).__name__}: {exc}", "elapsed_s": 0.0}
                            node["elapsed_s"] = round(float(outcome.get("elapsed_s", 0.0)), 3)
                            node["updated_at"] = time.time()
                            if outcome.get("cancelled"):
                                node["state"] = "cancelled"
                                node["error"] = "cancelled"
                            elif outcome.get("ok", True):
                                node["state"] = "done"
                                node["output_path"] = str(outcome.get("output_path") or outcome.get("output") or "")
                                node["meta"] = dict(outcome.get("meta") or {k: v for k, v in outcome.items() if k not in ("ok", "elapsed_s")})
                                node["error"] = ""
                            else:
                                node["state"] = "failed"
                                node["error"] = str(outcome.get("error") or "node_failed")
                            self.save(dag)
                            snap = summarize_dag(dag)
                        _notify(snap)

            with _DAG_LOCK:
                if ev.is_set():
                    for n in dag["nodes"].values():
                        if n["state"] == "pending":
                            n["state"] = "cancelled"
                    dag["status"] = "cancelled"
                elif any(n["state"] == "failed" for n in dag["nodes"].values()):
                    dag["status"] = "partial_failed"
                else:
                    dag["status"] = "done"
                self.save(dag)
                summary = summarize_dag(dag)
            summary["elapsed_s"] = round(time.perf_counter() - started, 3)
            summary["budgets"] = {"gpu_slots": g_slots, "cpu_slots": c_slots}
            _notify(summary)
            return summary
        finally:
            if _ACTIVE_STOPS.get(pid) is ev:
                _ACTIVE_STOPS.pop(pid, None)

    def _run_one(self, node: dict[str, Any], dep_outputs: dict[str, dict[str, Any]], handler: Callable) -> dict[str, Any]:
        t0 = time.perf_counter()
        res = self.backend.execute(node, lambda n: handler(n, dep_outputs))
        if not isinstance(res, dict):
            res = {"ok": bool(res)}
        res.setdefault("elapsed_s", round(time.perf_counter() - t0, 3))
        return res
