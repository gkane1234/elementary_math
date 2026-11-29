"""Landing sheet: five distinct pool types, one question each, own difficulty.

The pool is the Grade 6 verified_ramp audit plus the pre-algebra first-tranche
verified_ramp topics. Band anchors are D 0, 5, 10, 15, and 20 (each landing
band's low end). A type stays in the pool when those anchors are not all the
same question. The sheet request is the sections body built in
``lib/landing-demo.ts`` (``demoSectionsRequest``): five type ids, count 1,
``settings.difficulty`` per section, one shared seed. No progressive expander
and no related-topic mix.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ["QE_LOG_GENERATED"] = "0"

from question_engine.api.handler import handle_generate

ROOT = Path(__file__).resolve().parents[2]
POOL_PATH = ROOT / "config" / "landing-demo-types.json"
G6_TRACKING = ROOT / "scripts" / "output" / "topic_fit" / "g6_difficulty" / "TRACKING.json"

PA_VERIFIED = {
    "pa_naming_decimal_places_and_rounding",
    "pa_writing_numbers_with_words",
    "pa_integers_adding_and_subtracting",
    "pa_integers_multiplying",
    "pa_integers_dividing",
    "pa_factoring",
    "pa_greatest_common_factor",
    "pa_least_common_multiple",
    "pa_simplifying_fractions",
    "pa_converting_fractions_and_decimals",
    "pa_fractions_decimals_and_percents",
    "pa_simple_and_compound_interest",
    "pa_squares_and_square_roots",
}

SEEDS = (1, 7, 101)
BUMP_CANDIDATES = (0, 3, 5, 8, 10, 12, 15, 18, 20, 22, 25)
# Matches ``demoSlotSeed`` / ``mix_batch_seed``: item k uses seed + k * 1009.
SLOT_SEED_STRIDE = 1009


def _pool() -> dict:
    return json.loads(POOL_PATH.read_text())


def _anchors() -> list[float]:
    return [float(band["d_min"]) for band in _pool()["bands"]]


def _generate(body: dict) -> dict:
    status, _headers, raw = handle_generate(body)
    data = json.loads(raw)
    assert status == 200, data.get("error")
    return data


def _sections_body(
    slots: list[tuple[str, float]],
    seed: int,
    title: str = "Practice worksheet",
    *,
    premix: bool = True,
) -> dict:
    """Mirror ``demoSectionsRequest``: count 1, per-section difficulty.

    Premixed seeds match the editor, which generates one section at a time.
    ``premix=False`` leaves one shared seed for the server to mix.
    """
    return {
        "title": title,
        "worksheet_settings": {},
        "sections": [
            {
                "type_id": type_id,
                "count": 1,
                "settings": {
                    "difficulty": difficulty,
                    "count": 1,
                    "seed": seed + (index * SLOT_SEED_STRIDE if premix else 0),
                },
            }
            for index, (type_id, difficulty) in enumerate(slots)
        ],
    }


def _rows(data: dict) -> list[tuple[str, float, str]]:
    assert "progressive" not in data
    rows = []
    for question in data["questions"]:
        settings = (question.get("metadata") or {}).get("generation_settings") or {}
        prompt = (question.get("prompt_latex") or question.get("prompt_text") or "").strip()
        assert prompt
        rows.append((question.get("topic"), float(settings["difficulty"]), prompt))
    return rows


def _one(type_id: str, difficulty: float, seed: int) -> tuple[float, str]:
    data = _generate(_sections_body([(type_id, difficulty)], seed, title=type_id))
    rows = _rows(data)
    assert len(rows) == 1
    topic, sent, prompt = rows[0]
    assert topic == type_id
    assert abs(sent - float(difficulty)) < 1e-6
    return sent, prompt


def _windows(type_ids: list[str]) -> list[list[str]]:
    windows = [type_ids[index : index + 5] for index in range(0, len(type_ids), 5)]
    if windows and len(windows[-1]) < 5:
        windows[-1] = type_ids[-5:]
    return windows


def test_demo_bands_are_the_five_ranges():
    pool = _pool()
    assert pool["count"] == 5
    assert pool["start_band"] == 1
    assert [(band["d_min"], band["d_max"]) for band in pool["bands"]] == [
        (0, 5),
        (5, 10),
        (10, 15),
        (15, 20),
        (20, 25),
    ]
    assert _anchors() == [0, 5, 10, 15, 20]


def test_demo_types_come_from_the_verified_ramp_audits():
    pool = _pool()
    tracking = json.loads(G6_TRACKING.read_text())
    verified = {
        topic["type_id"]
        for topic in tracking["topics"]
        if topic.get("status") == "verified_ramp"
    }
    ids = [entry["id"] for entry in pool["types"]]
    assert len(ids) >= 5
    assert len(ids) == len(set(ids))
    for type_id in ids:
        assert type_id in verified or type_id in PA_VERIFIED


def test_each_pool_type_changes_across_band_anchors():
    """One question per band anchor. The five anchors are not one repeated prompt."""
    anchors = _anchors()
    for entry in _pool()["types"]:
        type_id = entry["id"]
        for seed in SEEDS:
            prompts = []
            for difficulty in anchors:
                _sent, prompt = _one(type_id, difficulty, seed)
                _again, replay = _one(type_id, difficulty, seed)
                assert prompt == replay, (type_id, seed, difficulty)
                prompts.append(prompt)
            assert len(set(prompts)) > 1, (type_id, seed)


def test_landing_sheet_uses_five_distinct_types_and_per_item_difficulties():
    pool = _pool()
    type_ids = [entry["id"] for entry in pool["types"]]
    anchors = _anchors()
    windows = _windows(type_ids)
    assert windows
    covered = {type_id for window in windows for type_id in window}
    assert covered == set(type_ids)

    for window in windows:
        slots = list(zip(window, anchors))
        assert len(slots) == 5
        assert len({type_id for type_id, _difficulty in slots}) == 5
        for seed in SEEDS:
            data = _generate(_sections_body(slots, seed))
            rows = _rows(data)
            assert [topic for topic, _sent, _prompt in rows] == window
            assert len({topic for topic, _sent, _prompt in rows}) == 5
            for (_topic, sent, _prompt), (_type_id, difficulty) in zip(rows, slots):
                assert abs(sent - float(difficulty)) < 1e-6
            replay = _rows(_generate(_sections_body(slots, seed)))
            assert [prompt for _topic, _sent, prompt in replay] == [
                prompt for _topic, _sent, prompt in rows
            ]
            if seed == 1:
                shared = _rows(_generate(_sections_body(slots, seed, premix=False)))
                assert [prompt for _topic, _sent, prompt in shared] == [
                    prompt for _topic, _sent, prompt in rows
                ]
                for index, (type_id, difficulty) in enumerate(slots):
                    _sent, alone = _one(type_id, difficulty, seed + index * SLOT_SEED_STRIDE)
                    assert alone == rows[index][2]

        _assert_one_slot_difficulty_changes_only_that_question(slots, seed=1)

    custom = list(
        zip(
            type_ids[:5],
            (1, 6, 11, 16, 21),
        )
    )
    custom_rows = _rows(_generate(_sections_body(custom, seed=42)))
    assert [topic for topic, _sent, _prompt in custom_rows] == [type_id for type_id, _d in custom]
    for (_topic, sent, _prompt), (_type_id, difficulty) in zip(custom_rows, custom):
        assert abs(sent - float(difficulty)) < 1e-6


def _assert_one_slot_difficulty_changes_only_that_question(
    slots: list[tuple[str, float]],
    seed: int,
) -> None:
    base = _rows(_generate(_sections_body(slots, seed)))
    prompts = [prompt for _topic, _sent, prompt in base]
    for index in range(len(slots)):
        current = float(slots[index][1])
        for candidate in BUMP_CANDIDATES:
            if abs(candidate - current) < 1e-9:
                continue
            trial = list(slots)
            trial[index] = (slots[index][0], candidate)
            changed = _rows(_generate(_sections_body(trial, seed)))
            if changed[index][2] == prompts[index]:
                continue
            assert abs(changed[index][1] - float(candidate)) < 1e-6
            for other in range(len(slots)):
                if other == index:
                    continue
                assert changed[other][2] == prompts[other], (slots[other][0], index, candidate)
                assert abs(changed[other][1] - base[other][1]) < 1e-6
            return
    pytest.fail(f"no per-item difficulty change moved a question for {[slot[0] for slot in slots]}")
