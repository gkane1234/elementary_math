import json
import os
import random
import sys
from typing import Any

from ..core.base import QUESTION_TYPES, list_question_types
from ..utils.instruction_latex import repair_instruction_latex
from ..utils.layout import resolve_column_count
from ..core.models import Question, QuestionSet
from ..settings.presets import apply_difficulty_presets, resolve_setting_profile_for_type


def _json_response(status: int, body: dict[str, Any]) -> tuple[int, dict[str, str], str]:
    return status, {"Content-Type": "application/json"}, json.dumps(body)


def _log_generated_enabled() -> bool:
    """Log each generated question to stderr. Off with QE_LOG_GENERATED=0/false/off."""
    raw = os.environ.get("QE_LOG_GENERATED", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _difficulty_label(settings: dict[str, Any]) -> str | None:
    tier = settings.get("difficulty_tier")
    difficulty = settings.get("difficulty")
    if tier is not None and str(tier).strip():
        if difficulty is not None and str(difficulty).strip():
            return f"{tier} (d={difficulty})"
        return str(tier)
    if difficulty is not None and str(difficulty).strip():
        return str(difficulty)
    return None


def _log_generated_questions(
    type_id: str,
    settings: dict[str, Any],
    questions: list[Question],
) -> None:
    if not _log_generated_enabled() or not questions:
        return
    difficulty = _difficulty_label(settings)
    sep = "=" * 56
    for index, question in enumerate(questions, start=1):
        lines = [
            sep,
            f"GENERATED [{index}/{len(questions)}]",
            f"topic: {type_id}",
        ]
        if difficulty:
            lines.append(f"difficulty: {difficulty}")
        lines.append("prompt:")
        lines.append(question.prompt_latex or "")
        if question.answer_latex:
            lines.append("answer:")
            lines.append(question.answer_latex)
        # Pedagogy QA flags (e.g. nonclassroom_factor_step).
        qa_flags = None
        if question.metadata:
            qa_flags = question.metadata.get("qa_flags")
            if not qa_flags:
                solution = question.metadata.get("solution")
                if isinstance(solution, dict):
                    qa_flags = solution.get("qa_flags")
        if qa_flags:
            lines.append("qa_flags:")
            lines.append(", ".join(str(f) for f in qa_flags))
            details = (
                question.metadata.get("qa_flag_details") if question.metadata else None
            )
            if not details and question.metadata:
                solution = question.metadata.get("solution")
                if isinstance(solution, dict):
                    details = solution.get("qa_flag_details")
            if details:
                for detail in details:
                    if isinstance(detail, dict):
                        role = detail.get("role") or "?"
                        deg = detail.get("degree")
                        latex = detail.get("latex") or ""
                        lines.append(f"  - {role} (deg={deg}): {latex}")
        # Optional show-steps experiment: student-order LaTeX on metadata.
        raw_steps = question.metadata.get("solution_steps") if question.metadata else None
        if not raw_steps and question.metadata:
            solution = question.metadata.get("solution")
            if isinstance(solution, dict):
                raw_steps = solution.get("solution_steps")
                if not raw_steps:
                    gen = solution.get("generation_steps") or []
                    raw_steps = list(reversed(gen))
        if raw_steps:
            lines.append("steps:")
            for step_index, step in enumerate(raw_steps, start=1):
                if isinstance(step, dict):
                    latex = step.get("latex") or ""
                else:
                    latex = str(step)
                lines.append(f"Step {step_index}: {latex}")
        lines.append(sep)
        print("\n".join(lines), file=sys.stderr, flush=True)


def _settings_for_regeneration(settings: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in settings.items() if key not in {"count", "max_columns"}}


def _resolve_generation_settings(type_id: str, settings: dict[str, Any]) -> dict[str, Any]:
    profile = resolve_setting_profile_for_type(type_id)
    question_type = QUESTION_TYPES.get(type_id)
    merged = dict(settings)
    defaults: dict[str, Any] | None = None
    if question_type is not None:
        config = getattr(question_type, "_setting_config", None)
        if profile is None:
            profile = getattr(question_type, "setting_profile", None)
            if profile is None and config is not None:
                profile = getattr(config, "setting_profile", None)
        # Schema defaults fill gaps after presets (below). Do not merge them
        # before apply_difficulty_presets — that would freeze easy-form toggles
        # and block continuous-D / EMH form ladders.
        defaults = getattr(config, "setting_defaults", None) if config is not None else None
    # Request settings win over presets; presets fill request gaps.
    resolved = apply_difficulty_presets(merged, type_id=type_id, setting_profile=profile)
    # Schema defaults (e.g. include_graph_metadata) only when still omitted.
    if defaults:
        resolved = {**defaults, **resolved}
    return resolved


def _annotate_questions(
    questions: list[Question],
    question_type,
    settings: dict[str, Any],
    *,
    fallback_instruction: str = "",
) -> list[Question]:
    generation_settings = _settings_for_regeneration(settings)
    raw_instr = (
        question_type.instruction_latex
        if question_type is not None
        else (fallback_instruction or r"\text{Solve or simplify completely.}")
    )
    for question in questions:
        question.metadata = {
            **question.metadata,
            "generation_settings": generation_settings,
            "instruction_latex": repair_instruction_latex(raw_instr),
        }
    return questions


def _assemble_distinct_questions(
    batches: list[tuple[str, dict[str, Any], dict[str, Any] | None, list[Question]]],
) -> list[Question]:
    """Drop exact copies by redrawing the later slot with a new seed.

    ``batches`` are ``(type_id, settings, section or None, questions)`` in sheet
    order. A count=1 section that is redrawn stores the seed that produced the
    kept question so a later replay does not return the copy.
    """
    from question_engine.progressive import distinct_retry_seed, ensure_distinct_slots

    flat: list[Question] = []
    origins: list[tuple[str, dict[str, Any], dict[str, Any] | None, int]] = []
    for type_id, settings, section, questions in batches:
        produced = len(questions)
        for question in questions:
            flat.append(question)
            origins.append((type_id, settings, section, produced))

    def redraw(index: int, attempt: int) -> Question | None:
        type_id, settings, _section, _produced = origins[index]
        retry = dict(settings)
        retry["count"] = 1
        retry["seed"] = distinct_retry_seed(settings.get("seed"), attempt, index)
        drawn = _generate_for_type(type_id, retry)
        return drawn[0] if drawn else None

    unique = ensure_distinct_slots(flat, redraw)
    for index, question in enumerate(unique):
        if question is flat[index]:
            continue
        _type_id, _settings, section, produced = origins[index]
        if produced != 1 or not isinstance(section, dict):
            continue
        stored = section.get("settings")
        if not isinstance(stored, dict):
            continue
        seed = (question.metadata or {}).get("generation_settings", {}).get("seed")
        if seed is not None:
            stored["seed"] = seed
    return unique


def _generate_for_type(type_id: str, settings: dict[str, Any]) -> list[Question]:
    from question_engine.archetypes import (
        GLOBAL_ARCHETYPE_REGISTRY,
        generate_for_topic_from_archetypes,
        has_archetypes_for_topic,
    )

    question_type = QUESTION_TYPES.get(type_id)
    has_arch = has_archetypes_for_topic(type_id)
    if question_type is None and not has_arch:
        raise ValueError(f"Unknown question type: {type_id}")

    resolved = _resolve_generation_settings(type_id, settings)
    raw_flag = resolved.get("use_archetype_engine")
    if raw_flag is True:
        should_use_arch = has_arch
    elif raw_flag is False:
        should_use_arch = False
    else:
        should_use_arch = has_arch and (
            question_type is None or GLOBAL_ARCHETYPE_REGISTRY.is_topic_default_live(type_id)
        )
    if not should_use_arch and question_type is None:
        raise ValueError(f"Unknown question type: {type_id}")

    # Honor a worksheet seed even when the generator never passes settings into
    # make_questions. Index 0 keeps the section seed; count>1 generators that
    # already reseed per item overwrite this with the same mix. Restore the
    # process RNG afterward so a seeded sheet does not change the next unseeded draw.
    from question_engine.diagrams.figure_families import apply_batch_seed

    prior_random = random.getstate() if resolved.get("seed") is not None else None
    apply_batch_seed(resolved, int(resolved.get("_batch_index") or 0))
    try:
        if should_use_arch:
            questions = generate_for_topic_from_archetypes(type_id, resolved)
        else:
            questions = question_type.generate(resolved)
    finally:
        if prior_random is not None:
            random.setstate(prior_random)

    fallback_instr = (
        GLOBAL_ARCHETYPE_REGISTRY.get_topic_spec(type_id).instruction_latex
        if (question_type is None and has_arch)
        else ""
    )
    annotated = _annotate_questions(
        questions, question_type, resolved, fallback_instruction=fallback_instr
    )
    _log_generated_questions(type_id, resolved, annotated)
    return annotated


def handle_generate(body: dict[str, Any]) -> tuple[int, dict[str, str], str]:
    title = body.get("title") or "Worksheet"
    worksheet_settings = body.get("worksheet_settings", {})
    sections = body.get("sections")

    try:
        return _handle_generate_body(title, worksheet_settings, sections, body)
    except Exception as error:  # noqa: BLE001 — surface generator failures to the client
        return _json_response(500, {"error": str(error) or "Generation failed"})


def _expand_progressive(
    progressive: dict[str, Any],
    worksheet_settings: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build count=1 sections with a global D ramp from a ``progressive`` payload."""
    from question_engine.progressive import build_progressive_sections, parse_progressive_body

    built = build_progressive_sections(**parse_progressive_body(progressive))
    snapshot = dict(worksheet_settings)
    snapshot["progressive"] = built["plan"]
    return built["sections"], snapshot


def _handle_generate_body(
    title: str,
    worksheet_settings: dict[str, Any],
    sections: Any,
    body: dict[str, Any],
) -> tuple[int, dict[str, str], str]:
    progressive = body.get("progressive")
    if progressive and isinstance(progressive, dict):
        try:
            sections, worksheet_settings = _expand_progressive(progressive, worksheet_settings)
        except ValueError as error:
            return _json_response(400, {"error": str(error)})

        # Plan-only: return sections/topics without generating questions.
        if progressive.get("plan_only"):
            return _json_response(
                200,
                {
                    "title": title,
                    "questions": [],
                    "settings_snapshot": worksheet_settings,
                    "progressive": worksheet_settings.get("progressive"),
                    "sections": sections,
                },
            )

    if sections:
        # count=1 sections that share a worksheet seed would all replay batch index 0.
        # Progressive expansion already mixed these; distinct seeds are left alone.
        if isinstance(sections, list):
            from question_engine.progressive import assign_slot_seeds

            assign_slot_seeds(sections)
        batches: list[tuple[str, dict[str, Any], dict[str, Any] | None, list[Question]]] = []
        for section in sections:
            if not isinstance(section, dict):
                return _json_response(400, {"error": "Each section requires type_id"})
            type_id = section.get("type_id")
            if not type_id:
                return _json_response(400, {"error": "Each section requires type_id"})

            section_settings = dict(section.get("settings", {}))
            section_settings["count"] = int(section.get("count", section_settings.get("count", 1)))

            try:
                produced = _generate_for_type(type_id, section_settings)
            except ValueError as error:
                return _json_response(404, {"error": str(error)})
            batches.append((str(type_id), section_settings, section, produced))
        all_questions = _assemble_distinct_questions(batches)

        columns = resolve_column_count(
            len(all_questions),
            worksheet_settings.get("max_columns", "auto"),
        )
        question_set = QuestionSet(
            title=title,
            questions=all_questions,
            settings_snapshot=worksheet_settings,
            columns=columns,
        )
        payload = question_set.to_dict()
        if isinstance(sections, list):
            # Echo sections, including any seed changed to escape a duplicate.
            payload["sections"] = sections
        progressive_plan = worksheet_settings.get("progressive")
        if progressive_plan:
            payload["progressive"] = progressive_plan
        return _json_response(200, payload)

    type_id = body.get("type_id")
    if not type_id:
        return _json_response(400, {"error": "type_id, sections, or progressive is required"})

    question_type = QUESTION_TYPES.get(type_id)
    settings = body.get("settings", {})
    if not isinstance(settings, dict):
        settings = {}
    try:
        produced = _generate_for_type(type_id, settings)
    except ValueError as error:
        return _json_response(404, {"error": str(error)})
    questions = _assemble_distinct_questions(
        [(str(type_id), settings, None, produced)]
    )
    columns = resolve_column_count(len(questions), settings.get("max_columns", "auto"))
    if question_type is not None:
        instr_latex = repair_instruction_latex(question_type.instruction_latex)
        instr_text = question_type.instruction_text
    else:
        first_instr = (questions[0].metadata or {}).get("instruction_latex", "") if questions else ""
        instr_latex = repair_instruction_latex(first_instr) if first_instr else ""
        instr_text = ""
    question_set = QuestionSet(
        title=title,
        questions=questions,
        settings_snapshot=settings,
        instruction_latex=instr_latex,
        instruction_text=instr_text,
        columns=columns,
    )
    return _json_response(200, question_set.to_dict())


def handle_question_types() -> tuple[int, dict[str, str], str]:
    return _json_response(200, {"types": list_question_types()})
