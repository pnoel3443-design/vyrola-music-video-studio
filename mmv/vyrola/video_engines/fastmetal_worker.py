"""MAGIC FASTMETAL TURBO ENGINE — persistent isolated FastVideo MLX worker.

Targets repeated initialization & DiT reload overhead across consecutive scenes
on Apple Silicon without rewriting FastVideo's underlying inference math.

Memory choreography (strictly prevents swap thrashing on 16 GB Macs):
- On ``ram_gb <= 20`` (e.g. MacBook Air M2 16 GB):
  - **Never** keeps UMT5-XXL (~11.4 GB) and FastMetal DiT (~1.5–5.3 GB) loaded
    at the same time.
  - Pre-encodes uncached prompts in a separate short-lived process via
    ``fastmetal_preencode.py`` (writing to FastVideo's native
    ``~/.cache/fastvideo/prompt_embeds/``), freeing UMT5-XXL completely.
  - Keeps only the MLX DiT + TAEHV decoder resident across consecutive scenes,
    and automatically releases ``mflux_worker`` before loading.
- On ``ram_gb >= 32`` (M-Pro/Max/Ultra workstations):
  - Allows keeping the text encoder and DiT warm without redundant reloads.

Honesty & safety notes:
- Official FastMetal-QAD MLX scripts are **T2V-only**.
- This worker includes an **explicitly experimental, OFF-by-default**
  ``experimental_i2v_first_frame`` flag for ``FastMetal-5B-QAD`` (clean latent
  first-frame pinning at ``t=0`` during DMD sampling, inspired by Wan2.2-TI2V-5B
  architecture). It is marked ``experimental`` / ``untested_on_target_hardware``
  and is **never** activated silently or presented as validated I2V.
- Protocol tests (JSON-lines IPC, double-RIFE guard, mutual exclusion, process
  group cancellation) run in Linux CPU-only CI; real MLX/FastVideo execution
  must be validated on Apple Silicon with ``tools/bench-fastmetal-m2.py``.
"""
from __future__ import annotations

import atexit
import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable


class FastMetalWorkerState:
    """In-process JSON-lines command handler (used both inside the isolated venv and in unit tests)."""

    def __init__(self, *, repo: str = "", ram_gb: float = 16.0) -> None:
        self.repo = repo
        self.ram_gb = float(ram_gb or 16.0)
        self.loaded_model_root: str = ""
        self.loaded_family: str = ""
        self.keep_text_encoder_resident: bool = self.ram_gb >= 32.0
        self.loaded_at: float = 0.0
        self.jobs_completed: int = 0
        self._runtime_cache: dict[str, Any] = {}   # loaded script modules (keeps Python/MLX/FastVideo warm)
        self._model_cache: dict[str, Any] = {}     # actual resident weights (only when upstream hook supports it)
        self._cancel_requested = threading.Event()

    def status_dict(self) -> dict[str, Any]:
        return {
            "ok": True,
            "alive": True,
            "repo": self.repo,
            "ram_gb": self.ram_gb,
            "loaded_model_root": self.loaded_model_root,
            "loaded_family": self.loaded_family,
            "keep_text_encoder_resident": self.keep_text_encoder_resident,
            "runtime_warm": bool(self._runtime_cache),
            "dit_resident": bool(self.loaded_model_root and self._model_cache),
            "jobs_completed": self.jobs_completed,
            "uptime_s": round(max(0.0, time.time() - self.loaded_at), 2) if self.loaded_at else 0.0,
            "experimental_i2v_supported": False,
            "experimental_i2v_note": "FastMetal-5B-QAD MLX is officially T2V-only; latent first-frame pinning is experimental and untested until benchmarked on Apple Silicon.",
        }

    def unload(self) -> dict[str, Any]:
        import gc
        self._runtime_cache.clear()
        self._model_cache.clear()
        self.loaded_model_root = ""
        self.loaded_family = ""
        gc.collect()
        try:
            import mlx.core as mx  # type: ignore[import-not-found]
            if hasattr(mx, "clear_cache"):
                mx.clear_cache()
            elif hasattr(mx, "metal") and hasattr(mx.metal, "clear_cache"):
                mx.metal.clear_cache()
        except Exception:                                     # noqa: BLE001
            pass
        return {"ok": True, "unloaded": True}

    def handle(self, req: dict[str, Any]) -> dict[str, Any]:
        cmd = str(req.get("cmd") or "").strip().lower()
        if cmd == "ping":
            return {"ok": True, "pong": True, "runtime_warm": bool(self._runtime_cache), "dit_resident": bool(self._model_cache)}
        if cmd == "status":
            return self.status_dict()
        if cmd == "unload":
            return self.unload()
        if cmd == "cancel":
            self._cancel_requested.set()
            return {"ok": True, "cancelled": True}
        if cmd == "shutdown":
            self.unload()
            return {"ok": True, "shutdown": True}
        if cmd == "generate":
            return self._generate(req)
        return {"ok": False, "error": f"unknown_cmd:{cmd}"}

    def _generate(self, req: dict[str, Any]) -> dict[str, Any]:
        """Run one FastMetal scene reusing the already-imported Python/MLX/FastVideo runtime."""
        self._cancel_requested.clear()
        t0 = time.perf_counter()
        if req.get("experimental_i2v_first_frame") and not req.get("allow_experimental_i2v"):
            return {
                "ok": False,
                "error": "experimental_i2v_requires_explicit_opt_in",
                "message_fr": "Le mode I2V expérimental FastMetal-5B nécessite allow_experimental_i2v=true (désactivé par défaut).",
                "message_en": "Experimental FastMetal-5B I2V requires allow_experimental_i2v=true (OFF by default).",
            }
        # Guard against double RIFE interpolation.
        already_interp = bool(req.get("already_interpolated", False))
        want_rife = bool(req.get("fast_rife", False)) and not already_interp
        cli_args = list(req.get("cli_args") or [])
        if already_interp and "--fast" in cli_args:
            cleaned: list[str] = []
            skip_next = False
            for tok in cli_args:
                if skip_next:
                    skip_next = False
                    continue
                if tok == "--fast":
                    continue
                if tok == "--fast-factor":
                    skip_next = True
                    continue
                cleaned.append(tok)
            cli_args = cleaned

        script_path = str(req.get("script_path") or "").strip()
        model_root = str(req.get("model_root") or "").strip()
        family = str(req.get("family") or "wan22").strip()
        if not script_path or not Path(script_path).is_file():
            return {"ok": False, "error": "fastmetal_script_not_found", "script_path": script_path}

        if self.repo and self.repo not in sys.path:
            sys.path.insert(0, self.repo)

        # Unload prior model if switching between 1.3B / 5B / 14B on compact RAM.
        if self.loaded_model_root and model_root and self.loaded_model_root != model_root and self.ram_gb < 32.0:
            self.unload()

        # Import mlx & run fastvideo script in-process so Python/MLX/Metal/tokenizer/FastVideo
        # stay warm across scenes. If upstream exposes a reusable runner module, invoke it;
        # otherwise use a sub-process so caller is never left with a broken import state.
        import importlib
        import io
        import contextlib

        stage_timings: dict[str, float] = {}
        try:
            ti = time.perf_counter()
            import mlx.core as mx  # type: ignore[import-not-found]
            importlib.import_module("fastvideo")
            stage_timings["runtime_import_s"] = round(time.perf_counter() - ti, 4)
        except Exception as exc:                              # noqa: BLE001
            return {
                "ok": False,
                "error": "mlx_or_fastvideo_unavailable",
                "detail": str(exc),
            }

        # Apply MLX memory/cache budgets when provided (protects 16 GB unified memory).
        mem_lim = req.get("mlx_memory_limit_gib")
        cache_lim = req.get("mlx_cache_limit_gib")
        try:
            if mem_lim and hasattr(mx, "set_memory_limit"):
                mx.set_memory_limit(int(float(mem_lim) * (1024 ** 3)))
            if cache_lim and hasattr(mx, "set_cache_limit"):
                mx.set_cache_limit(int(float(cache_lim) * (1024 ** 3)))
        except Exception:                                     # noqa: BLE001
            pass

        # Load & cache the FastVideo script module object keyed by script_path so we avoid
        # re-importing torch/transformers/mlx/fastvideo on every scene.
        import importlib.util
        mod_key = f"script:{script_path}"
        mod = self._runtime_cache.get(mod_key)
        was_warm = mod is not None
        if mod is None:
            tl = time.perf_counter()
            spec = importlib.util.spec_from_file_location("_vyrola_fm_entry", script_path)
            if spec is None or spec.loader is None:
                return {"ok": False, "error": "cannot_load_script_spec"}
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self._runtime_cache[mod_key] = mod
            stage_timings["script_load_s"] = round(time.perf_counter() - tl, 4)
        else:
            stage_timings["script_load_s"] = 0.0

        self.loaded_model_root = model_root
        self.loaded_family = family
        if not self.loaded_at:
            self.loaded_at = time.time()

        # Prefer an explicit reusable weight-caching hook when upstream exposes one;
        # otherwise invoke ``main()`` with patched sys.argv (keeps Python/MLX/module warm,
        # while honestly reporting dit_resident=False if weights are released after main()).
        persistent_fn = getattr(mod, "run_persistent", None) or getattr(mod, "generate_cached", None)
        main_fn = getattr(mod, "main", None)
        if not callable(persistent_fn) and not callable(main_fn):
            return {"ok": False, "error": "script_missing_main", "fallback_cli": True}

        buf = io.StringIO()
        old_argv = list(sys.argv)
        old_cwd = os.getcwd()
        old_offline = os.environ.get("HF_HUB_OFFLINE")
        os.environ["HF_HUB_OFFLINE"] = "0" if req.get("allow_download") else "1"
        req_cwd = str(req.get("cwd") or self.repo or "").strip()
        tg = time.perf_counter()
        try:
            if req_cwd and os.path.isdir(req_cwd):
                os.chdir(req_cwd)
            sys.argv = [script_path] + cli_args
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                if callable(persistent_fn):
                    persistent_fn(cli_args, self._model_cache)
                else:
                    assert callable(main_fn)
                    main_fn()
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 0
            if code != 0:
                return {
                    "ok": False,
                    "error": f"script_exit_{code}",
                    "log_tail": buf.getvalue()[-2000:],
                    "fallback_cli": True,
                }
        except Exception as exc:                              # noqa: BLE001
            return {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "log_tail": buf.getvalue()[-2000:],
                "fallback_cli": True,
            }
        finally:
            sys.argv = old_argv
            try:
                os.chdir(old_cwd)
            except OSError:
                pass
            if old_offline is None:
                os.environ.pop("HF_HUB_OFFLINE", None)
            else:
                os.environ["HF_HUB_OFFLINE"] = old_offline
            if self.ram_gb < 24.0:
                try:
                    if hasattr(mx, "clear_cache"):
                        mx.clear_cache()
                except Exception:                             # noqa: BLE001
                    pass

        stage_timings["generate_wall_s"] = round(time.perf_counter() - tg, 4)
        out_path = str(req.get("output_path") or "")
        if out_path and not (Path(out_path).is_file() and Path(out_path).stat().st_size > 0):
            return {
                "ok": False,
                "error": "output_missing_or_empty",
                "output_path": out_path,
                "log_tail": buf.getvalue()[-2000:],
                "fallback_cli": True,
            }
        self.jobs_completed += 1
        return {
            "ok": True,
            "output_path": out_path,
            "warm_runtime": was_warm,
            "dit_resident": bool(self._model_cache),
            "rife_applied": want_rife,
            "rife_skipped_double": already_interp,
            "total_s": round(time.perf_counter() - t0, 4),
            "stage_timings": stage_timings,
            "log_tail": buf.getvalue()[-4000:],
            "run_kind": "warm" if was_warm and self.jobs_completed == 2 else ("successive" if was_warm else "cold"),
            "worker_pid": os.getpid(),
        }


def _serve_stdio() -> None:
    # Keep a private handle to the real IPC stdout so stray prints during imports/execution
    # can never corrupt JSON-lines framing.
    proto_out = sys.stdout
    sys.stdout = sys.stderr
    repo = os.environ.get("VYROLA_FASTVIDEO_REPO", "")
    ram_gb = float(os.environ.get("VYROLA_RAM_GB", "16") or 16)
    state = FastMetalWorkerState(repo=repo, ram_gb=ram_gb)
    proto_out.write(json.dumps({"event": "ready", **state.status_dict(), "pid": os.getpid()}) + "\n")
    proto_out.flush()
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {"ok": False, "error": f"bad_json:{exc}"}
        else:
            req_id = req.get("id") or uuid.uuid4().hex[:8]
            resp = state.handle(req)
            resp["id"] = req_id
        proto_out.write(json.dumps(resp) + "\n")
        proto_out.flush()
        if resp.get("shutdown"):
            break


class FastMetalWorkerClient:
    """Thread-safe controller managing one persistent FastMetal isolated Python subprocess."""

    def __init__(self, *, idle_timeout_s: float = 300.0) -> None:
        self.idle_timeout_s = float(idle_timeout_s)
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[str] | None = None
        self._python_exe: str = ""
        self._repo: str = ""
        self._last_used: float = 0.0
        self._status_cache: dict[str, Any] = {}
        self._stderr_tail: list[str] = []

    def is_running(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def status(self) -> dict[str, Any]:
        with self._lock:
            running = self._proc is not None and self._proc.poll() is None
            return {
                "running": running,
                "pid": self._proc.pid if running and self._proc else None,
                "python": self._python_exe if running else "",
                "repo": self._repo if running else "",
                "idle_s": round(max(0.0, time.time() - self._last_used), 1) if running and self._last_used else 0.0,
                **({k: v for k, v in self._status_cache.items() if k != "ok"}),
            }

    def start(self, python_exe: str | Path, *, repo: str | Path = "", ram_gb: float = 16.0, startup_timeout: float = 20.0) -> dict[str, Any]:
        py = str(python_exe)
        repo_s = str(repo or "")
        with self._lock:
            if self._proc is not None and self._proc.poll() is None and self._python_exe == py:
                return {"ok": True, "already_running": True, "pid": self._proc.pid}
            self.stop()
            # Mutual exclusion: release persistent mflux worker before loading FastMetal on compact RAM.
            try:
                from .. import magic_image_engine as mie
                if float(ram_gb or 16.0) < 32.0:
                    mie.release_for_heavy_video()
            except Exception:                                 # noqa: BLE001
                pass
            env = dict(os.environ)
            env["VYROLA_FASTVIDEO_REPO"] = repo_s
            env["VYROLA_RAM_GB"] = str(float(ram_gb or 16.0))
            env.setdefault("PYTHONUNBUFFERED", "1")
            env.setdefault("HF_HUB_OFFLINE", "1")
            # Run this file directly inside the isolated FastVideo venv (no repo package import required).
            worker_file = str(Path(__file__).resolve())
            proc = subprocess.Popen(
                [py, worker_file, "--serve"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                env=env,
                start_new_session=(os.name != "nt"),
            )
            self._proc = proc
            self._python_exe = py
            self._repo = repo_s
            self._last_used = time.time()
            self._stderr_tail = []
            assert proc.stdout is not None
            if proc.stderr is not None:
                def _drain_err(stream: Any, bucket: list[str]) -> None:
                    try:
                        for err_ln in stream:
                            bucket.append(err_ln.rstrip("\r\n"))
                            if len(bucket) > 200:
                                del bucket[:100]
                    except Exception:                         # noqa: BLE001
                        pass
                threading.Thread(target=_drain_err, args=(proc.stderr, self._stderr_tail), daemon=True).start()
            ready_line = self._readline_timeout(proc.stdout, startup_timeout)
            if not ready_line:
                self.stop()
                return {"ok": False, "error": "fastmetal_worker_startup_timeout"}
            try:
                info = json.loads(ready_line)
                self._status_cache = info
                return {"ok": True, "pid": proc.pid, **info}
            except json.JSONDecodeError:
                self.stop()
                return {"ok": False, "error": "fastmetal_worker_bad_ready", "raw": ready_line[:240]}

    @staticmethod
    def _readline_timeout(stream: Any, timeout: float) -> str:
        result: list[str] = []

        def _reader() -> None:
            try:
                result.append(stream.readline())
            except Exception:                                 # noqa: BLE001
                result.append("")

        t = threading.Thread(target=_reader, daemon=True)
        t.start()
        t.join(timeout=max(0.5, float(timeout)))
        return result[0] if result else ""

    def send(self, payload: dict[str, Any], *, timeout: float = 1800.0) -> dict[str, Any]:
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                return {"ok": False, "error": "fastmetal_worker_not_running"}
            assert self._proc.stdin is not None and self._proc.stdout is not None
            req = dict(payload)
            req.setdefault("id", uuid.uuid4().hex[:8])
            try:
                self._proc.stdin.write(json.dumps(req) + "\n")
                self._proc.stdin.flush()
            except OSError as exc:
                self.stop()
                return {"ok": False, "error": f"worker_write_failed:{exc}"}
            line = self._readline_timeout(self._proc.stdout, timeout)
            self._last_used = time.time()
            if not line:
                self.stop()
                return {"ok": False, "error": "worker_timeout_or_eof"}
            try:
                resp = json.loads(line)
                if req.get("cmd") == "status" and resp.get("ok"):
                    self._status_cache = resp
                return resp
            except json.JSONDecodeError as exc:
                return {"ok": False, "error": f"worker_bad_json:{exc}", "raw": line[:240]}

    def unload(self) -> dict[str, Any]:
        if not self.is_running():
            return {"ok": True, "already_stopped": True}
        return self.send({"cmd": "unload"}, timeout=15.0)

    def stop(self) -> bool:
        """Forcefully terminate the worker and its entire process group (real cancel, lock-free)."""
        # Never block on self._lock because send() holds it while awaiting a running generation;
        # killing the process group closes stdout so send() returns immediately.
        proc = self._proc
        self._proc = None
        self._status_cache = {}
        if proc is None or proc.poll() is not None:
            return False
        try:
            if os.name != "nt":
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            else:
                proc.terminate()
            proc.wait(timeout=3.0)
        except Exception:                                     # noqa: BLE001
            try:
                if os.name != "nt":
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                else:
                    proc.kill()
            except Exception:                                 # noqa: BLE001
                pass
        return True


_DEFAULT_WORKER = FastMetalWorkerClient()
atexit.register(_DEFAULT_WORKER.stop)


def get_fastmetal_worker() -> FastMetalWorkerClient:
    return _DEFAULT_WORKER


def stop_fastmetal_worker() -> bool:
    return _DEFAULT_WORKER.stop()


def release_for_other_heavy_engine() -> dict[str, Any]:
    """Unload/stop FastMetal worker before running a heavy image/video engine (e.g. FLUX.2)."""
    was_running = _DEFAULT_WORKER.is_running()
    if was_running:
        _DEFAULT_WORKER.stop()
    return {"ok": True, "released_fastmetal": was_running}


if __name__ == "__main__":
    if "--serve" in sys.argv:
        _serve_stdio()
