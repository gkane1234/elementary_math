"""Master Archetype Inventory and Cross-Topic Difficulty Placement Matrix."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from .roadmap import CANONICAL_DOMAINS, summarize_migration_roadmap
from .schema import (
    GLOBAL_ARCHETYPE_REGISTRY,
    ArchetypeRegistry,
    QuestionArchetype,
    _allowed_modifier_subsets,
    score_challenge_graph,
)

_REGION_ORDER: tuple[str, ...] = ("too_easy", "easy", "medium", "hard", "too_hard")
_ACTIVE_ORDER: tuple[str, ...] = ("easy", "medium", "hard")
_DEFAULT_INTENSITIES: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0)
_DEFAULT_SEEDS: tuple[int, ...] = (101, 202, 303, 404, 505, 606)


@dataclass(frozen=True)
class TopicArchetypePlacement:
    """Empirical placement of one archetype inside one topic's 5-region difficulty scale."""

    type_id: str
    learner_stage: int
    prompt_branching_factor: int
    topic_cutoffs: tuple[float, float, float, float]
    region_ranges: dict[str, tuple[float, float]]
    region_counts: dict[str, int]
    active_regions: tuple[str, ...]
    allowed_modifiers: tuple[str, ...]
    excluded_reason: str = ""


@dataclass(frozen=True)
class ArchetypeInventoryEntry:
    """Complete provenance and topic-placement entry for one atomic QuestionArchetype."""

    archetype_id: str
    domain: str
    title: str
    solving_strategy: str
    disjointness_rule: str
    compatible_modifiers: tuple[str, ...]
    required_skills: tuple[str, ...]
    source_refs: tuple[str, ...]
    standalone_stage: int
    standalone_s_range: tuple[float, float]
    topic_placements: tuple[TopicArchetypePlacement, ...]


def _escape_md_cell(text: str) -> str:
    return str(text or "").replace("|", r"\|").replace("\n", " ").strip()


def profile_archetype_inventory_entry(
    arch: QuestionArchetype,
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    intensities: Sequence[float] = _DEFAULT_INTENSITIES,
    seeds: Sequence[int] = _DEFAULT_SEEDS,
) -> ArchetypeInventoryEntry:
    """Profile standalone ``S`` range and per-topic 5-region difficulty placement for ``arch``."""
    standalone_scores: list[float] = []
    standalone_stage = 1

    if arch.generator_fn is not None:
        mod_sets: list[frozenset[str]] = [frozenset()]
        for mid in sorted(arch.compatible_modifiers):
            if mid in registry._modifiers:
                mod_sets.append(frozenset({mid}))
        for mids in mod_sets:
            for inten in intensities:
                for seed in seeds:
                    inst = registry.get_probe_instance(arch, inten, mids, seed, {})
                    bd = score_challenge_graph(inst.graph, learner_stage=None)
                    standalone_stage = max(standalone_stage, bd.learner_stage)
                    standalone_scores.append(bd.s_total)

    standalone_range = (
        (round(min(standalone_scores), 2), round(max(standalone_scores), 2))
        if standalone_scores
        else (0.0, 0.0)
    )

    topic_ids = [tid for tid in arch.topics if registry.has_topic_spec(tid)]
    topic_ids.sort(key=lambda tid: (registry.get_topic_spec(tid).learner_stage, tid))

    placements: list[TopicArchetypePlacement] = []
    for tid in topic_ids:
        spec = registry.get_topic_spec(tid)
        cfg: dict[str, Any] = {
            "_prompt_branching_factor": spec.prompt_branching_factor,
            "_learner_stage": spec.learner_stage,
        }
        blocked_skills = sorted(arch.required_skills & spec.effective_excluded_skills())
        if blocked_skills:
            placements.append(
                TopicArchetypePlacement(
                    type_id=tid,
                    learner_stage=spec.learner_stage,
                    prompt_branching_factor=spec.prompt_branching_factor,
                    topic_cutoffs=spec.effective_cutoffs(arch.archetype_id),
                    region_ranges={},
                    region_counts={"excluded": 1},
                    active_regions=(),
                    allowed_modifiers=(),
                    excluded_reason=f"excluded skills: {blocked_skills}",
                )
            )
            continue

        by_reg: dict[str, list[float]] = {r: [] for r in (*_REGION_ORDER, "excluded")}
        allowed_mod_ids: set[str] = set()
        if arch.generator_fn is not None:
            for mod_tuple in _allowed_modifier_subsets(arch, spec, cfg, registry):
                mids = frozenset(m.modifier_id for m in mod_tuple)
                allowed_mod_ids.update(mids)
                for inten in intensities:
                    for seed in seeds:
                        inst = registry.get_probe_instance(arch, inten, mids, seed, cfg)
                        bd = score_challenge_graph(inst.graph, learner_stage=spec.learner_stage)
                        reg = spec.classify_instance(inst, bd)
                        by_reg[reg].append(bd.s_total)

        region_ranges = {
            r: (round(min(by_reg[r]), 2), round(max(by_reg[r]), 2))
            for r in _REGION_ORDER
            if by_reg[r]
        }
        region_counts = {r: len(by_reg[r]) for r in (*_REGION_ORDER, "excluded") if by_reg[r]}
        active_regions = tuple(r for r in _ACTIVE_ORDER if region_counts.get(r, 0) > 0)
        excl_reason = ""
        if not active_regions and region_counts.get("excluded", 0) > 0:
            excl_reason = "excluded by topic constraints"

        placements.append(
            TopicArchetypePlacement(
                type_id=tid,
                learner_stage=spec.learner_stage,
                prompt_branching_factor=spec.prompt_branching_factor,
                topic_cutoffs=spec.effective_cutoffs(arch.archetype_id),
                region_ranges=region_ranges,
                region_counts=region_counts,
                active_regions=active_regions,
                allowed_modifiers=tuple(sorted(allowed_mod_ids)),
                excluded_reason=excl_reason,
            )
        )

    return ArchetypeInventoryEntry(
        archetype_id=arch.archetype_id,
        domain=arch.domain,
        title=arch.title,
        solving_strategy=arch.solving_strategy,
        disjointness_rule=arch.disjointness_rule,
        compatible_modifiers=tuple(sorted(arch.compatible_modifiers)),
        required_skills=tuple(sorted(arch.required_skills)),
        source_refs=tuple(arch.source_refs),
        standalone_stage=standalone_stage,
        standalone_s_range=standalone_range,
        topic_placements=tuple(placements),
    )


def _ordered_domains(
    domains: Sequence[str] | None, registry: ArchetypeRegistry
) -> list[str]:
    available = list(domains) if domains is not None else registry.all_domains()
    canon_rank = {dom_id: idx for idx, (dom_id, _title) in enumerate(CANONICAL_DOMAINS)}
    return sorted(available, key=lambda d: (canon_rank.get(d, len(canon_rank)), d))


def build_archetype_inventory(
    *,
    domains: Sequence[str] | None = None,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    intensities: Sequence[float] = _DEFAULT_INTENSITIES,
    seeds: Sequence[int] = _DEFAULT_SEEDS,
) -> list[ArchetypeInventoryEntry]:
    """Build inventory entries for all registered archetypes in ``domains``."""
    entries: list[ArchetypeInventoryEntry] = []
    for dom in _ordered_domains(domains, registry):
        for arch in registry.all_archetypes(domain=dom):
            entries.append(
                profile_archetype_inventory_entry(
                    arch,
                    registry=registry,
                    intensities=intensities,
                    seeds=seeds,
                )
            )
    return entries


def format_region_band_summary(placement: TopicArchetypePlacement) -> str:
    """Render a compact one-line difficulty placement summary for one topic."""
    if placement.excluded_reason and not placement.active_regions:
        return f"`excluded` ({placement.excluded_reason})"
    parts: list[str] = []
    if "too_easy" in placement.region_ranges:
        lo, hi = placement.region_ranges["too_easy"]
        parts.append(f"`too_easy` (`{lo:.2f}–{hi:.2f}`)")
    if placement.active_regions:
        first_r = placement.active_regions[0]
        last_r = placement.active_regions[-1]
        lo = min(placement.region_ranges[r][0] for r in placement.active_regions)
        hi = max(placement.region_ranges[r][1] for r in placement.active_regions)
        label = f"**{first_r}**" if first_r == last_r else f"**{first_r}**–**{last_r}**"
        parts.append(f"{label} (`{lo:.2f}–{hi:.2f}`)")
    if "too_hard" in placement.region_ranges:
        lo, hi = placement.region_ranges["too_hard"]
        parts.append(f"`too_hard` (`{lo:.2f}–{hi:.2f}`)")
    return ", ".join(parts) if parts else "`—`"


def render_domain_inventory_markdown(
    domain: str,
    entries: Sequence[ArchetypeInventoryEntry],
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    heading_level: int = 2,
) -> str:
    """Render inventory, provenance, and Archetype × Topic difficulty matrix for one domain."""
    h = "#" * max(1, heading_level)
    h_sub = "#" * max(2, heading_level + 1)
    dom_entries = [e for e in entries if e.domain == domain]

    title = dict(CANONICAL_DOMAINS).get(domain, domain)
    n_mods = 0
    n_shifts = 0
    if registry.has_domain_pack(domain):
        pack = registry.get_domain_pack(domain)
        title = pack.title
        n_mods = len(pack.modifiers)
        n_shifts = len(pack.shift_pairs)
    n_topics = len(registry.all_topics(domain=domain))

    lines: list[str] = [
        f"{h} `{domain}` — {title}",
        "",
        f"{len(dom_entries)} atomic archetypes · {n_mods} modifiers · {n_topics} topics · {n_shifts} cross-topic shift checks.",
        "",
        f"{h_sub} Generatable Archetypes & Provenance",
        "",
        "| Archetype | Strategy & Disjointness | Modifiers | Skills | Provenance | Standalone `S` | Topics & Difficulty Placement |",
        "|---|---|---|---|---|---:|---|",
    ]
    for e in dom_entries:
        strat = f"**{_escape_md_cell(e.title)}** — {_escape_md_cell(e.solving_strategy)} *Disjointness:* {_escape_md_cell(e.disjointness_rule)}"
        mods = ", ".join(f"`{m}`" for m in e.compatible_modifiers) or "—"
        skills = ", ".join(f"`{s}`" for s in e.required_skills) or "—"
        refs = "<br>".join(f"`{r}`" for r in e.source_refs) or "—"
        s_lo, s_hi = e.standalone_s_range
        s_col = f"`{s_lo:.2f}–{s_hi:.2f}` (l={e.standalone_stage})"
        t_lines = [
            f"`{p.type_id}` (l={p.learner_stage}): {format_region_band_summary(p)}"
            for p in e.topic_placements
        ]
        topics_col = "<br>".join(t_lines) or "—"
        lines.append(
            f"| `{e.archetype_id}` | {strat} | {mods} | {skills} | {refs} | {s_col} | {topics_col} |"
        )

    lines.extend([
        "",
        f"{h_sub} Archetype × Topic Difficulty Placement",
        "",
        "| Archetype | Topic | Stage | Cutoffs `(c1, c2, c3, c4)` | Allowed Modifiers | `too_easy` | **`easy`** | **`medium`** | **`hard`** | `too_hard` |",
        "|---|---|---:|---|---|---|---|---|---|---|",
    ])
    for e in dom_entries:
        for p in e.topic_placements:
            cut_s = f"`({', '.join(f'{c:.2f}' for c in p.topic_cutoffs)})`"
            mods_s = ", ".join(f"`{m}`" for m in p.allowed_modifiers) or "—"
            if p.excluded_reason and not p.active_regions:
                lines.append(
                    f"| `{e.archetype_id}` | `{p.type_id}` | {p.learner_stage} | {cut_s} | {mods_s} | `excluded` | `excluded` | `excluded` | `excluded` | `excluded` |"
                )
                continue
            cells = []
            for r in _REGION_ORDER:
                if r in p.region_ranges:
                    lo, hi = p.region_ranges[r]
                    cells.append(f"`{lo:.2f}–{hi:.2f}`")
                else:
                    cells.append("—")
            lines.append(
                f"| `{e.archetype_id}` | `{p.type_id}` | {p.learner_stage} | {cut_s} | {mods_s} | "
                + " | ".join(cells)
                + " |"
            )

    lines.append("")
    return "\n".join(lines)


def render_master_archetype_catalog_markdown(
    *,
    domains: Sequence[str] | None = None,
    all_catalog_type_ids: Iterable[str] | None = None,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> str:
    """Render the full standalone ``ARCHETYPE_CATALOG.md`` inventory document."""
    dom_list = _ordered_domains(domains, registry)
    entries = build_archetype_inventory(domains=dom_list, registry=registry)
    n_pairs = sum(len(e.topic_placements) for e in entries)

    lines: list[str] = [
        "# Master Archetype Inventory (Challenge-Graph v2)",
        "",
        "> Generated deterministically by:",
        "> ```bash",
        "> PYTHONPATH=. python3 scripts/preview_archetypes.py --catalog --domain all --out ARCHETYPE_CATALOG.md",
        "> ```",
        "> Do not hand-edit generated tables; update archetype `source_refs` / `TopicSpec` definitions and regenerate.",
        "",
        f"**Totals:** `{len(entries)}` atomic archetypes across `{len(dom_list)}` migrated domain(s) · `{n_pairs}` `(archetype, topic)` placements.",
        "",
    ]

    if all_catalog_type_ids is not None:
        rows = summarize_migration_roadmap(all_catalog_type_ids, registry=registry)
        tot_cat = sum(r["total_catalog_topics"] for r in rows)
        tot_mig = sum(r["migrated_catalog_topics"] for r in rows)
        tot_extra = sum(r["archetype_only_topics"] for r in rows)
        lines.extend([
            f"## Domain Migration Progress (`{tot_mig}/{tot_cat}` catalog topics migrated; `+{tot_extra}` archetype-only)",
            "",
            "| Domain | Title | Total | Migrated | Arch-Only | Remaining |",
            "|---|---|---:|---:|---:|---:|",
        ])
        for r in rows:
            lines.append(
                f"| `{r['domain']}` | {r['title']} | {r['total_catalog_topics']} | "
                f"{r['migrated_catalog_topics']} | {r['archetype_only_topics']} | {r['remaining_catalog_topics']} |"
            )
        lines.append("")

    for dom in dom_list:
        lines.append(render_domain_inventory_markdown(dom, entries, registry=registry, heading_level=2))

    lines.extend([
        "## Upcoming Domain Mining Inputs (Legacy OpenStax Form Catalogs)",
        "",
        "For domains not yet migrated to Challenge-Graph v2, 26 earlier OpenStax form-catalog JSON files (436 forms, 384 implemented / 52 tracked gaps) remain under `question_engine/frameworks/primitives/openstax_form_catalogs/` as mining references alongside local CNXML bundles in `textbooks/openstax/repos/`.",
        "",
    ])
    return "\n".join(lines)
