"""Persistent JSON-lines IPC worker for ``mflux`` (FLUX.2-klein-4B / Z-Image-Turbo).

Launched inside the **user's own** ``mflux`` Python virtualenv (e.g.
``~/AI-ENGINES/mflux/.venv/bin/python``) so ``mflux >= 0.24`` (which requires
Pillow >= 13 and MLX >= 0.32) never conflicts with VYROLA's core environment.

Protocol (newline-delimited JSON on stdin -> stdout; all diagnostic logs go to stderr):
- Request: ``{"id": "...", "cmd": "ping" | "capabilities" | "unload" | "generate" | "quit", ...}``
- Events:
  - ``{"id": "...", "event": "stage", "stage": "load|encode|ref_encode|denoise|decode|save"}``
  - ``{"id": "...", "event": "step", "step": 1, "total": 4, "elapsed_s": 8.1}``
  - ``{"id": "...", "event": "preview", "path": "/tmp/...", "step": 2, "total": 4}``
  - ``{"id": "...", "event": "result", "ok": true, ...}``
  - ``{"id": "...", "event": "error", "ok": false, "error": "..."}``

Honesty & fidelity notes:
- ``compute_precision="float16"`` runs only attention/FFN inner matmuls in FP16
  while keeping the FLUX.2 residual stream in BF16 (MFLUX PR #820). On Mac M2
  16 GB, the user's real baselines (39.66 s T2I / 71.39 s edit) ALREADY used
  ``float16``; VYROLA passes it to match that baseline, NOT as a claimed extra win.
- ``use_kv_cache`` (``Flux2KVCache``) is **experimental and OFF by default** for
  ``flux2-klein-4b`` because only ``flux2-klein-9b-kv`` (non-commercial) was
  explicitly tuned for isolated KV-cached reference editing.
- ``early_exit_text_encoder`` stops ``Qwen3TextEncoder`` right after layer 27
  (index 26) when ``hidden_state_layers=(9, 18, 27)`` so layers 28..35 and the
  final norm (discarded immediately upstream) are not computed. Always A/B
  verifiable via ``tools/bench-flux2-m2.py``.
- ``HF_HUB_OFFLINE=1`` and ``TRANSFORMERS_OFFLINE=1`` remain enforced unless the
  caller explicitly sends ``allow_download=true``.
"""
from __future__ import annotations

import collections
import gc
import hashlib
import inspect
import json
import os
import sys
import time
from pathlib import Path
from typing import Any


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _peak_mlx_mb(mx: Any) -> float | None:
    try:
        if hasattr(mx, "get_peak_memory"):
            return round(float(mx.get_peak_memory()) / (1024 ** 2), 1)
        if hasattr(mx, "metal") and hasattr(mx.metal, "get_peak_memory"):
            return round(float(mx.metal.get_peak_memory()) / (1024 ** 2), 1)
    except Exception:                                         # noqa: BLE001
        pass
    return None


def _reset_peak_mlx(mx: Any) -> None:
    try:
        if hasattr(mx, "reset_peak_memory"):
            mx.reset_peak_memory()
        elif hasattr(mx, "metal") and hasattr(mx.metal, "reset_peak_memory"):
            mx.metal.reset_peak_memory()
    except Exception:                                         # noqa: BLE001
        pass


def _clear_mlx(mx: Any) -> None:
    try:
        if hasattr(mx, "clear_cache"):
            mx.clear_cache()
        elif hasattr(mx, "metal") and hasattr(mx.metal, "clear_cache"):
            mx.metal.clear_cache()
    except Exception:                                         # noqa: BLE001
        pass


def _apply_memory_limits(mx: Any, memory_limit_mb: int | None, cache_limit_mb: int | None) -> None:
    try:
        if memory_limit_mb and memory_limit_mb > 0 and hasattr(mx, "set_memory_limit"):
            mx.set_memory_limit(int(memory_limit_mb) * 1024 * 1024)
        if cache_limit_mb is not None and cache_limit_mb >= 0 and hasattr(mx, "set_cache_limit"):
            mx.set_cache_limit(int(cache_limit_mb) * 1024 * 1024)
    except Exception:                                         # noqa: BLE001
        pass


def _probe_capabilities() -> dict[str, Any]:
    info: dict[str, Any] = {
        "python": sys.version.split()[0],
        "mlx_available": False,
        "mflux_available": False,
        "mlx_taef_available": False,
        "mflux_version": "",
        "mlx_version": "",
        "supports_compute_precision": False,
        "supports_small_decoder": False,
        "supports_small_text_encoder": False,
        "supports_kv_cache_arg": False,
        "supports_z_image": False,
    }
    try:
        import mlx.core as mx
        info["mlx_available"] = True
        info["mlx_version"] = str(getattr(mx, "__version__", ""))
        try:
            import importlib.metadata as md
            info["mlx_version"] = info["mlx_version"] or md.version("mlx")
        except Exception:                                     # noqa: BLE001
            pass
    except Exception as exc:                                  # noqa: BLE001
        info["mlx_error"] = str(exc)
    try:
        import importlib.metadata as md
        info["mflux_version"] = md.version("mflux")
        info["mflux_available"] = True
    except Exception:                                         # noqa: BLE001
        pass
    try:
        from mflux.models.flux2.variants.txt2img.flux2_klein import Flux2Klein
        sig = inspect.signature(Flux2Klein.__init__)
        info["supports_compute_precision"] = "compute_precision" in sig.parameters
        info["supports_small_decoder"] = "small_decoder" in sig.parameters
        info["supports_small_text_encoder"] = "small_text_encoder" in sig.parameters
    except Exception as exc:                                  # noqa: BLE001
        info["flux2_error"] = str(exc)
    try:
        from mflux.models.flux2.variants.edit.flux2_klein_edit import Flux2KleinEdit
        esig = inspect.signature(Flux2KleinEdit.generate_image)
        info["supports_kv_cache_arg"] = "use_kv_cache" in esig.parameters
    except Exception:                                         # noqa: BLE001
        pass
    try:
        import mflux.models.z_image  # noqa: F401
        info["supports_z_image"] = True
    except Exception:                                         # noqa: BLE001
        pass
    try:
        import mlx_taef  # noqa: F401
        info["mlx_taef_available"] = True
    except Exception:                                         # noqa: BLE001
        pass
    return info


class PersistentMfluxWorker:
    """Keeps one FLUX.2-klein-4B (or Z-Image) instance resident across T2I & Edit calls."""

    def __init__(self) -> None:
        self.model: Any = None
        self.model_key: tuple[Any, ...] | None = None
        self.prompt_cache: collections.OrderedDict[str, tuple[Any, Any]] = collections.OrderedDict()
        self.ref_latent_cache: collections.OrderedDict[str, tuple[Any, Any]] = collections.OrderedDict()
        # Experimental cross-scene Flux2KVCache store: key -> (kv_cache_obj, approx_mb)
        self.ref_kv_cache: collections.OrderedDict[str, tuple[Any, float]] = collections.OrderedDict()
        self.max_prompt_entries = 64
        self.max_ref_latent_entries = 24
        self.max_ref_kv_mb = 512.0

    def unload(self) -> dict[str, Any]:
        had_model = self.model is not None
        self.model = None
        self.model_key = None
        self.prompt_cache.clear()
        self.ref_latent_cache.clear()
        self.ref_kv_cache.clear()
        gc.collect()
        try:
            import mlx.core as mx
            _clear_mlx(mx)
        except Exception:                                     # noqa: BLE001
            pass
        return {"ok": True, "unloaded": had_model}

    def _evict_kv_for(self, needed_mb: float) -> None:
        def _total() -> float:
            return sum(mb for _, mb in self.ref_kv_cache.values())
        while self.ref_kv_cache and (_total() + needed_mb) > self.max_ref_kv_mb:
            self.ref_kv_cache.popitem(last=False)

    def _ensure_loaded(self, req: dict[str, Any], req_id: str) -> tuple[Any, float, bool]:
        import mlx.core as mx
        model_id = str(req.get("model_id") or "flux2_klein_4b")
        quantize = req.get("quantize", 4)
        quantize_int = int(quantize) if quantize not in (None, "", 0, "none", "bf16") else None
        compute_prec_name = str(req.get("compute_precision") or "").strip().lower()
        compute_prec = mx.float16 if compute_prec_name == "float16" else None
        small_text_encoder = bool(req.get("small_text_encoder", False))
        small_decoder = bool(req.get("small_decoder", False))
        model_path = str(req.get("model_path") or "").strip() or None
        key = (model_id, quantize_int, compute_prec_name, small_text_encoder, small_decoder, model_path)

        if self.model is not None and self.model_key == key:
            return self.model, 0.0, True

        self.unload()
        _emit({"id": req_id, "event": "stage", "stage": "load"})
        _apply_memory_limits(mx, req.get("memory_limit_mb"), req.get("cache_limit_mb"))
        self.max_ref_kv_mb = float(req.get("max_ref_kv_mb", 512.0))
        t0 = time.perf_counter()

        if model_id == "flux2_klein_4b":
            from mflux.models.common.config.model_config import ModelConfig
            from mflux.models.flux2.variants.txt2img.flux2_klein import Flux2Klein
            kwargs: dict[str, Any] = {
                "quantize": quantize_int,
                "model_path": model_path,
                "model_config": ModelConfig.flux2_klein_4b(),
            }
            sig = inspect.signature(Flux2Klein.__init__)
            if "compute_precision" in sig.parameters and compute_prec is not None:
                kwargs["compute_precision"] = compute_prec
            if "small_text_encoder" in sig.parameters and small_text_encoder:
                kwargs["small_text_encoder"] = True
            if "small_decoder" in sig.parameters and small_decoder:
                kwargs["small_decoder"] = True
            self.model = Flux2Klein(**kwargs)
        elif model_id == "z_image_turbo":
            from mflux.models.z_image.variants.turbo.z_image_turbo import ZImageTurbo
            kwargs = {"quantize": quantize_int, "model_path": model_path}
            sig = inspect.signature(ZImageTurbo.__init__)
            if "compute_precision" in sig.parameters and compute_prec is not None:
                kwargs["compute_precision"] = compute_prec
            self.model = ZImageTurbo(**kwargs)
        else:
            raise ValueError(f"Unsupported persistent model_id: {model_id}")

        self.model_key = key
        return self.model, round(time.perf_counter() - t0, 3), False

    def _encode_flux2_prompt(
        self,
        model: Any,
        prompt: str,
        *,
        max_seq_len: int = 512,
        early_exit: bool = False,
        cache_dir: Path | None = None,
    ) -> tuple[Any, Any, bool, float, int]:
        import mlx.core as mx
        import numpy as np
        from mflux.models.flux2.model.flux2_text_encoder.prompt_encoder import Flux2PromptEncoder

        is_small = bool(getattr(model, "small_text_encoder", False))
        eff_max = min(int(max_seq_len), 256) if is_small else int(max_seq_len)
        digest = hashlib.sha256(
            json.dumps({
                "p": prompt, "l": eff_max, "ee": early_exit,
                "sm": is_small, "mk": self.model_key,
            }, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:32]

        if digest in self.prompt_cache:
            self.prompt_cache.move_to_end(digest)
            pe, ti = self.prompt_cache[digest]
            return pe, ti, True, 0.0, int(pe.shape[1])

        disk_file = (cache_dir / f"flux2_txt_{digest}.npz") if cache_dir else None
        if disk_file and disk_file.is_file():
            try:
                t0 = time.perf_counter()
                data = np.load(disk_file)
                pe = mx.array(data["prompt_embeds"]).astype(mx.bfloat16)
                ti = mx.array(data["text_ids"]).astype(mx.int32)
                mx.eval(pe, ti)
                self.prompt_cache[digest] = (pe, ti)
                return pe, ti, True, round(time.perf_counter() - t0, 3), int(pe.shape[1])
            except Exception:                                 # noqa: BLE001
                pass

        t0 = time.perf_counter()
        layers_out = (9, 18, 27)
        if is_small or not early_exit or not hasattr(model.text_encoder, "layers"):
            pe, ti = Flux2PromptEncoder.encode_prompt(
                prompt=prompt,
                tokenizer=model.tokenizers["qwen3"],
                text_encoder=model.text_encoder,
                num_images_per_prompt=1,
                max_sequence_length=eff_max,
                text_encoder_out_layers=layers_out,
            )
        else:
            # Early-exit after max(layers_out) == 27: layers 28..35 and self.norm are
            # computed and immediately discarded by upstream Qwen3TextEncoder.__call__.
            tok = model.tokenizers["qwen3"].tokenize(prompt=prompt, max_length=eff_max)
            te = model.text_encoder
            input_ids = tok.input_ids
            attention_mask = tok.attention_mask
            bsz, seq_len = input_ids.shape
            hidden = te.embed_tokens(input_ids)
            if attention_mask is None:
                attention_mask = mx.ones((bsz, seq_len), dtype=mx.int32)
            mdtype = hidden.dtype
            pad_mask = mx.where(
                attention_mask == 1,
                mx.zeros(attention_mask.shape, dtype=mdtype),
                mx.full(attention_mask.shape, -float("inf"), dtype=mdtype),
            )
            pad_mask = mx.expand_dims(mx.expand_dims(pad_mask, axis=1), axis=1)
            if seq_len == 1:
                causal = mx.zeros((bsz, 1, 1, 1), dtype=mdtype)
            else:
                idx = mx.arange(seq_len, dtype=mx.int32)
                causal = mx.where(mx.expand_dims(idx, 0) > mx.expand_dims(idx, 1),
                                  mx.full((seq_len, seq_len), -float("inf"), dtype=mdtype),
                                  mx.zeros((seq_len, seq_len), dtype=mdtype))
                causal = mx.broadcast_to(mx.expand_dims(mx.expand_dims(causal, 0), 0), (bsz, 1, seq_len, seq_len))
            attn_4d = causal + pad_mask
            pos_ids = mx.broadcast_to(mx.expand_dims(mx.arange(seq_len, dtype=mx.int32), 0), (bsz, seq_len))
            pos_emb = te.rotary_emb(hidden, pos_ids)
            captured: dict[int, Any] = {}
            stop_at = max(layers_out)
            for layer_num, layer in enumerate(te.layers[:stop_at], start=1):
                hidden, _ = layer(hidden, attn_4d, pos_emb, past_key_value=None)
                if layer_num in layers_out:
                    captured[layer_num] = hidden
            stacked = mx.stack([captured[i] for i in layers_out], axis=1)
            pe = mx.transpose(stacked, (0, 2, 1, 3)).reshape(bsz, seq_len, len(layers_out) * stacked.shape[-1])
            ti = Flux2PromptEncoder.prepare_text_ids(pe)

        mx.eval(pe, ti)
        dt = round(time.perf_counter() - t0, 3)
        self.prompt_cache[digest] = (pe, ti)
        while len(self.prompt_cache) > self.max_prompt_entries:
            self.prompt_cache.popitem(last=False)
        if disk_file:
            try:
                disk_file.parent.mkdir(parents=True, exist_ok=True)
                np.savez(disk_file, prompt_embeds=np.asarray(pe.astype(mx.float32)), text_ids=np.asarray(ti))
            except Exception:                                 # noqa: BLE001
                pass
        return pe, ti, False, dt, int(pe.shape[1])

    def _encode_flux2_refs(self, model: Any, ref_paths: list[str]) -> tuple[Any, Any, bool, float, str]:
        import mlx.core as mx
        from mflux.models.flux2.variants.edit.flux2_klein_edit_helpers import _Flux2KleinEditHelpers

        hashes = [_file_sha256(p) for p in ref_paths]
        ref_key = hashlib.sha256("|".join(hashes).encode("utf-8")).hexdigest()[:32]
        if ref_key in self.ref_latent_cache:
            self.ref_latent_cache.move_to_end(ref_key)
            lat, ids = self.ref_latent_cache[ref_key]
            return lat, ids, True, 0.0, ref_key
        t0 = time.perf_counter()
        lat, ids = _Flux2KleinEditHelpers.prepare_reference_image_conditioning(
            vae=model.vae,
            tiling_config=model.tiling_config,
            image_paths=ref_paths,
            batch_size=1,
        )
        mx.eval(lat, ids)
        dt = round(time.perf_counter() - t0, 3)
        self.ref_latent_cache[ref_key] = (lat, ids)
        while len(self.ref_latent_cache) > self.max_ref_latent_entries:
            self.ref_latent_cache.popitem(last=False)
        return lat, ids, False, dt, ref_key

    def _generate_flux2(self, model: Any, req: dict[str, Any], req_id: str) -> dict[str, Any]:
        import mlx.core as mx
        from mflux.models.common.config.config import Config
        from mflux.utils.apple_silicon import AppleSiliconUtil
        from mflux.utils.image_util import ImageUtil

        prompt = str(req["prompt"])
        out_path = Path(req["output_path"]).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        width = int(req.get("width", 1024))
        height = int(req.get("height", 576))
        steps = int(req.get("steps", 4))
        seed = int(req.get("seed", 42))
        guidance = float(req.get("guidance", 1.0))
        ref_paths = [str(Path(p).expanduser().resolve()) for p in (req.get("reference_images") or []) if p and Path(p).is_file()]
        image_strength = req.get("image_strength")
        use_img2img = bool(ref_paths and image_strength is not None and 0.0 < float(image_strength) < 1.0)
        use_edit = bool(ref_paths and not use_img2img)
        max_seq_len = int(req.get("max_sequence_length", 512))
        early_exit = bool(req.get("early_exit_text_encoder", False))
        # Experimental — strictly OFF unless caller explicitly opts in.
        use_kv_cache = bool(req.get("use_kv_cache", False)) and use_edit
        reuse_kv_cache = bool(req.get("reuse_kv_cache", False)) and use_kv_cache
        exp_compile = req.get("experimental_compile", None)
        cache_dir = Path(req["prompt_cache_dir"]).expanduser() if req.get("prompt_cache_dir") else None
        preview_dir = Path(req["preview_dir"]).expanduser() if req.get("preview_dir") else None
        use_taef_preview = bool(req.get("live_preview", False) and preview_dir)

        taef_decoder = None
        if use_taef_preview:
            try:
                from mlx_taef import TAEF2
                taef_decoder = TAEF2.from_pretrained()
                preview_dir.mkdir(parents=True, exist_ok=True)
            except Exception:                                 # noqa: BLE001
                taef_decoder = None

        config = Config(
            model_config=model.model_config,
            num_inference_steps=steps,
            height=height,
            width=width,
            guidance=guidance,
            image_path=ref_paths[0] if use_img2img else None,
            image_strength=float(image_strength) if use_img2img else None,
            scheduler="flow_match_euler_discrete",
        )

        # 1. Text encode (cached)
        _emit({"id": req_id, "event": "stage", "stage": "encode"})
        prompt_embeds, text_ids, prompt_hit, encode_s, txt_tokens = self._encode_flux2_prompt(
            model, prompt, max_seq_len=max_seq_len, early_exit=early_exit, cache_dir=cache_dir,
        )

        # 2. Latents
        if use_img2img:
            latents, latent_ids, latent_h, latent_w = model._prepare_img2img_latents(seed=seed, config=config)
        else:
            from mflux.models.flux2.latent_creator.flux2_latent_creator import Flux2LatentCreator
            latents, latent_ids, latent_h, latent_w = Flux2LatentCreator.prepare_packed_latents(
                seed=seed, height=config.height, width=config.width, batch_size=1,
            )

        # 3. Reference encode (cached)
        image_latents = image_latent_ids = None
        ref_latent_hit = False
        ref_kv_hit = False
        ref_encode_s = 0.0
        ref_tokens = 0
        kv_cache = None
        kv_key = ""
        if use_edit:
            _emit({"id": req_id, "event": "stage", "stage": "ref_encode"})
            image_latents, image_latent_ids, ref_latent_hit, ref_encode_s, ref_key = self._encode_flux2_refs(
                model, ref_paths
            )
            ref_tokens = int(image_latents.shape[1])
            if use_kv_cache:
                from mflux.models.flux2.model.flux2_transformer.flux2_kv_cache import Flux2KVCache
                approx_mb = ref_tokens * (
                    len(model.transformer.transformer_blocks) + len(model.transformer.single_transformer_blocks)
                ) * 2 * int(model.transformer.inner_dim) * 2 / (1024 ** 2)
                kv_key = f"{ref_key}:{self.model_key}"
                if reuse_kv_cache and kv_key in self.ref_kv_cache:
                    self.ref_kv_cache.move_to_end(kv_key)
                    kv_cache, _ = self.ref_kv_cache[kv_key]
                    ref_kv_hit = True
                else:
                    if approx_mb <= self.max_ref_kv_mb or not reuse_kv_cache:
                        kv_cache = Flux2KVCache(
                            num_double_layers=len(model.transformer.transformer_blocks),
                            num_single_layers=len(model.transformer.single_transformer_blocks),
                        )
                    else:
                        use_kv_cache = False

        # 4. Denoising
        _emit({"id": req_id, "event": "stage", "stage": "denoise"})
        transformer = model.transformer
        allow_compile = (not AppleSiliconUtil.is_m1_or_m2()) if exp_compile is None else bool(exp_compile)

        def _raw_t2i(lat, lid, pe, tid, ts):
            return transformer(hidden_states=lat, encoder_hidden_states=pe, timestep=ts, img_ids=lid, txt_ids=tid, guidance=None)

        def _raw_edit(lat, ilat, lid, ilid, pe, tid, ts, kvc=None):
            hs = mx.concatenate([lat, ilat], axis=1)
            ids = mx.concatenate([lid, ilid], axis=1)
            out = transformer(hidden_states=hs, encoder_hidden_states=pe, timestep=ts, img_ids=ids, txt_ids=tid, guidance=None, kv_cache=kvc)
            return out[:, : lat.shape[1]]

        def _raw_edit_cached(lat, lid, pe, tid, ts, kvc):
            out = transformer(hidden_states=lat, encoder_hidden_states=pe, timestep=ts, img_ids=lid, txt_ids=tid, guidance=None, kv_cache=kvc)
            return out[:, : lat.shape[1]]

        pred_t2i = mx.compile(_raw_t2i) if (allow_compile and not use_edit) else _raw_t2i
        pred_edit = mx.compile(_raw_edit) if (allow_compile and use_edit and not use_kv_cache) else _raw_edit

        t_denoise = time.perf_counter()
        step_times: list[float] = []
        time_steps = list(config.time_steps)
        for step_idx, t in enumerate(time_steps):
            ts0 = time.perf_counter()
            timestep = config.scheduler.timesteps[t]
            if not use_edit:
                noise = pred_t2i(latents, latent_ids, prompt_embeds, text_ids, timestep)
                cache_arrays = []
            elif use_kv_cache and kv_cache is not None and not ref_kv_hit and step_idx == 0:
                kv_cache.configure(mode="extract", num_ref_tokens=ref_tokens)
                noise = _raw_edit(latents, image_latents, latent_ids, image_latent_ids, prompt_embeds, text_ids, timestep, kv_cache)
                cache_arrays = list(kv_cache.arrays())
            elif use_kv_cache and kv_cache is not None:
                kv_cache.configure(mode="cached", num_ref_tokens=ref_tokens)
                noise = _raw_edit_cached(latents, latent_ids, prompt_embeds, text_ids, timestep, kv_cache)
                cache_arrays = []
            else:
                noise = pred_edit(latents, image_latents, latent_ids, image_latent_ids, prompt_embeds, text_ids, timestep, None)
                cache_arrays = []

            latents = config.scheduler.step(noise=noise, timestep=t, latents=latents, sigmas=config.scheduler.sigmas)
            if cache_arrays:
                mx.eval(latents, *cache_arrays)
                if reuse_kv_cache and kv_key:
                    approx_mb = ref_tokens * (
                        len(transformer.transformer_blocks) + len(transformer.single_transformer_blocks)
                    ) * 2 * int(transformer.inner_dim) * 2 / (1024 ** 2)
                    self._evict_kv_for(approx_mb)
                    if approx_mb <= self.max_ref_kv_mb:
                        self.ref_kv_cache[kv_key] = (kv_cache, approx_mb)
            else:
                mx.eval(latents)

            sdt = round(time.perf_counter() - ts0, 3)
            step_times.append(sdt)
            _emit({"id": req_id, "event": "step", "step": step_idx + 1, "total": len(time_steps), "elapsed_s": sdt})
            if taef_decoder is not None and preview_dir is not None:
                try:
                    packed = latents.reshape(latents.shape[0], latent_h, latent_w, latents.shape[-1]).transpose(0, 3, 1, 2)
                    unpacked = model.vae.unpack_packed_latents(packed)
                    prev_img = taef_decoder.decode_to_pil(unpacked) if hasattr(taef_decoder, "decode_to_pil") else None
                    if prev_img is not None:
                        pp = preview_dir / f"preview_{req_id}_step{step_idx + 1}.jpg"
                        prev_img.save(pp, quality=80)
                        _emit({"id": req_id, "event": "preview", "path": str(pp), "step": step_idx + 1, "total": len(time_steps)})
                except Exception:                             # noqa: BLE001
                    pass

        denoise_s = round(time.perf_counter() - t_denoise, 3)
        del pred_t2i, pred_edit

        # 5. Decode
        _emit({"id": req_id, "event": "stage", "stage": "decode"})
        t_dec = time.perf_counter()
        packed_latents = latents.reshape(latents.shape[0], latent_h, latent_w, latents.shape[-1]).transpose(0, 3, 1, 2)
        decoded = model.vae.decode_packed_latents(packed_latents, tiling_config=model.tiling_config)
        mx.eval(decoded)
        decode_s = round(time.perf_counter() - t_dec, 3)

        # 6. Save
        _emit({"id": req_id, "event": "stage", "stage": "save"})
        gen_img = ImageUtil.to_image(
            decoded_latents=decoded,
            config=config,
            seed=seed,
            prompt=prompt,
            negative_prompt=None,
            quantization=getattr(model, "bits", None),
            image_paths=ref_paths if use_edit else None,
            image_path=config.image_path,
            generation_time=denoise_s,
            generation_parameters=model._generation_parameters() if hasattr(model, "_generation_parameters") else {},
        )
        gen_img.save(str(out_path))
        if not reuse_kv_cache:
            kv_cache = None
        if bool(req.get("clear_cache_after", False)):
            _clear_mlx(mx)

        return {
            "ok": True,
            "output": str(out_path),
            "bytes": out_path.stat().st_size,
            "width": width,
            "height": height,
            "steps": len(time_steps),
            "used_edit": use_edit,
            "used_img2img": use_img2img,
            "used_kv_cache": bool(use_kv_cache),
            "img_tokens": int(latents.shape[1]),
            "ref_tokens": ref_tokens,
            "txt_tokens": txt_tokens,
            "prompt_cache_hit": prompt_hit,
            "ref_latent_hit": ref_latent_hit,
            "ref_kv_hit": ref_kv_hit,
            "early_exit_text_encoder": early_exit,
            "encode_s": encode_s,
            "ref_encode_s": ref_encode_s,
            "denoise_s": denoise_s,
            "decode_s": decode_s,
            "step_times_s": step_times,
        }

    def handle(self, req: dict[str, Any]) -> dict[str, Any]:
        req_id = str(req.get("id") or "0")
        cmd = str(req.get("cmd") or "").strip().lower()
        if cmd == "ping":
            return {"ok": True, "alive": True, "loaded_model": self.model_key[0] if self.model_key else None}
        if cmd == "capabilities":
            return {"ok": True, **_probe_capabilities()}
        if cmd == "unload":
            return self.unload()
        if cmd == "preencode":
            prompts = [str(p).strip() for p in (req.get("prompts") or []) if str(p).strip()]
            unique = list(dict.fromkeys(prompts))
            if not unique:
                return {"ok": True, "encoded": 0, "cache_hits": 0, "elapsed_s": 0.0}
            if req.get("allow_download"):
                os.environ.pop("HF_HUB_OFFLINE", None)
                os.environ.pop("TRANSFORMERS_OFFLINE", None)
            else:
                os.environ["HF_HUB_OFFLINE"] = "1"
                os.environ["TRANSFORMERS_OFFLINE"] = "1"
            t0 = time.perf_counter()
            model, load_s, model_hit = self._ensure_loaded(req, req_id)
            model_id = str(req.get("model_id") or "flux2_klein_4b")
            if model_id != "flux2_klein_4b":
                return {"ok": True, "encoded": 0, "cache_hits": 0, "skipped": True,
                        "reason": "only_flux2_klein_4b_supported", "load_s": load_s,
                        "elapsed_s": round(time.perf_counter() - t0, 3)}
            max_seq = int(req.get("max_sequence_length") or 512)
            early_exit = bool(req.get("early_exit_text_encoder", False))
            cache_dir = Path(req["prompt_cache_dir"]).expanduser().resolve() if req.get("prompt_cache_dir") else None
            encoded = 0
            hits = 0
            for idx, ptxt in enumerate(unique):
                _, _, hit, _, _ = self._encode_flux2_prompt(
                    model, ptxt, max_seq_len=max_seq, early_exit=early_exit, cache_dir=cache_dir,
                )
                if hit:
                    hits += 1
                else:
                    encoded += 1
                _emit({"id": req_id, "event": "preencode_progress", "done": idx + 1, "total": len(unique)})
            return {
                "ok": True, "total": len(unique), "encoded": encoded, "cache_hits": hits,
                "load_s": load_s, "model_cache_hit": model_hit,
                "elapsed_s": round(time.perf_counter() - t0, 3),
            }
        if cmd == "generate":
            if req.get("allow_download"):
                os.environ.pop("HF_HUB_OFFLINE", None)
                os.environ.pop("TRANSFORMERS_OFFLINE", None)
            else:
                os.environ["HF_HUB_OFFLINE"] = "1"
                os.environ["TRANSFORMERS_OFFLINE"] = "1"
            import mlx.core as mx
            _reset_peak_mlx(mx)
            t_all = time.perf_counter()
            model, load_s, model_hit = self._ensure_loaded(req, req_id)
            model_id = str(req.get("model_id") or "flux2_klein_4b")
            if model_id == "flux2_klein_4b":
                res = self._generate_flux2(model, req, req_id)
            else:
                out_path = Path(req["output_path"]).expanduser().resolve()
                out_path.parent.mkdir(parents=True, exist_ok=True)
                t0 = time.perf_counter()
                img = model.generate_image(
                    seed=int(req.get("seed", 42)),
                    prompt=str(req["prompt"]),
                    num_inference_steps=int(req.get("steps", 8)),
                    width=int(req.get("width", 1024)),
                    height=int(req.get("height", 576)),
                )
                img.save(str(out_path))
                res = {
                    "ok": True, "output": str(out_path), "bytes": out_path.stat().st_size,
                    "width": int(req.get("width", 1024)), "height": int(req.get("height", 576)),
                    "steps": int(req.get("steps", 8)), "denoise_s": round(time.perf_counter() - t0, 3),
                }
            res["load_s"] = load_s
            res["model_cache_hit"] = model_hit
            res["total_s"] = round(time.perf_counter() - t_all, 3)
            res["peak_mlx_mb"] = _peak_mlx_mb(mx)
            return res
        return {"ok": False, "error": f"Unknown command: {cmd}"}


def main() -> int:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    worker = PersistentMfluxWorker()
    _emit({"event": "ready", "pid": os.getpid(), "capabilities": _probe_capabilities()})
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        req_id = "0"
        try:
            req = json.loads(raw)
            req_id = str(req.get("id") or "0")
            if str(req.get("cmd") or "").lower() == "quit":
                worker.unload()
                _emit({"id": req_id, "event": "result", "ok": True, "bye": True})
                break
            res = worker.handle(req)
            _emit({"id": req_id, "event": "result", **res})
        except Exception as exc:                              # noqa: BLE001
            _emit({"id": req_id, "event": "error", "ok": False, "error": f"{type(exc).__name__}: {exc}"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
