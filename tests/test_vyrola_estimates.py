"""Resource / cost estimator tests — pure arithmetic, no spending."""
from __future__ import annotations

import pytest

from mmv.vyrola.estimates import estimate, total_ram_gb


def test_estimate_counts_and_time():
    result = estimate(30.0, backend="wavespeed", resolution="768p")
    assert result["duration_seconds"] == 30.0
    assert result["shots_estimate"] == 8
    assert result["render_jobs"] == result["shots_estimate"]
    assert result["total_frames"] == 30 * 24
    assert result["time_estimate_minutes"] == pytest.approx(30.0 * 25.0 / 60.0, abs=0.2)
    assert "ESTIMATE" in result["time_note"]


def test_estimate_local_backend_costs_nothing():
    result = estimate(15.0, backend="local_h3")
    assert result["cost_estimate"]["total"] == 0.0
    assert "0" in result["cost_estimate"]["note"]


def test_estimate_uses_catalog_rates_and_settings():
    result = estimate(60.0, backend="seedance_2_5", resolution="1080p", writer_calls=2, vision_calls=1,
                      settings={"writer_call_estimate": 0.01, "vision_call_estimate": 0.02})
    # CATALOG rates are per output second (seedance_2_5 1080p = 0.90/s * 60s = 54.00)
    assert result["cost_estimate"]["rate_unit"] == "per_second"
    assert result["cost_estimate"]["render"] == pytest.approx(0.90 * 60.0, abs=0.01)
    assert result["cost_estimate"]["writer"] == pytest.approx(0.02, abs=0.001)
    assert result["cost_estimate"]["vision"] == pytest.approx(0.02, abs=0.001)
    assert result["cost_estimate"]["total"] > result["cost_estimate"]["render"]
    assert "without your explicit approval" in result["cost_estimate"]["note"]


def test_estimate_flags_memory_pressure():
    result = estimate(15.0, backend="local_h3", lipsync=True)
    assert result["memory_estimate_gb"] > 30.0
    assert result["memory_warning"]      # 28 GB + lipsync exceeds 80% of almost any 16 GB machine


def test_estimate_validates_input():
    with pytest.raises(ValueError):
        estimate(0)
    with pytest.raises(ValueError):
        estimate(10.0, backend="warp_drive")


def test_total_ram_is_plausible_or_none():
    ram = total_ram_gb()
    assert ram is None or ram > 1.0
