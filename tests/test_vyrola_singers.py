"""Virtual singer library tests — persistence, validation, identity anchors."""
from __future__ import annotations

import pytest

from mmv.vyrola.singers import SingerLibrary

PNG = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)


def make(library, singer_id="nova-lane", name="Nova Lane"):
    return library.create({
        "id": singer_id, "name": name, "gender": "feminine",
        "appearance": "Late twenties woman, silver-blue eyes, long dark hair.",
        "identity_notes": "small scar above left eyebrow",
        "voice": {"timbre": "warm mezzo", "range": "A3-E5", "language": "French"},
    })


def test_create_get_update_delete(tmp_path):
    library = SingerLibrary(tmp_path)
    record = make(library)
    assert record["id"] == "nova-lane"
    assert record["voice"]["timbre"] == "warm mezzo"

    listed = library.list()
    assert [s["id"] for s in listed] == ["nova-lane"]
    assert library.get("nova-lane")["name"] == "Nova Lane"

    updated = library.update("nova-lane", {"name": "Nova Lane II"})
    assert updated["name"] == "Nova Lane II"
    assert updated["voice"]["timbre"] == "warm mezzo"      # partial update keeps voice

    # A second library instance on the same home sees the same data (persistence).
    assert SingerLibrary(tmp_path).get("nova-lane")["name"] == "Nova Lane II"

    library.delete("nova-lane")
    assert library.list() == []
    with pytest.raises(ValueError):
        library.get("nova-lane")


def test_validation_rejects_bad_input(tmp_path):
    library = SingerLibrary(tmp_path)
    with pytest.raises(ValueError):
        library.create({"id": "x", "name": "", "gender": "feminine", "appearance": "y"})
    with pytest.raises(ValueError):
        library.create({"id": "y", "name": "N", "gender": "other", "appearance": "y"})
    with pytest.raises(ValueError):
        library.create({"id": "z", "name": "N", "gender": "neutral", "appearance": ""})
    make(library, singer_id="dup")
    with pytest.raises(ValueError):
        library.create({"id": "dup", "name": "N", "gender": "neutral", "appearance": "y"})


def test_reference_images(tmp_path):
    library = SingerLibrary(tmp_path)
    make(library)
    record = library.add_reference_image("nova-lane", "face.png", PNG)
    assert record["references"] == ["face.png"]
    path = library.reference_path("nova-lane", "face.png")
    assert path.is_file() and path.read_bytes() == PNG

    with pytest.raises(ValueError):
        library.add_reference_image("nova-lane", "notes.txt", b"x")
    with pytest.raises(ValueError):
        library.reference_path("nova-lane", "ghost.png")

    record = library.remove_reference_image("nova-lane", "face.png")
    assert record["references"] == []


def test_identity_prompt_block_is_stable():
    block = SingerLibrary.identity_prompt_block({
        "name": "Nova Lane", "appearance": "silver-blue eyes",
        "identity_notes": "scar", "voice": {"timbre": "mezzo", "range": "A3-E5"},
    })
    assert "Nova Lane" in block and "silver-blue eyes" in block
    assert "identical in every scene" in block
    assert "mezzo" in block
