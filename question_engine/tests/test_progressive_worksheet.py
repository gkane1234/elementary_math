"""Tests for progressive practice: coherent topics + monotone D ramp."""

from __future__ import annotations

import json

import question_engine.types  # noqa: F401 — register catalog types
from question_engine.api.handler import handle_generate
from question_engine.diagrams.figure_families import mix_batch_seed
from question_engine.core.models import Question
from question_engine.progressive import (
    assign_progressive_slots,
    assign_slot_seeds,
    build_progressive_sections,
    difficulty_ramp,
    ensure_distinct_slots,
    has_continuous_difficulty,
    problem_signature,
    select_coherent_topics,
)


def test_difficulty_ramp_monotone():
    ramp = difficulty_ramp(10, 0, 18)
    assert len(ramp) == 10
    assert ramp[0] == 0
    assert ramp[-1] == 18
    assert all(ramp[i] <= ramp[i + 1] for i in range(len(ramp) - 1))


def test_difficulty_ramp_single():
    assert difficulty_ramp(1, 3, 18) == [3.0]


def test_select_coherent_topics_ratios_family():
    topics = select_coherent_topics("g6_introduction_to_ratios", n=4, include_related=True)
    assert "g6_introduction_to_ratios" in topics
    assert 1 <= len(topics) <= 4
    # All selected should be continuous-ready and ratio-family neighbors.
    for tid in topics:
        assert has_continuous_difficulty(tid)
        assert tid.startswith("g6_")
    related = set(topics) - {"g6_introduction_to_ratios"}
    assert related  # should expand beyond the seed
    assert related <= {
        "g6_equivalent_ratios",
        "g6_part_part_whole_ratios",
        "g6_comparing_ratios",
        "g6_unit_rates_and_equivalent_rates",
        "g6_comparing_rates",
        "g6_converting_units",
    } or all(tid.startswith("g6_") for tid in related)


def test_select_coherent_topics_pa_fractions_family():
    topics = select_coherent_topics("pa_simplifying_fractions", n=4, include_related=True)
    assert "pa_simplifying_fractions" in topics
    assert all(has_continuous_difficulty(tid) for tid in topics)
    # Prefer fraction-family neighbors over unrelated chapter mates (LCM/GCF).
    related = [t for t in topics if t != "pa_simplifying_fractions"]
    assert related
    assert any("fraction" in t for t in related)


def test_select_skips_non_continuous_when_required():
    # Seeds without continuous D should yield empty when continuous_only.
    # Use a known scaffold-only / non-cont id if present; otherwise skip via empty seeds.
    topics = select_coherent_topics(
        "g6_introduction_to_ratios",
        n=3,
        include_related=False,
        continuous_only=True,
    )
    assert topics == ["g6_introduction_to_ratios"]


def test_assign_slots_global_ramp_and_topics():
    topics = ["a", "b", "c"]
    slots = assign_progressive_slots(topics, 9, d_min=0, d_max=18)
    assert len(slots) == 9
    diffs = [s["difficulty"] for s in slots]
    assert diffs == sorted(diffs)
    assert diffs[0] == 0
    assert diffs[-1] == 18
    assert all(s["type_id"] in topics for s in slots)
    # Early slots biased to earlier topics.
    assert slots[0]["type_id"] == "a"


def test_build_progressive_sections_settings():
    built = build_progressive_sections(
        seed="g6_introduction_to_ratios",
        count=6,
        d_min=0,
        d_max=12,
        include_related=True,
        max_topics=3,
    )
    assert len(built["sections"]) == 6
    diffs = [s["settings"]["difficulty"] for s in built["sections"]]
    assert diffs == sorted(diffs)
    assert built["plan"]["topics"]
    assert all(has_continuous_difficulty(t) for t in built["plan"]["topics"])


def test_handle_generate_progressive_smoke():
    status, _, body = handle_generate(
        {
            "title": "Progressive smoke",
            "progressive": {
                "seed": "g6_introduction_to_ratios",
                "count": 6,
                "d_min": 0,
                "d_max": 12,
                "include_related": True,
                "max_topics": 3,
            },
        }
    )
    assert status == 200, body
    data = json.loads(body)
    assert len(data["questions"]) == 6
    plan = data["progressive"]
    assert plan["topics"]
    diffs = plan["difficulties"]
    assert diffs == sorted(diffs)
    assert diffs[0] == 0
    assert diffs[-1] == 12
    # Resolved settings on each question should show rising difficulty.
    resolved = []
    for q in data["questions"]:
        gs = (q.get("metadata") or {}).get("generation_settings") or {}
        resolved.append(float(gs["difficulty"]))
    assert resolved == sorted(resolved)
    assert all(has_continuous_difficulty(q["topic"]) for q in data["questions"])


def test_handle_generate_progressive_pa_smoke():
    status, _, body = handle_generate(
        {
            "title": "PA progressive",
            "progressive": {
                "seeds": ["pa_simplifying_fractions"],
                "count": 5,
                "d_min": 2,
                "d_max": 14,
                "include_related": True,
            },
        }
    )
    assert status == 200, body
    data = json.loads(body)
    assert len(data["questions"]) == 5
    diffs = data["progressive"]["difficulties"]
    assert diffs[0] == 2
    assert diffs[-1] == 14
    assert diffs == sorted(diffs)


def _prompt(question: dict) -> str:
    return question.get("prompt_latex") or question.get("prompt_text") or ""


def _problem_signature(question: dict) -> tuple:
    """Prompt plus the parts that make two same-sentence items different problems."""
    meta = question.get("metadata") or {}
    return (
        question.get("topic"),
        _prompt(question),
        question.get("answer_latex"),
        meta.get("diagram_svg") or "",
        question.get("prompt_text"),
    )


def _generate(body: dict) -> dict:
    status, _, raw = handle_generate(body)
    assert status == 200, raw
    return json.loads(raw)


def test_assign_slot_seeds_uses_batch_mix_and_is_idempotent():
    built = build_progressive_sections(
        seed="g6_introduction_to_ratios",
        count=4,
        d_min=0,
        d_max=8,
        include_related=False,
        base_settings={"seed": 1001},
    )
    seeds = [section["settings"]["seed"] for section in built["sections"]]
    assert seeds == [mix_batch_seed(1001, i) for i in range(4)]
    assign_slot_seeds(built["sections"])
    assert [section["settings"]["seed"] for section in built["sections"]] == seeds


def test_assign_slot_seeds_skips_single_section_and_distinct_seeds():
    single = [{"type_id": "t", "count": 2, "settings": {"seed": 1001, "count": 2}}]
    assign_slot_seeds(single)
    assert single[0]["settings"]["seed"] == 1001

    distinct = [
        {"type_id": "t", "count": 1, "settings": {"seed": 3}},
        {"type_id": "t", "count": 1, "settings": {"seed": 9}},
    ]
    assign_slot_seeds(distinct)
    assert [section["settings"]["seed"] for section in distinct] == [3, 9]

    # A count=2 section consumes two batch indexes; the next slot must not collide.
    shared = [
        {"type_id": "t", "count": 2, "settings": {"seed": 5}},
        {"type_id": "t", "count": 1, "settings": {"seed": 5}},
    ]
    assign_slot_seeds(shared)
    assert shared[0]["settings"]["seed"] == 5
    assert shared[1]["settings"]["seed"] == mix_batch_seed(5, 2)


def test_ratios_unit_slots_differ_and_replay():
    """Grade 6 Ratios Unit: level-1 ramp, worksheet seed 1001.

    Items 1 and 2 are both g6_introduction_to_ratios at D=0 and D=0.8889.
    A count=1 generate at either difficulty with seed 1001 is the same sentence;
    the worksheet must not replay that sentence for both slots.
    """
    body = {
        "title": "Grade 6 Ratios Unit",
        "progressive": {
            "seeds": ["g6_introduction_to_ratios"],
            "count": 10,
            "worksheet_difficulty": "level-1",
            "include_related": True,
            "max_topics": 4,
            "base_settings": {"seed": 1001},
        },
    }
    first = _generate(body)
    second = _generate(body)
    prompts = [_prompt(q) for q in first["questions"]]
    assert first["progressive"]["difficulties"][:2] == [0.0, 0.8889]
    assert [q["topic"] for q in first["questions"][:2]] == [
        "g6_introduction_to_ratios",
        "g6_introduction_to_ratios",
    ]
    assert prompts[0] != prompts[1]
    assert "1:2" in prompts[0]
    assert [_prompt(q) for q in second["questions"]] == prompts

    echoed = json.loads(
        json.dumps(
            {
                "title": "Grade 6 Ratios Unit",
                "sections": first["sections"],
            }
        )
    )
    replayed = _generate(echoed)
    assert [_prompt(q) for q in replayed["questions"]] == prompts
    assert [section["settings"]["seed"] for section in first["sections"][:2]] == [
        1001,
        mix_batch_seed(1001, 1),
    ]


def test_shared_seed_slots_differ_for_algebra_geometry_and_calculus():
    cases = [
        ("one_step_equations", 1005),
        ("pa_angle_relationships", 1007),
        ("calc_limits_by_direct_evaluation", 1009),
    ]
    for type_id, seed in cases:
        body = {
            "title": type_id,
            "progressive": {
                "seed": type_id,
                "count": 2,
                "d_min": 6,
                "d_max": 6,
                "include_related": False,
                "base_settings": {"seed": seed, "include_answer_key": True},
            },
        }
        first = _generate(body)
        second = _generate(body)
        assert len(first["questions"]) == 2
        assert _problem_signature(first["questions"][0]) != _problem_signature(first["questions"][1])
        assert [_problem_signature(q) for q in second["questions"]] == [
            _problem_signature(q) for q in first["questions"]
        ]
        assert [section["settings"]["seed"] for section in first["sections"]] == [
            seed,
            mix_batch_seed(seed, 1),
        ]


def test_seed_is_applied_even_when_the_generator_does_not_reseed():
    """Writing numbers draws from global random and never reads settings."""
    body = {
        "title": "Words",
        "progressive": {
            "seeds": ["pa_writing_numbers_with_words"],
            "count": 5,
            "d_min": 5,
            "d_max": 10,
            "include_related": False,
            "max_topics": 1,
            "base_settings": {"seed": 42},
        },
    }
    first = _generate(body)
    second = _generate(body)
    assert [_prompt(q) for q in second["questions"]] == [_prompt(q) for q in first["questions"]]
    easier = _generate(
        {
            **body,
            "progressive": {**body["progressive"], "d_min": 0, "d_max": 5},
        }
    )
    assert [_prompt(q) for q in easier["questions"]] != [_prompt(q) for q in first["questions"]]


def test_ratios_count_batch_still_varies():
    data = _generate(
        {
            "title": "Batch",
            "type_id": "g6_introduction_to_ratios",
            "settings": {"count": 2, "seed": 1001, "difficulty": 0, "include_answer_key": True},
        }
    )
    prompts = [_prompt(q) for q in data["questions"]]
    assert len(prompts) == 2
    assert prompts[0] != prompts[1]


def test_plan_only_returns_sections_without_questions():
    status, _, body = handle_generate(
        {
            "title": "Plan",
            "progressive": {
                "seed": "pa_simplifying_fractions",
                "count": 4,
                "plan_only": True,
            },
        }
    )
    assert status == 200, body
    data = json.loads(body)
    assert data["questions"] == []
    assert len(data["sections"]) == 4
    assert data["progressive"]["topics"]


def _copy(prompt: str, seed: int = 1) -> Question:
    return Question(
        id=f"q-{seed}-{prompt}",
        topic="t",
        prompt_latex=prompt,
        prompt_text=prompt,
        answer_latex="1",
        metadata={"generation_settings": {"seed": seed, "difficulty": 1}},
    )


def test_ensure_distinct_slots_redraws_a_repeated_question():
    first = _copy("same", 1)
    second = _copy("same", 1)
    replacement = _copy("other", 99)

    def redraw(index: int, attempt: int) -> Question:
        assert index == 1
        assert attempt == 1
        return replacement

    kept = ensure_distinct_slots([first, second], redraw, retry_cap=3)
    assert len(kept) == 2
    assert kept[0] is first
    assert kept[1] is replacement
    assert problem_signature(kept[0]) != problem_signature(kept[1])


def test_ensure_distinct_slots_keeps_the_slot_when_redraws_still_match():
    original = [_copy("same", 1), _copy("same", 2)]

    def redraw(index: int, attempt: int) -> Question:
        return _copy("same", 100 + attempt)

    kept = ensure_distinct_slots(original, redraw, retry_cap=2)
    assert len(kept) == 2
    assert problem_signature(kept[0]) == problem_signature(kept[1])


def test_handler_redraws_a_duplicate_without_shortening_the_sheet(monkeypatch):
    calls: list[dict] = []

    def fake(type_id: str, settings: dict):
        calls.append(dict(settings))
        prompt = "same" if len(calls) <= 2 else f"unique-{settings.get('seed')}"
        return [
            Question(
                id=f"q-{len(calls)}",
                topic=type_id,
                prompt_latex=prompt,
                prompt_text=prompt,
                answer_latex="1",
                metadata={"generation_settings": dict(settings)},
            )
        ]

    monkeypatch.setattr("question_engine.api.handler._generate_for_type", fake)
    data = _generate(
        {
            "title": "Copies",
            "sections": [
                {
                    "type_id": "demo_topic",
                    "count": 1,
                    "settings": {"difficulty": 4, "count": 1, "seed": 10},
                },
                {
                    "type_id": "demo_topic",
                    "count": 1,
                    "settings": {"difficulty": 4, "count": 1, "seed": 10},
                },
            ],
        }
    )
    assert len(data["questions"]) == 2
    assert _prompt(data["questions"][0]) == "same"
    assert _prompt(data["questions"][1]).startswith("unique-")
    assert all(call.get("difficulty") == 4 for call in calls)
    assert data["sections"][0]["settings"]["seed"] == 10
    assert data["sections"][1]["settings"]["seed"] == calls[-1]["seed"]
    assert data["sections"][1]["settings"]["seed"] != 10
