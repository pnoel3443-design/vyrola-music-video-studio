# VYROLA Ultimate — Script de validation locale Windows 10/11 (PowerShell)
# À exécuter sur un vrai PC Windows (NVIDIA/AMD/Intel) pour valider ce qui est impossible dans Arena.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
$env:PYTHONPATH = $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = "python" }

Write-Host "=== 1. Diagnostic matériel Windows (RAM, VRAM, pression mémoire & Ollama) ===" -ForegroundColor Cyan
& $Python -c "
import json
from mmv.vyrola.diagnostics import run_diagnostics
d = run_diagnostics()
print(json.dumps({
    'platform': d.get('platform'),
    'ram_gb': d.get('ram_gb'),
    'free_ram_gb': d.get('free_ram_gb'),
    'memory_architecture': d.get('memory_architecture'),
    'memory_pressure': d.get('memory_pressure'),
    'gpu': d.get('gpu'),
    'ollama': d.get('ollama'),
}, indent=2, ensure_ascii=False))
"

Write-Host "`n=== 2. Vérification Protected Scheme Mondo ===" -ForegroundColor Cyan
& $Python -c "from mmv import protected_scheme; bad = protected_scheme.check(); assert not bad, bad; print('OK - 23/23 fichiers proteges intacts')"

Write-Host "`n=== 3. Suite de tests VYROLA Ultimate V2 & scénarios FFmpeg ===" -ForegroundColor Cyan
& $Python -m pytest -o addopts="" tests/test_vyrola_ultimate.py tests/test_vyrola_estimates.py tests/test_vyrola_i18n.py tests/test_vyrola_export.py tests/test_vyrola_scenario.py tests/test_vyrola_ollama.py tests/test_vyrola_mission_finale.py tests/test_vyrola_ui_redesign.py tests/test_vyrola_ultimate_v2.py tests/test_vyrola_quality_scenarios.py -q

Write-Host "`n=== 4. Test voix locale Windows SAPI ===" -ForegroundColor Cyan
$TmpWav = Join-Path $env:TEMP ("vyrola-voice-" + [guid]::NewGuid().ToString("N") + ".wav")
& $Python -c "
from mmv.vyrola import voice
d = voice.detect()
print('Moteurs TTS:', [e['id'] for e in d.get('engines', [])])
if d.get('available'):
    r = voice.synthesize('Test de narration locale VYROLA sur Windows.', r'$TmpWav', lang='fr')
    print('Synthese OK:', r)
"
if (Test-Path $TmpWav) { Remove-Item $TmpWav -Force }

Write-Host "`n=== 5. Détection moteurs vidéo (WanGP / FastWan note WSL2) ===" -ForegroundColor Cyan
& $Python -c "
from mmv.vyrola.video_engines import detect_all
for e in detect_all(force=True):
    print(f\"{e['name']:15} | status={e['status']:20} | installed={e['installed']} | {e['detail_fr']}\")
"

Write-Host "`n=== 6. Benchmark réel FFmpeg (16:9 + 9:16 + montage + export) ===" -ForegroundColor Cyan
& $Python -c "
import tempfile, json
from pathlib import Path
from PIL import Image
from mmv.vyrola.benchmark import run_benchmark
with tempfile.TemporaryDirectory() as td:
    img = Path(td) / 'ref.png'
    Image.new('RGB', (1280, 720), (180, 20, 50)).save(img)
    res = run_benchmark(td, img, seconds=3.0, engine_name='ffmpeg_motion', include_montage_export=True)
    print(json.dumps(res['measured'], indent=2))
    res916 = run_benchmark(td, img, seconds=2.0, width=720, height=1280, engine_name='ffmpeg_motion')
    print('9:16:', res916['measured']['output_resolution'], res916['measured']['render_seconds'])
"

Write-Host "`n=== 7. ULTRA TURBO ENGINE (12 langues, sd-cli, benchmarks) ===" -ForegroundColor Cyan
& $Python -c "
import json
from mmv.vyrola.multilingual import audit_locales
from mmv.vyrola.magic_image_engine import detect_sd_cpp
rep = audit_locales()
print('Locales actives:', rep['active_count'], '/', rep['total_languages'], rep['active_languages'])
print('sd-cli (MIT):', json.dumps(detect_sd_cpp(), ensure_ascii=False))
"
Write-Host ">>> Verification GPU NVIDIA (VRAM/pilote/CUDA), NVENC, chemins longs & tests vitesse/LoRA/plateforme..." -ForegroundColor Cyan
& $Python -c "
import json
from mmv.vyrola import export as vy_exp
from mmv.vyrola.platform_compat import check_path_safety, evaluate_nvidia_readiness
print('NVIDIA:', json.dumps(evaluate_nvidia_readiness(), ensure_ascii=False))
print('Encodeurs (runtime):', json.dumps(vy_exp.detect_hardware_encoders(refresh=True, verify_runtime=True), ensure_ascii=False))
print('Chemin:', json.dumps(check_path_safety('.', assume_windows=True), ensure_ascii=False))
"
& $Python -m pytest tests/test_vyrola_speed.py tests/test_vyrola_lora.py tests/test_vyrola_platform_compat.py tests/test_vyrola_cloud.py -n 0 -q
Write-Host "Benchmark A/B vitesse: $Python tools\bench-speed.py --engine auto --runs 3 --out bench-results\bench-speed-windows.json" -ForegroundColor Cyan
Write-Host "Benchmark 8 scénarios: $Python tools/bench-vyrola-scenarios.py" -ForegroundColor Cyan

Write-Host "`nNOTE Windows natif: préférez Diffusers / ComfyUI (GPL-3.0, outil externe) ou WanGP (WanGP Community License 2.0 — outil externe uniquement, non intégré commercialement) avant WSL2. FastWan CUDA requiert Linux ou WSL2." -ForegroundColor Yellow
Write-Host "NOTE Licences LLM: Qwen2.5-3B est non-commercial (Qwen Research License). Préférez qwen3:4b, qwen3:1.7b, qwen2.5:1.5b ou qwen2.5:7b (Apache-2.0)." -ForegroundColor Yellow
Write-Host "=== Validation locale Windows terminée ===" -ForegroundColor Green
