"""The landing preview is a saved gallery template.

New worksheet chooses among ``config/worksheet-gallery.json`` and
``config/worksheet-gallery-geometry.json``. The generate body is that entry's
progressive request (seeds, count, ramp, pairing, scope, topics, style). It is
not one topic repeated and not a random five-type mix. Questions on the sheet
do not share a topic, prompt, answer, and diagram.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

os.environ["QE_LOG_GENERATED"] = "0"

from question_engine.api.handler import handle_generate
from question_engine.progressive import problem_signature
from question_engine.worksheet_difficulty import worksheet_difficulty_to_ramp

ROOT = Path(__file__).resolve().parents[2]
GALLERY_PATH = ROOT / "config" / "worksheet-gallery.json"
GEOMETRY_PATH = ROOT / "config" / "worksheet-gallery-geometry.json"


def _entries() -> list[dict]:
    main = json.loads(GALLERY_PATH.read_text())["entries"]
    extra = json.loads(GEOMETRY_PATH.read_text())["entries"]
    seen = {entry["id"] for entry in main}
    merged = list(main)
    for entry in extra:
        if entry.get("id") and entry["id"] not in seen:
            seen.add(entry["id"])
            merged.append(entry)
    return merged


def _entry(entry_id: str) -> dict:
    for entry in _entries():
        if entry["id"] == entry_id:
            return entry
    raise AssertionError(entry_id)


def _progressive_body(entry: dict, seed: int) -> dict:
    """Mirror ``galleryProgressiveRequest``."""
    ramp = worksheet_difficulty_to_ramp(entry["worksheetDifficulty"])
    progressive: dict = {
        "seeds": entry["seeds"],
        "count": entry["count"],
        "d_min": ramp["d_min"],
        "d_max": ramp["d_max"],
        "worksheet_difficulty": entry["worksheetDifficulty"],
        "include_related": entry.get("includeRelated", True),
        "max_topics": entry.get("maxTopics", 4),
        "base_settings": {"seed": seed},
    }
    if entry.get("pairing"):
        progressive["pairing"] = entry["pairing"]
    if entry.get("scope"):
        progressive["scope"] = entry["scope"]
    if entry.get("topics"):
        progressive["topics"] = entry["topics"]
    if entry.get("style"):
        progressive["style"] = entry["style"]
    if "rampEachTopic" in entry:
        progressive["ramp_each_topic"] = bool(entry["rampEachTopic"])
    return {
        "title": entry["title"],
        "worksheet_settings": {},
        "progressive": progressive,
    }


def _generate(body: dict) -> dict:
    status, _headers, raw = handle_generate(body)
    data = json.loads(raw)
    assert status == 200, data.get("error")
    return data


def test_landing_catalog_includes_geometry_templates():
    ids = [entry["id"] for entry in _entries()]
    assert len(ids) == len(set(ids))
    assert "g6-ratios-level-1" in ids
    assert "calc-limits-level-2" in ids
    assert "geo-basics-unit-lesson" in ids
    assert "geo-congruent-triangles-spiral" in ids


def _assert_template_sheet(entry_id: str, seed: int) -> None:
    entry = _entry(entry_id)
    body = _progressive_body(entry, seed)
    assert "sections" not in body
    assert body["progressive"]["seeds"] == entry["seeds"]
    assert body["progressive"]["count"] == entry["count"]
    data = _generate(body)
    questions = data["questions"]
    assert len(questions) == entry["count"]
    assert len(questions) > 1
    signatures = [problem_signature(question) for question in questions]
    assert len(signatures) == len(set(signatures)), entry_id
    plan = data["progressive"]
    assert plan["seeds"] == entry["seeds"]
    assert plan["d_min"] == body["progressive"]["d_min"]
    assert plan["d_max"] == body["progressive"]["d_max"]
    for question, difficulty in zip(questions, plan["difficulties"]):
        sent = float((question.get("metadata") or {})["generation_settings"]["difficulty"])
        assert abs(sent - float(difficulty)) < 1e-6
        assert body["progressive"]["d_min"] - 1e-6 <= sent <= body["progressive"]["d_max"] + 1e-6
    replay = _generate(body)
    assert [problem_signature(question) for question in replay["questions"]] == signatures


def test_landing_template_sheet_has_no_exact_copies():
    _assert_template_sheet("g6-ratios-level-1", 1001)


def test_non_grade_6_worksheet_has_no_exact_copies():
    _assert_template_sheet("calc-limits-level-2", 1009)
