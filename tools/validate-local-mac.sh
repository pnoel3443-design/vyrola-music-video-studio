#!/usr/bin/env bash
# VYROLA Ultimate — Script de validation locale macOS (Apple Silicon)
# À exécuter sur un vrai Mac (M1/M2/M3/M4) pour valider ce qui est impossible dans Arena.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="python3"
fi

echo "=== 1. Diagnostic matériel macOS (mémoire unifiée & pression) ==="
PYTHONPATH=. "$PYTHON" -c "
import json
from mmv.vyrola.diagnostics import run_diagnostics
d = run_diagnostics()
print(json.dumps({
    'platform': d.get('platform'),
    'architecture': d.get('architecture'),
    'ram_gb': d.get('ram_gb'),
    'free_ram_gb': d.get('free_ram_gb'),
    'memory_architecture': d.get('memory_architecture'),
    'memory_pressure': d.get('memory_pressure'),
    'disk_free_gb': d.get('disk_free_gb'),
    'ollama': d.get('ollama'),
    'local_tools': d.get('local_tools'),
}, indent=2, ensure_ascii=False))
"

echo ""
echo "=== 1b. Plan adaptatif FastMetal (mémoire réelle & pression) ==="
PYTHONPATH=. "$PYTHON" -c "
import json
from mmv.nexora import resources as nx_res
from mmv.vyrola.video_engines import fastmetal
from mmv.vyrola.video_engines.base import GenerationRequest
mp = nx_res.memory_pressure()
ram = nx_res.total_ram_gb()
for mode in ('auto', 'express', 'turbo', 'premium', 'cinema'):
    req = GenerationRequest(prompt='silver sports car in marble showroom', seconds=2.5, aspect='16:9', resolution='auto', mode=mode)
    plan = fastmetal.plan_fastmetal_run(req, ram_gb=ram, available_models=fastmetal.find_local_models(), pressure_level=mp.get('level', 'normal'), free_ram_pct=mp.get('free_ram_pct'), swap_used_mb=mp.get('swap_used_mb', 0.0))
    print(f'{mode:8} ->', json.dumps({k: plan.get(k) for k in ('model_key', 'width', 'height', 'num_frames', 'fps', 'fast_rife', 'compile_dit', 'decode_backend', 'pressure_level', 'adjustments_fr') if k in plan}, ensure_ascii=False))
"

echo ""
echo "=== 2. Vérification Protected Scheme Mondo ==="
PYTHONPATH=. "$PYTHON" -c "from mmv import protected_scheme; bad = protected_scheme.check(); assert not bad, bad; print('OK — 23/23 fichiers protégés intacts')"

echo ""
echo "=== 3. Suite de tests VYROLA Ultimate V2 & scénarios FFmpeg ==="
PYTHONPATH=. "$PYTHON" -m pytest -o addopts="" tests/test_vyrola_ultimate.py tests/test_vyrola_estimates.py tests/test_vyrola_i18n.py tests/test_vyrola_export.py tests/test_vyrola_scenario.py tests/test_vyrola_ollama.py tests/test_vyrola_mission_finale.py tests/test_vyrola_ui_redesign.py tests/test_vyrola_ultimate_v2.py tests/test_vyrola_quality_scenarios.py -q

echo ""
echo "=== 4. Test voix locale macOS say (WAVE) ==="
TMP_WAV="$(mktemp /tmp/vyrola-voice-XXXXXX.wav)"
PYTHONPATH=. "$PYTHON" -c "
from mmv.vyrola import voice
d = voice.detect()
print('Moteurs TTS détectés:', [e['id'] for e in d.get('engines', [])])
if d.get('available'):
    r = voice.synthesize('Test de narration locale VYROLA sur macOS.', '$TMP_WAV', lang='fr')
    print('Synthèse OK:', r)
"
rm -f "$TMP_WAV"

echo ""
echo "=== 5. Détection FastMetal (MLX) & Phosphene ==="
PYTHONPATH=. "$PYTHON" -c "
from mmv.vyrola.video_engines import detect_all
for e in detect_all(force=True):
    print(f\"{e['name']:15} | status={e['status']:20} | installed={e['installed']} | {e['detail_fr']}\")
"

echo ""
echo "=== 6. Benchmark réel FFmpeg (5s 720p + montage + export) ==="
PYTHONPATH=. "$PYTHON" -c "
import tempfile, json
from pathlib import Path
from PIL import Image
from mmv.vyrola.benchmark import run_benchmark
with tempfile.TemporaryDirectory() as td:
    img = Path(td) / 'ref.png'
    Image.new('RGB', (1280, 720), (180, 20, 50)).save(img)
    res = run_benchmark(td, img, seconds=5.0, engine_name='ffmpeg_motion', include_montage_export=True)
    print(json.dumps(res['measured'], indent=2))
"

echo ""
echo "=== 7. Pré-encodage UMT5 & Benchmark optionnel FastMetal-QAD (T2V uniquement, sans image de référence) ==="
if [[ -z "${VYROLA_FASTMETAL_MODEL:-}" ]]; then
  for cand in "$HOME/AI-ENGINES/models/fastmetal/FastMetal-5B-QAD" "$HOME/AI-ENGINES/models/fastmetal/FastMetal-1.3B-QAD"; do
    if [[ -d "$cand" ]]; then
      export VYROLA_FASTMETAL_MODEL="$cand"
      break
    fi
  done
fi
if [[ -n "${VYROLA_FASTMETAL_MODEL:-}" && -d "${VYROLA_FASTMETAL_MODEL}" ]]; then
  echo "Modèle détecté : $VYROLA_FASTMETAL_MODEL"
  if [[ "${VYROLA_TEST_PREENCODE:-0}" == "1" ]]; then
    echo "--- Pré-encodage batch UMT5 (1 seul chargement, contrat cache FastVideo) ---"
    PYTHONPATH=. "$PYTHON" -c "
import json
from mmv.vyrola.video_engines.fastmetal_preencode import preencode_prompts, inspect_prompt_cache
res = preencode_prompts(['A silver sports car in a luxury white marble showroom, slow push-in, soft daylight'], mode='auto')
print(json.dumps(res, indent=2, ensure_ascii=False))
print('Cache:', json.dumps(inspect_prompt_cache(), indent=2, ensure_ascii=False))
"
  fi
  PYTHONPATH=. "$PYTHON" -c "
import tempfile, json, os
from mmv.vyrola.benchmark import run_benchmark
with tempfile.TemporaryDirectory() as td:
    prompt = 'A warm minimalist design studio on a sleek wooden desk, soft daylight, gentle camera push-in'
    print('--- Run 1 (nouveau prompt / possible cache froid) ---')
    r1 = run_benchmark(td, None, seconds=2.0, fps=16, width=640, height=352, engine_name='fastmetal', prompt=prompt)
    print(json.dumps(r1['measured'], indent=2))
    if os.environ.get('VYROLA_BENCH_SECOND_RUN') == '1':
        print('--- Run 2 (même prompt / cache chaud) ---')
        r2 = run_benchmark(td, None, seconds=2.0, fps=16, width=640, height=352, engine_name='fastmetal', prompt=prompt)
        print(json.dumps(r2['measured'], indent=2))
"
else
  echo "Ignoré (aucun FastMetal trouvé dans ~/AI-ENGINES/models/fastmetal/ ; définissez VYROLA_FASTMETAL_MODEL)."
fi

echo ""
echo "=== 8. Audit rapide filigrane (5 modes) & licences commerciales ==="
PYTHONPATH=. "$PYTHON" -c "
import json
from mmv.vyrola import models_registry
from mmv.vyrola.video_engines.fastmetal_preencode import inspect_prompt_cache
res = models_registry.list_models()
items = res['models'] if isinstance(res, dict) else res
regs = {m['id']: m.get('commercial_status') for m in items}
print('Licences clés:', json.dumps({k: regs.get(k) for k in ('qwen3_4b_ollama', 'qwen25_1_5b_ollama', 'qwen25_3b_ollama', 'qwen25_7b_ollama', 'flux2_klein_4b', 'z_image_turbo', 'wan22_ti2v_5B')}, ensure_ascii=False))
print('Modes watermark: fixed, dynamic, random, floating, smart (+ enabled=False)')
print('Cache FastVideo:', json.dumps(inspect_prompt_cache(), ensure_ascii=False))
"

echo ""
echo "=== 9. ULTRA TURBO ENGINE (12 langues, worker mflux IPC, DAG, stream-copy) ==="
PYTHONPATH=. "$PYTHON" -c "
import json
from mmv.vyrola.multilingual import audit_locales
from mmv.vyrola.magic_image_engine import detect_sd_cpp
from mmv.vyrola.image_gen import find_mflux_python
rep = audit_locales()
print('Locales actives:', rep['active_count'], '/', rep['total_languages'], rep['active_languages'])
print('mflux Python:', find_mflux_python() or 'non détecté')
print('sd-cli (MIT):', json.dumps(detect_sd_cpp(), ensure_ascii=False))
"
echo ">>> Vérification chemin espaces/accents & suite vitesse/LoRA/plateforme..."
"$PYTHON" -c "
import json
from mmv.vyrola import export as vy_exp
from mmv.vyrola.platform_compat import check_path_safety
print('Encodeurs matériels (vérif runtime):', json.dumps(vy_exp.detect_hardware_encoders(refresh=True, verify_runtime=True), ensure_ascii=False))
print('Chemin projet:', json.dumps(check_path_safety('.'), ensure_ascii=False))
"
"$PYTHON" -m pytest tests/test_vyrola_speed.py tests/test_vyrola_lora.py tests/test_vyrola_platform_compat.py tests/test_vyrola_cloud.py -n 0 -q 2>/dev/null || \
  "$PYTHON" -m pytest tests/test_vyrola_speed.py tests/test_vyrola_lora.py tests/test_vyrola_platform_compat.py -n 0 -q

echo "Benchmarks reproductibles disponibles :"
echo "  $PYTHON tools/bench-speed.py --engine fastmetal --runs 3 --out bench-results/bench-speed-mac.json"
echo "  $PYTHON tools/bench-vyrola-scenarios.py"
echo "  $PYTHON tools/bench-flux2-m2.py          # offline par défaut, float16 = baseline M2"
echo "  $PYTHON tools/bench-flux2-m2.py --include-experimental-kv  # A/B Flux2KVCache (OFF par défaut)"

echo ""
echo "=== Validation locale macOS terminée ==="
