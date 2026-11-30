"""Systems of inequalities must be two different lines.

A pair such as ``y \\le -x`` and ``y < -x`` is the same boundary twice.
"""

from __future__ import annotations

import re
from fractions import Fraction

from question_engine.api.handler import _generate_for_type
from question_engine.frameworks.primitives import (
    PRIM_EQUATIONS,
    PRIM_INEQUALITIES,
    PRIM_NUMBERS,
    PRIM_VARIABLE,
    build_context,
)
from question_engine.frameworks.primitives.linear_forms import (
    LineCoeffs,
    sample_distinct_graphable_line,
)

_CASES = re.compile(r"\\begin\{cases\}(.*)\\end\{cases\}", re.S)
_RELATION = re.compile(
    r"^\s*y\s*(\\leq|\\geq|\\le|\\ge|<=|>=|<|>)\s*(.*?)\s*$"
)

# Same direction; one side is strict and the other is not.
_DIRECTION = {
    r"\le": "<",
    r"\leq": "<",
    "<=": "<",
    "<": "<",
    r"\ge": ">",
    r"\geq": ">",
    ">=": ">",
    ">": ">",
}

_INEQUALITY_TYPES = (
    "graphing_systems_of_inequalities",
    "a2_systems_of_equations_and_inequalities_graphing_systems_of_linear_inequalities",
)


def _relations(latex: str) -> list[tuple[str, str]]:
    match = _CASES.search(latex or "")
    assert match, latex
    rows = []
    for part in re.split(r"\\\\", match.group(1)):
        part = re.split(r"\\quad", part)[0].strip()
        if not part:
            continue
        parsed = _RELATION.match(part)
        assert parsed, part
        rows.append((parsed.group(1), parsed.group(2).strip()))
    return rows


def _differs_only_by_strictness(op1: str, op2: str) -> bool:
    """True for ≤ vs <, <= vs <, ≥ vs >, and the LaTeX spellings of those."""
    if op1 == op2:
        return False
    return _DIRECTION.get(op1) is not None and _DIRECTION.get(op1) == _DIRECTION.get(op2)


_REGION_OP = {
    r"\le": "<=",
    r"\leq": "<=",
    "<=": "<=",
    "<": "<",
    r"\ge": ">=",
    r"\geq": ">=",
    ">=": ">=",
    ">": ">",
}


def test_generated_inequality_systems_are_distinct_lines():
    """Live batches never pair one expression with two inequality signs."""
    examples: list[str] = []
    for type_id in _INEQUALITY_TYPES:
        for difficulty in (0.0, 8.0, 10.0, 12.4444, 16.0, 22.0):
            for seed in (2, 13, 27, 30, 31, 39, 101, 207, 6051):
                questions = _generate_for_type(
                    type_id,
                    {
                        "difficulty": difficulty,
                        "seed": seed,
                        "count": 8,
                        "include_answer_key": True,
                    },
                )
                assert len(questions) == 8, (type_id, difficulty, seed)
                for question in questions:
                    prompt = question.prompt_latex or ""
                    relations = _relations(prompt)
                    assert len(relations) == 2, prompt
                    (op1, expr1), (op2, expr2) = relations
                    assert expr1 != expr2, prompt
                    assert not (
                        expr1 == expr2 and _differs_only_by_strictness(op1, op2)
                    ), prompt
                    spec = (question.metadata or {}).get("answer_graph_spec") or {}
                    functions = spec.get("functions") or []
                    if len(functions) >= 2:
                        assert functions[0] != functions[1], (prompt, functions)
                    regions = spec.get("regions") or []
                    if len(regions) >= 2:
                        assert regions[0].get("op") == _REGION_OP[op1], (prompt, regions)
                        assert regions[1].get("op") == _REGION_OP[op2], (prompt, regions)
                    examples.append(prompt)
    # The reported seed is a different pair, not y \le -x with y < -x.
    reported = _generate_for_type(
        "graphing_systems_of_inequalities",
        {
            "difficulty": 12.4444,
            "seed": 6051,
            "count": 1,
            "include_answer_key": True,
        },
    )[0]
    reported_rels = _relations(reported.prompt_latex or "")
    assert reported_rels[0][1] != reported_rels[1][1]
    assert not (
        reported_rels[0][1] == reported_rels[1][1]
        and _differs_only_by_strictness(reported_rels[0][0], reported_rels[1][0])
    )
    assert len(set(examples)) > 1


def test_strictness_only_symbol_pairs():
    assert _differs_only_by_strictness(r"\le", "<")
    assert _differs_only_by_strictness("<=", "<")
    assert _differs_only_by_strictness(r"\leq", "<")
    assert _differs_only_by_strictness(r"\ge", ">")
    assert _differs_only_by_strictness(r"\geq", ">")
    assert _differs_only_by_strictness(">=", ">")
    assert not _differs_only_by_strictness("<", ">")
    assert not _differs_only_by_strictness(r"\le", r"\le")
    assert not _differs_only_by_strictness(r"\le", r"\ge")


def test_distinct_line_fallback_rejects_a_repeated_boundary(monkeypatch):
    """If the sampler keeps returning one line, the pair still differs."""
    import question_engine.frameworks.primitives.linear_forms as linear_forms

    fixed = LineCoeffs(m=Fraction(-1), b=Fraction(0))
    monkeypatch.setattr(linear_forms, "sample_graphable_line", lambda _ctx: fixed)
    ctx = build_context(
        {"difficulty": 12.0, "seed": 6051},
        [PRIM_NUMBERS, PRIM_VARIABLE, PRIM_INEQUALITIES, PRIM_EQUATIONS],
        leaf_id="graphing_systems_of_inequalities",
    )
    other = sample_distinct_graphable_line(ctx, fixed)
    assert (other.m, other.b) != (fixed.m, fixed.b)
