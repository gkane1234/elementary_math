"""Algebra 1 factoring: no degree-3 polynomials on the low worksheet band.

Level-0 / level-1 (D 0 through 8) stay on quadratics and lower-degree factoring
already used by the factoring lesson. Cubic grouping remains at higher D.
"""

from __future__ import annotations

import os
import re

os.environ.setdefault("QE_LOG_GENERATED", "0")

from question_engine.api.handler import _generate_for_type, handle_generate
from question_engine.frameworks.primitives.factor_sampler import cubic_factoring_allowed

# Gallery seed quadratic_factoring plus the related factoring types a
# progressive worksheet mixes in (max_topics=4).
LESSON_FACTORING_TYPES = (
    "quadratic_factoring",
    "polynomial_factoring_grouping",
    "polynomial_factoring_general_strategy",
    "polynomial_factoring_special_cases",
)

_POWER = re.compile(r"\^(?:\{(\d+)\}|(\d+))")


def _max_power(latex: str) -> int:
    powers = [int(a or b) for a, b in _POWER.findall(latex or "")]
    return max(powers) if powers else 0


def _degree(q) -> int:
    meta = getattr(q, "metadata", None) or {}
    if not isinstance(meta, dict):
        meta = {}
    raw = meta.get("degree")
    if raw is None:
        raw = meta.get("max_degree")
    if raw is None:
        return _max_power(getattr(q, "prompt_latex", "") or "")
    return int(raw)


def _generate(type_id: str, d: float, seed: int):
    qs = _generate_for_type(
        type_id,
        {
            "difficulty": d,
            "count": 1,
            "seed": seed,
            "include_answer_key": True,
            "integers_only": True,
            "only_x": True,
        },
    )
    assert qs, (type_id, d, seed)
    return qs[0]


def _assert_not_cubic(q, *, where: str) -> None:
    degree = _degree(q)
    prompt = (getattr(q, "prompt_latex", None) or "") + (
        getattr(q, "prompt_text", None) or ""
    )
    assert degree < 3, (where, degree, q.prompt_latex)
    assert _max_power(prompt) < 3, (where, prompt)


def test_cubic_gate_matches_low_worksheet_band():
    assert cubic_factoring_allowed(0) is False
    assert cubic_factoring_allowed(8) is False
    assert cubic_factoring_allowed(8.0) is False
    assert cubic_factoring_allowed(9) is True
    assert cubic_factoring_allowed(16) is True


def test_lesson_factoring_types_low_d_are_not_cubic():
    for tid in LESSON_FACTORING_TYPES:
        for d in (0.0, 8.0):
            for seed in range(24):
                q = _generate(tid, d, 100 + seed)
                _assert_not_cubic(q, where=f"{tid} D={d} seed={seed}")


def test_grouping_high_d_is_still_cubic():
    for tid in (
        "polynomial_factoring_grouping",
        "a2_polynomial_functions_factoring_by_grouping",
    ):
        hits = 0
        for d in (16.0, 22.0):
            for seed in range(8):
                q = _generate(tid, d, 300 + seed)
                if _degree(q) == 3:
                    hits += 1
                    blob = (q.prompt_latex or "").replace(" ", "")
                    assert "^{3}" in blob or "^3" in blob or _degree(q) == 3
        assert hits == 16, (tid, hits)


def test_general_strategy_high_d_can_still_be_cubic():
    hits = 0
    for seed in range(60):
        q = _generate("polynomial_factoring_general_strategy", 16.0, 400 + seed)
        if _degree(q) == 3:
            hits += 1
            assert (q.metadata or {}).get("form_id") == "factor_by_grouping"
    assert hits >= 1, hits


def test_opt_out_grouping_respects_the_same_gate():
    low = _generate_opt("polynomial_factoring_grouping", 0.0, 11)
    _assert_not_cubic(low, where="opt-out D=0")
    mid = _generate_opt("polynomial_factoring_grouping", 8.0, 12)
    _assert_not_cubic(mid, where="opt-out D=8")
    hi = _generate_opt("polynomial_factoring_grouping", 16.0, 13)
    assert _degree(hi) == 3


def _generate_opt(type_id: str, d: float, seed: int):
    qs = _generate_for_type(
        type_id,
        {
            "difficulty": d,
            "count": 1,
            "seed": seed,
            "include_answer_key": True,
            "integers_only": True,
            "only_x": True,
            "use_factor_poly": True,
        },
    )
    assert qs, (type_id, d, seed)
    return qs[0]


def _worksheet_questions(level: str, *, seed: int, count: int = 10):
    import json

    status, _, body = handle_generate(
        {
            "title": f"Algebra 1 Factoring {level}",
            "progressive": {
                "seed": "quadratic_factoring",
                "count": count,
                "worksheet_difficulty": level,
                "include_related": True,
                "max_topics": 4,
                "base_settings": {
                    "seed": seed,
                    "include_answer_key": True,
                    "integers_only": True,
                    "only_x": True,
                },
            },
        }
    )
    assert status == 200, body
    data = json.loads(body)
    topics = data["progressive"]["topics"]
    assert "quadratic_factoring" in topics
    assert set(topics) <= set(LESSON_FACTORING_TYPES)
    diffs = data["progressive"]["difficulties"]
    questions = data["questions"]
    assert len(questions) == count
    return questions, diffs, topics


def test_level_0_and_level_1_factoring_worksheets_have_no_cubics():
    for level in ("level-0", "level-1"):
        for seed in (1004, 7, 42):
            questions, diffs, topics = _worksheet_questions(level, seed=seed)
            assert diffs[0] == 0
            assert diffs[-1] <= 8
            assert all(d <= 8 for d in diffs)
            for q in questions:
                _assert_not_cubic(
                    _Q(q),
                    where=f"{level} seed={seed} {q.get('topic')} D={q.get('metadata')}",
                )
            assert topics  # worksheet mixed the lesson types


def test_level_3_factoring_worksheet_can_still_include_a_cubic():
    questions, diffs, _topics = _worksheet_questions("level-3", seed=1004, count=10)
    assert diffs[0] == 8
    assert diffs[-1] > 8
    # The D=8 end of the low band is still not a cubic, even on a level-3 sheet.
    low_band = [
        q
        for q, d in zip(questions, diffs)
        if float(d) <= 8
    ]
    for q in low_band:
        _assert_not_cubic(_Q(q), where="level-3 low slot")
    cubics = [q for q, d in zip(questions, diffs) if float(d) > 8 and _degree(_Q(q)) == 3]
    assert cubics, [(q.get("topic"), d, _degree(_Q(q))) for q, d in zip(questions, diffs)]


class _Q:
    """Adapt a JSON question dict to the attribute interface used above."""

    def __init__(self, raw: dict):
        self.prompt_latex = raw.get("prompt_latex") or ""
        self.prompt_text = raw.get("prompt_text") or ""
        self.metadata = raw.get("metadata") or {}
        self.topic = raw.get("topic")
