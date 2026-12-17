"""NEXORA Magic Smart RAM — cross-platform memory/disk guards & single-heavy-engine slot.

- Uses ``shutil.disk_usage`` (works on Windows, macOS, and Linux — never ``os.statvfs``).
- Detects total AND free RAM (Linux ``/proc/meminfo``, macOS ``vm_stat``, Windows ``GlobalMemoryStatusEx``).
- Ensures only ONE heavy multi-GB AI engine runs at a time, automatically invoking
  the previous engine's unload callback when switching engines.
- Computes honest resolution / scene-length / auto-unload recommendations so
  low-RAM machines stay responsive instead of crashing with OOM.
"""
from __future__ import annotations

import contextlib
import ctypes
import gc
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable, Iterator

_LOCK = threading.Lock()
_HEAVY_HOLDER = ""
_UNLOAD_CALLBACKS: dict[str, Callable[[], object]] = {}


def total_ram_gb() -> float:
    try:
        from mmv.vyrola.estimates import total_ram_gb as ram
        val = ram()
        if val:
            return round(float(val), 2)
    except Exception:                                         # noqa: BLE001
        pass
    if sys.platform.startswith("linux"):
        try:
            text = Path("/proc/meminfo").read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"MemTotal:\s+(\d+)\s+kB", text)
            if m:
                return round(int(m.group(1)) / (1024 * 1024), 2)
        except OSError:
            pass
    elif sys.platform == "darwin":
        try:
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=5).strip()
            return round(int(out) / (1024 ** 3), 2)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    elif os.name == "nt":
        try:
            class _MEM(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = _MEM(dwLength=ctypes.sizeof(_MEM))
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return round(st.ullTotalPhys / (1024 ** 3), 2)
        except Exception:                                     # noqa: BLE001
            pass
    return 0.0


def free_ram_gb() -> float:
    """Return available RAM in GiB (0.0 when unavailable)."""
    if sys.platform.startswith("linux"):
        try:
            text = Path("/proc/meminfo").read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"MemAvailable:\s+(\d+)\s+kB", text) or re.search(r"MemFree:\s+(\d+)\s+kB", text)
            if m:
                return round(int(m.group(1)) / (1024 * 1024), 2)
        except OSError:
            pass
    elif sys.platform == "darwin":
        try:
            out = subprocess.check_output(["vm_stat"], text=True, timeout=5)
            ps = re.search(r"page size of (\d+) bytes", out)
            page_size = int(ps.group(1)) if ps else 16384
            free_pages = 0
            for label in ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable"):
                m = re.search(rf"{label}:\s+(\d+)\.", out)
                if m:
                    free_pages += int(m.group(1))
            if free_pages:
                return round(free_pages * page_size / (1024 ** 3), 2)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    elif os.name == "nt":
        try:
            class _MEM(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = _MEM(dwLength=ctypes.sizeof(_MEM))
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return round(st.ullAvailPhys / (1024 ** 3), 2)
        except Exception:                                     # noqa: BLE001
            pass
    return 0.0


def swap_usage_mb() -> tuple[float, float]:
    """Return ``(used_mb, total_mb)`` of system swap (0.0, 0.0 when unavailable)."""
    if sys.platform == "darwin":
        try:
            out = subprocess.check_output(["sysctl", "-n", "vm.swapusage"], text=True, timeout=5)
            def _to_mb(match: re.Match | None) -> float:
                if not match:
                    return 0.0
                val = float(match.group(1))
                unit = match.group(2).upper()
                if unit == "G":
                    return val * 1024.0
                if unit == "K":
                    return val / 1024.0
                return val
            tot = _to_mb(re.search(r"total\s*=\s*([\d.]+)\s*([KMG])", out, re.I))
            used = _to_mb(re.search(r"used\s*=\s*([\d.]+)\s*([KMG])", out, re.I))
            return round(used, 1), round(tot, 1)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    elif sys.platform.startswith("linux"):
        try:
            text = Path("/proc/meminfo").read_text(encoding="utf-8", errors="ignore")
            mt = re.search(r"SwapTotal:\s+(\d+)\s+kB", text)
            mf = re.search(r"SwapFree:\s+(\d+)\s+kB", text)
            if mt and mf:
                tot = int(mt.group(1)) / 1024.0
                free = int(mf.group(1)) / 1024.0
                return round(max(0.0, tot - free), 1), round(tot, 1)
        except OSError:
            pass
    elif os.name == "nt":
        try:
            class _MEM(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = _MEM(dwLength=ctypes.sizeof(_MEM))
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                tot = max(0, st.ullTotalPageFile - st.ullTotalPhys) / (1024 ** 2)
                used = max(0, (st.ullTotalPageFile - st.ullAvailPageFile) - (st.ullTotalPhys - st.ullAvailPhys)) / (1024 ** 2)
                return round(max(0.0, used), 1), round(max(0.0, tot), 1)
        except Exception:                                     # noqa: BLE001
            pass
    return 0.0, 0.0


def classify_memory_pressure(free_ram_pct: float | None, swap_used_mb: float = 0.0) -> str:
    """Classify real memory pressure into ``normal | warn | critical | unknown``."""
    if free_ram_pct is None and swap_used_mb <= 0:
        return "unknown"
    pct = float(free_ram_pct) if free_ram_pct is not None else 100.0
    swap = float(swap_used_mb or 0.0)
    if pct < 25.0 or swap >= 5120.0:
        return "critical"
    if pct < 38.0 or swap >= 2048.0:
        return "warn"
    return "normal"


def memory_pressure() -> dict:
    """Measure live free RAM percentage, swap usage (MB), and pressure level."""
    tot = total_ram_gb()
    avail = free_ram_gb()
    swap_used, swap_total = swap_usage_mb()
    free_pct: float | None = None
    source = "ram_ratio"
    if sys.platform == "darwin":
        try:
            out = subprocess.check_output(["memory_pressure", "-Q"], text=True, timeout=5)
            m = re.search(r"free percentage:\s*(\d+(?:\.\d+)?)%", out, re.I)
            if m:
                free_pct = round(float(m.group(1)), 1)
                source = "macos_memory_pressure"
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    if free_pct is None and tot > 0 and avail > 0:
        free_pct = round(min(100.0, (avail / tot) * 100.0), 1)
    level = classify_memory_pressure(free_pct, swap_used)
    return {
        "total_ram_gb": tot,
        "free_ram_gb": avail,
        "free_ram_pct": free_pct,
        "swap_used_mb": swap_used,
        "swap_total_mb": swap_total,
        "level": level,
        "source": source,
    }


def free_disk_gb(path: str | Path = ".") -> float:
    """Return free disk space in GiB (cross-platform via ``shutil.disk_usage``)."""
    try:
        target = Path(path).expanduser()
        while not target.exists() and target.parent != target:
            target = target.parent
        return round(shutil.disk_usage(target).free / (1024 ** 3), 1)
    except OSError:                                           # pragma: no cover
        return 0.0


def total_disk_gb(path: str | Path = ".") -> float:
    try:
        target = Path(path).expanduser()
        while not target.exists() and target.parent != target:
            target = target.parent
        return round(shutil.disk_usage(target).total / (1024 ** 3), 1)
    except OSError:                                           # pragma: no cover
        return 0.0


def process_rss_mb() -> float:
    """Current/peak RSS of this Python process in MiB (POSIX; 0.0 if unavailable)."""
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform == "darwin":
            return round(rss / (1024 * 1024), 1)
        return round(rss / 1024, 1)
    except Exception:                                         # noqa: BLE001
        return 0.0


def check_memory_budget(needed_gb: float, *, disk_path: str | Path = ".",
                        disk_margin_gb: float = 2.0,
                        allow_unknown_ram: bool = False) -> dict:
    """Refuse work that cannot fit — never crash with OOM, never fake it."""
    ram = total_ram_gb()
    avail = free_ram_gb()
    disk = free_disk_gb(disk_path)
    ram_unknown = ram <= 0
    if ram_unknown:
        ok_ram = allow_unknown_ram or needed_gb <= 4.0
        ram_pressure = False
    else:
        fits_total = needed_gb <= ram * 0.85
        # Guard against OOM when other apps already hold most RAM (keep 1.5 GB OS headroom on >= 8 GB systems).
        headroom = 1.5 if ram >= 8.0 else 0.5
        fits_avail = True if avail <= 0 else (needed_gb <= max(avail - headroom, 0.5))
        ram_pressure = fits_total and not fits_avail
        ok_ram = fits_total and fits_avail
    ok_disk = (needed_gb + disk_margin_gb) <= disk if disk > 0 else False
    ok = ok_ram and ok_disk
    msg_en = "" if ok else (
        (f"Not enough currently free RAM ({avail:.1f} GB free / {ram:.1f} GB total; needs ~{needed_gb:.1f} GB). "
         "Close heavy apps before retrying.") if ram_pressure else
        f"Not enough resources: needs ~{needed_gb:.1f} GB "
        f"(RAM total {ram:.1f} GB, free {avail:.1f} GB, free disk {disk:.1f} GB)."
    )
    msg_fr = "" if ok else (
        (f"RAM libre actuellement insuffisante ({avail:.1f} Go libres / {ram:.1f} Go totaux ; ~{needed_gb:.1f} Go requis). "
         "Fermez les applications lourdes avant de réessayer.") if ram_pressure else
        f"Ressources insuffisantes : ~{needed_gb:.1f} Go requis "
        f"(RAM totale {ram:.1f} Go, libre {avail:.1f} Go, disque libre {disk:.1f} Go)."
    )
    return {
        "ok": ok, "ok_ram": ok_ram, "ok_disk": ok_disk,
        "ram_gb": ram, "free_ram_gb": avail, "ram_unknown": ram_unknown,
        "disk_gb": disk, "needed_gb": needed_gb,
        "message_en": msg_en, "message_fr": msg_fr,
    }


def smart_ram_recommendation(ram_gb: float | None = None, vram_gb: float = 0.0,
                             *, is_apple_silicon: bool = False,
                             free_ram_pct: float | None = None,
                             swap_used_mb: float | None = None) -> dict:
    """Auto-adapt resolution, scene duration and auto-unload policy to real memory."""
    ram = float(ram_gb) if ram_gb is not None else total_ram_gb()
    effective = ram if is_apple_silicon else (vram_gb if vram_gb > 0 else ram)
    if free_ram_pct is None and swap_used_mb is None and ram_gb is None:
        mp = memory_pressure()
        free_ram_pct = mp.get("free_ram_pct")
        swap_used_mb = mp.get("swap_used_mb", 0.0)
    pressure_level = classify_memory_pressure(free_ram_pct, float(swap_used_mb or 0.0))
    if effective >= 32:
        tier, max_res, max_sec, unload, engines = "high", "1080p", 8, False, ["fastwan", "fastmetal", "phosphene", "wangp"]
        note_fr = f"Mémoire confortable ({effective:.0f} Go) : modèles 5B/14B et 720p/1080p envisageables."
        note_en = f"Generous memory ({effective:.0f} GB): 5B/14B models and 720p/1080p feasible."
    elif effective >= 15:
        tier, max_res, max_sec, unload, engines = "medium", "720p", 5, True, ["fastmetal", "fastwan", "phosphene", "wangp"]
        note_fr = f"Mémoire standard ({effective:.0f} Go) : un seul moteur lourd à la fois, déchargement auto actif, privilégier 480p–720p."
        note_en = f"Standard memory ({effective:.0f} GB): one heavy engine at a time, auto-unload enabled, prefer 480p–720p."
    elif effective >= 8:
        tier, max_res, max_sec, unload, engines = "low", "480p", 4, True, ["fastwan", "ffmpeg_motion"]
        note_fr = f"Mémoire limitée ({effective:.0f} Go) : 480p max, mode EXPRESS/FFmpeg ou modèle quantifié très léger."
        note_en = f"Limited memory ({effective:.0f} GB): 480p max, EXPRESS/FFmpeg or heavily quantized small model."
    else:
        tier, max_res, max_sec, unload, engines = "minimal", "480p", 4, True, ["ffmpeg_motion"]
        note_fr = f"Mémoire insuffisante pour l'IA vidéo locale ({effective:.1f} Go) : animatique FFmpeg uniquement."
        note_en = f"Insufficient memory for local AI video ({effective:.1f} GB): FFmpeg animatic only."
    mem_warn_fr = ""
    mem_warn_en = ""
    if pressure_level in ("warn", "critical"):
        pct_str = f"{free_ram_pct:.0f}%" if free_ram_pct is not None else "?"
        sw_str = f"{swap_used_mb:.0f} Mo" if swap_used_mb else "0 Mo"
        mem_warn_fr = (f"Pression mémoire { 'critique' if pressure_level == 'critical' else 'élevée' } "
                       f"({pct_str} libre, swap {sw_str}) : fermez les applications lourdes pour éviter le ralentissement sur disque.")
        mem_warn_en = (f"{ 'Critical' if pressure_level == 'critical' else 'High' } memory pressure "
                       f"({pct_str} free, swap {swap_used_mb or 0:.0f} MB): close heavy apps to avoid swap thrashing.")
    return {
        "tier": tier,
        "ram_gb": ram,
        "free_ram_gb": free_ram_gb(),
        "free_ram_pct": free_ram_pct,
        "swap_used_mb": round(float(swap_used_mb or 0.0), 1),
        "memory_pressure": pressure_level,
        "memory_warning_fr": mem_warn_fr,
        "memory_warning_en": mem_warn_en,
        "vram_gb": vram_gb,
        "memory_architecture": "unified" if is_apple_silicon else ("discrete" if vram_gb > 0 else "shared_cpu"),
        "effective_gb": round(effective, 1),
        "recommended_resolution": max_res,
        "max_scene_seconds": max_sec,
        "auto_unload": unload,
        "one_heavy_at_a_time": True,
        "candidate_engines": engines,
        "note_fr": note_fr,
        "note_en": note_en,
    }


def current_heavy_holder() -> str:
    with _LOCK:
        return _HEAVY_HOLDER


def one_heavy_engine_at_a_time(engine_id: str, *,
                               unload_cb: Callable[[], object] | None = None,
                               auto_unload_previous: bool = False) -> dict:
    """Serialize multi-GB model engines (FastWan, FastMetal, Phosphene, WanGP, ComfyUI)."""
    global _HEAVY_HOLDER
    with _LOCK:
        if _HEAVY_HOLDER and _HEAVY_HOLDER != engine_id:
            if auto_unload_previous:
                prev = _HEAVY_HOLDER
                cb = _UNLOAD_CALLBACKS.pop(prev, None)
                if cb is not None:
                    try:
                        cb()
                    except Exception:                         # noqa: BLE001
                        pass
                gc.collect()
                _HEAVY_HOLDER = ""
            else:
                return {
                    "ok": False, "holder": _HEAVY_HOLDER,
                    "message_en": f"Heavy engine '{_HEAVY_HOLDER}' is already active — wait or stop it.",
                    "message_fr": f"Le moteur lourd '{_HEAVY_HOLDER}' est déjà actif — attendez ou arrêtez-le.",
                }
        _HEAVY_HOLDER = engine_id
        if unload_cb is not None:
            _UNLOAD_CALLBACKS[engine_id] = unload_cb
        return {"ok": True, "holder": engine_id, "message_en": "", "message_fr": ""}


def release_heavy_engine(engine_id: str, *, run_gc: bool = True) -> None:
    global _HEAVY_HOLDER
    with _LOCK:
        if _HEAVY_HOLDER == engine_id:
            cb = _UNLOAD_CALLBACKS.pop(engine_id, None)
            if cb is not None:
                try:
                    cb()
                except Exception:                             # noqa: BLE001
                    pass
            _HEAVY_HOLDER = ""
    if run_gc:
        gc.collect()


@contextlib.contextmanager
def heavy_engine_guard(engine_id: str, *, needed_gb: float = 0.0,
                       disk_path: str | Path = ".",
                       unload_cb: Callable[[], object] | None = None,
                       auto_unload_previous: bool = False) -> Iterator[dict]:
    """Context manager guaranteeing memory check, exclusive slot and clean unload."""
    if needed_gb > 0:
        budget = check_memory_budget(needed_gb, disk_path=disk_path)
        if not budget["ok"]:
            raise ValueError(budget["message_fr"] or budget["message_en"])
    lock = one_heavy_engine_at_a_time(engine_id, unload_cb=unload_cb,
                                      auto_unload_previous=auto_unload_previous)
    if not lock["ok"]:
        raise ValueError(lock["message_fr"] or lock["message_en"])
    before_mb = process_rss_mb()
    info = {"engine": engine_id, "rss_before_mb": before_mb, "rss_after_mb": before_mb}
    try:
        yield info
    finally:
        release_heavy_engine(engine_id)
        info["rss_after_mb"] = process_rss_mb()
