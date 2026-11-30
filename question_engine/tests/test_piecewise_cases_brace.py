"""Piecewise display: the cases brace stays with the definition rows.

Live prompts use a cases environment (the brace is the environment delimiter,
not a token on its own line). Worksheet KaTeX CSS must not turn that base into
wrapping inline text, which puts the brace on a different line from the rows.
"""

from __future__ import annotations

import re
from pathlib import Path

from question_engine.api.handler import _generate_for_type

_ROOT = Path(__file__).resolve().parents[2]
_CASES = re.compile(r"\\begin\{(d?r?cases)\}(.*?)\\end\{\1\}", re.DOTALL)
_LONE_BRACE_LINE = re.compile(r"^\s*\\(?:left\s*)?\\?\{\s*$")

# Every public leaf that emits a piecewise function (not one example topic).
_PIECEWISE_TYPES = (
    "pc_piecewise_functions",
    "pc_continuity",
    "calc_limits_at_jump_discontinuities_and_kinks",
    "pc_limits_at_kinks_and_jumps",
    "calc_continuity_determining_and_classifying",
)


def assert_cases_brace_with_definitions(latex: str) -> None:
    """The brace and the first definition share one cases block."""
    assert latex
    for line in latex.splitlines():
        assert _LONE_BRACE_LINE.match(line) is None, (
            f"brace sits on its own line: {line!r} in {latex!r}"
        )
    blocks = list(_CASES.finditer(latex))
    assert blocks, f"expected a cases environment, got {latex!r}"
    for match in blocks:
        body = match.group(2)
        first_row, _, _rest = body.partition("\\\\")
        assert first_row.strip(), f"empty first cases row leaves the brace alone: {latex!r}"
        assert "\n" not in first_row, (
            f"brace separated from the first definition by a line break: {latex!r}"
        )
        before = latex[: match.start()]
        assert not re.search(r"\\left\s*\\\{\s*$", before), (
            f"\\\\left\\\\{{ is a separate line before the definitions: {latex!r}"
        )


def test_live_piecewise_cases_brace_shares_definitions() -> None:
    seen = 0
    for type_id in _PIECEWISE_TYPES:
        for difficulty in (0, 8, 16, 22):
            questions = _generate_for_type(
                type_id,
                {
                    "difficulty": difficulty,
                    "seed": 4100 + int(difficulty),
                    "count": 3,
                    "include_answer_key": True,
                },
            )
            assert questions, type_id
            for question in questions:
                for latex in (question.prompt_latex, question.answer_latex or ""):
                    if r"\begin{cases}" not in latex and r"\begin{dcases}" not in latex:
                        continue
                    assert_cases_brace_with_definitions(latex)
                    seen += 1
    assert seen >= 8, f"expected piecewise cases across topics, saw {seen}"


def _css_rule_blocks(css: str) -> list[tuple[str, str]]:
    stripped = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    return re.findall(r"([^{}]+)\{([^{}]+)\}", stripped)


def test_worksheet_css_keeps_cases_brace_on_definition_block() -> None:
    """Soft-wrap of \\text{...} must not apply to a cases/array base."""
    css = (_ROOT / "app" / "globals.css").read_text(encoding="utf-8")
    soft_wraps: list[str] = []
    locks: list[str] = []
    for selector, body in _css_rule_blocks(css):
        if ".base" not in selector:
            continue
        if (
            re.search(r"display\s*:\s*inline\s*;", body)
            and re.search(r"white-space\s*:\s*normal", body)
        ):
            soft_wraps.append(selector)
        if ":has(.mtable)" in selector and "inline-block" in body and "nowrap" in body:
            locks.append(body)
    assert soft_wraps, "expected the \\text soft-wrap rule to still exist"
    for selector in soft_wraps:
        assert ":not(:has(.mtable))" in selector, selector
    assert len(locks) >= 2, "screen and print both need the cases-base lock"
