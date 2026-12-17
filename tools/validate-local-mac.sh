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

echo "=== 1. Diagnostic matériel macOS ==="
PYTHONPATH=. "$PYTHON" -m mmv.vyrola.diagnostics

echo ""
echo "=== 2. Vérification Protected Scheme Mondo ==="
PYTHONPATH=. "$PYTHON" -c "from mmv import protected_scheme; bad = protected_scheme.check(); assert not bad, bad; print('OK — 23/23 fichiers protégés intacts')"

echo ""
echo "=== 3. Suite de tests VYROLA Ultimate ==="
PYTHONPATH=. "$PYTHON" -m pytest -o addopts="" tests/test_vyrola_ultimate.py tests/test_vyrola_estimates.py tests/test_vyrola_i18n.py tests/test_vyrola_export.py tests/test_vyrola_scenario.py tests/test_vyrola_ollama.py -q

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
echo "=== 7. Benchmark optionnel FastMetal-QAD (si installé) ==="
if [[ -n "${VYROLA_FASTMETAL_MODEL:-}" && -d "${VYROLA_FASTMETAL_MODEL}" ]]; then
  PYTHONPATH=. "$PYTHON" -c "
import tempfile, json
from pathlib import Path
from PIL import Image
from mmv.vyrola.benchmark import run_benchmark
with tempfile.TemporaryDirectory() as td:
    img = Path(td) / 'ref.png'
    Image.new('RGB', (832, 480), (10, 10, 10)).save(img)
    res = run_benchmark(td, img, seconds=5.0, engine_name='fastmetal')
    print(json.dumps(res['measured'], indent=2))
"
else
  echo "Ignoré (définissez VYROLA_FASTMETAL_MODEL=/chemin/vers/FastMetal-1.3B-QAD pour mesurer FastMetal)."
fi

echo ""
echo "=== Validation locale macOS terminée ==="
