"""Decoupled word-problem context pools keyed by mathematical/semantic shape.

Separates surface story wording from mathematical structures and difficulty
bands so:
- No story skin is hardcoded to a specific difficulty band (preventing
  noun-swap difficulty inflation such as "juniors/seniors at D=10" vs
  "men/women at D=15").
- Multi-question worksheets at the same D automatically vary settings without
  repeating identical story templates.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import random
from typing import Any


@dataclass(frozen=True)
class ContainerContext:
    """A container holding typed/colored discrete items for sampling problems."""

    context_id: str
    container_article: str  # e.g. "A bag", "A jar", "A box"
    item_singular: str      # e.g. "marble", "token", "tile"
    item_plural: str        # e.g. "marbles", "tokens", "tiles"
    verb_draw: str          # e.g. "drawn", "selected", "picked"
    verb_draw_ing: str      # e.g. "drawing", "selecting", "picking"
    categories: tuple[str, ...]  # e.g. ("red", "blue", "green", "yellow")


@dataclass(frozen=True)
class BinaryTrialContext:
    """Repeated independent Bernoulli-like trial (success vs failure)."""

    context_id: str
    actor_intro: str        # e.g. "A basketball player"
    actor_pronoun: str      # e.g. "the player"
    trial_singular: str     # e.g. "free throw", "shot"
    trial_plural: str       # e.g. "free throws", "shots"
    action_take: str        # e.g. "takes", "attempts", "runs"
    success_verb_3sg: str   # e.g. "makes each free throw", "hits the target on each shot"
    success_once: str       # e.g. "making at least one free throw"
    ok_both: str            # e.g. "makes both free throws"
    fail_both: str          # e.g. "misses both free throws"
    ok_then_fail: str       # e.g. "makes the first free throw and misses the second"
    fail_then_ok: str       # e.g. "misses the first free throw and makes the second"
    ok2_fail1: str          # e.g. "makes the first two free throws and misses the third"
    ok1_fail2: str          # e.g. "makes the first free throw and misses the next two"
    fail1_ok2: str          # e.g. "misses the first free throw and makes the next two"


@dataclass(frozen=True)
class QualityBatchContext:
    """Two-state batch (working vs defective / passing vs failing) sampled without replacement."""

    context_id: str
    container_article: str  # e.g. "A box", "A shipment", "A tray"
    item_singular: str      # e.g. "battery", "sensor", "bulb"
    item_plural: str        # e.g. "batteries", "sensors", "bulbs"
    good_adj: str           # e.g. "working", "functioning", "passing"
    bad_adj: str            # e.g. "dead", "defective", "cracked"
    verb_select: str        # e.g. "selected", "tested", "inspected"


@dataclass(frozen=True)
class TwoGroupContext:
    """Selection from two distinct named groups (committees, teams, etc.)."""

    context_id: str
    group_noun: str         # e.g. "committee", "team", "panel", "jury"
    a_singular: str
    a_plural: str
    b_singular: str
    b_plural: str
    verb_choose: str        # e.g. "chosen", "selected", "picked"


@dataclass(frozen=True)
class FairDeviceContext:
    """Repeated independent trials on a fair multi-outcome device."""

    context_id: str
    setup_phrase: str       # e.g. "A fair six-sided die"
    action_past: str        # e.g. "rolled"
    trial_plural: str       # e.g. "rolls"
    outcome_count: int
    target_template: str    # e.g. "rolling a {target}"
    at_least_one_template: str  # e.g. "rolling at least one {target}"


CONTAINER_DRAW_CONTEXTS: tuple[ContainerContext, ...] = (
    ContainerContext(
        context_id="marbles_bag",
        container_article="A bag",
        item_singular="marble",
        item_plural="marbles",
        verb_draw="drawn",
        verb_draw_ing="drawing",
        categories=("red", "blue", "green", "yellow"),
    ),
    ContainerContext(
        context_id="tokens_jar",
        container_article="A jar",
        item_singular="token",
        item_plural="tokens",
        verb_draw="drawn",
        verb_draw_ing="drawing",
        categories=("crimson", "cobalt", "amber", "teal"),
    ),
    ContainerContext(
        context_id="tiles_box",
        container_article="A box",
        item_singular="tile",
        item_plural="tiles",
        verb_draw="selected",
        verb_draw_ing="selecting",
        categories=("gold", "silver", "bronze", "white"),
    ),
    ContainerContext(
        context_id="beads_pouch",
        container_article="A pouch",
        item_singular="bead",
        item_plural="beads",
        verb_draw="picked",
        verb_draw_ing="picking",
        categories=("purple", "orange", "white", "black"),
    ),
    ContainerContext(
        context_id="tickets_bowl",
        container_article="A bowl",
        item_singular="raffle ticket",
        item_plural="raffle tickets",
        verb_draw="drawn",
        verb_draw_ing="drawing",
        categories=("pink", "blue", "green", "gold"),
    ),
    ContainerContext(
        context_id="pens_cup",
        container_article="A cup",
        item_singular="pen",
        item_plural="pens",
        verb_draw="picked",
        verb_draw_ing="picking",
        categories=("black", "blue", "red", "green"),
    ),
    ContainerContext(
        context_id="chips_urn",
        container_article="An urn",
        item_singular="chip",
        item_plural="chips",
        verb_draw="drawn",
        verb_draw_ing="drawing",
        categories=("white", "black", "red", "blue"),
    ),
    ContainerContext(
        context_id="folders_bin",
        container_article="A bin",
        item_singular="folder",
        item_plural="folders",
        verb_draw="selected",
        verb_draw_ing="selecting",
        categories=("blue", "green", "yellow", "red"),
    ),
)

BINARY_TRIAL_CONTEXTS: tuple[BinaryTrialContext, ...] = (
    BinaryTrialContext(
        context_id="basketball_free_throws",
        actor_intro="A basketball player",
        actor_pronoun="the player",
        trial_singular="free throw",
        trial_plural="free throws",
        action_take="takes",
        success_verb_3sg="makes each free throw",
        success_once="making at least one free throw",
        ok_both="makes both free throws",
        fail_both="misses both free throws",
        ok_then_fail="makes the first free throw and misses the second",
        fail_then_ok="misses the first free throw and makes the second",
        ok2_fail1="makes the first two free throws and misses the third",
        ok1_fail2="makes the first free throw and misses the next two",
        fail1_ok2="misses the first free throw and makes the next two",
    ),
    BinaryTrialContext(
        context_id="archery_shots",
        actor_intro="An archer",
        actor_pronoun="the archer",
        trial_singular="shot",
        trial_plural="shots",
        action_take="takes",
        success_verb_3sg="hits the target on each shot",
        success_once="hitting the target at least once",
        ok_both="hits the target on both shots",
        fail_both="misses the target on both shots",
        ok_then_fail="hits the target on the first shot and misses the second",
        fail_then_ok="misses the first shot and hits the target on the second",
        ok2_fail1="hits the target on the first two shots and misses the third",
        ok1_fail2="hits the target on the first shot and misses the next two",
        fail1_ok2="misses the first shot and hits the target on the next two",
    ),
    BinaryTrialContext(
        context_id="soccer_penalties",
        actor_intro="A soccer player",
        actor_pronoun="the player",
        trial_singular="penalty kick",
        trial_plural="penalty kicks",
        action_take="attempts",
        success_verb_3sg="scores on each penalty kick",
        success_once="scoring at least once",
        ok_both="scores on both penalty kicks",
        fail_both="misses both penalty kicks",
        ok_then_fail="scores on the first penalty kick and misses the second",
        fail_then_ok="misses the first penalty kick and scores on the second",
        ok2_fail1="scores on the first two penalty kicks and misses the third",
        ok1_fail2="scores on the first penalty kick and misses the next two",
        fail1_ok2="misses the first penalty kick and scores on the next two",
    ),
    BinaryTrialContext(
        context_id="robotics_sensor",
        actor_intro="A quality-control scanner",
        actor_pronoun="the scanner",
        trial_singular="scan",
        trial_plural="scans",
        action_take="runs",
        success_verb_3sg="detects a flaw on each scan",
        success_once="detecting a flaw at least once",
        ok_both="detects a flaw on both scans",
        fail_both="fails to detect a flaw on both scans",
        ok_then_fail="detects a flaw on the first scan and fails on the second",
        fail_then_ok="fails on the first scan and detects a flaw on the second",
        ok2_fail1="detects a flaw on the first two scans and fails on the third",
        ok1_fail2="detects a flaw on the first scan and fails on the next two",
        fail1_ok2="fails on the first scan and detects a flaw on the next two",
    ),
    BinaryTrialContext(
        context_id="darts_bullseye",
        actor_intro="A darts player",
        actor_pronoun="the player",
        trial_singular="throw",
        trial_plural="throws",
        action_take="makes",
        success_verb_3sg="hits the bullseye on each throw",
        success_once="hitting the bullseye at least once",
        ok_both="hits the bullseye on both throws",
        fail_both="misses the bullseye on both throws",
        ok_then_fail="hits the bullseye on the first throw and misses the second",
        fail_then_ok="misses the first throw and hits the bullseye on the second",
        ok2_fail1="hits the bullseye on the first two throws and misses the third",
        ok1_fail2="hits the bullseye on the first throw and misses the next two",
        fail1_ok2="misses the first throw and hits the bullseye on the next two",
    ),
    BinaryTrialContext(
        context_id="trivia_questions",
        actor_intro="A quiz contestant",
        actor_pronoun="the contestant",
        trial_singular="bonus question",
        trial_plural="bonus questions",
        action_take="answers",
        success_verb_3sg="answers each bonus question correctly",
        success_once="answering at least one bonus question correctly",
        ok_both="answers both bonus questions correctly",
        fail_both="misses both bonus questions",
        ok_then_fail="answers the first bonus question correctly and misses the second",
        fail_then_ok="misses the first bonus question and answers the second correctly",
        ok2_fail1="answers the first two bonus questions correctly and misses the third",
        ok1_fail2="answers the first bonus question correctly and misses the next two",
        fail1_ok2="misses the first bonus question and answers the next two correctly",
    ),
)

QUALITY_BATCH_CONTEXTS: tuple[QualityBatchContext, ...] = (
    QualityBatchContext("batteries_box", "A box", "battery", "batteries", "working", "dead", "selected"),
    QualityBatchContext("bulbs_crate", "A crate", "light bulb", "light bulbs", "working", "burned-out", "tested"),
    QualityBatchContext("sensors_shipment", "A shipment", "sensor", "sensors", "passing", "defective", "inspected"),
    QualityBatchContext("calculators_drawer", "A drawer", "calculator", "calculators", "working", "broken", "picked"),
    QualityBatchContext("keycards_stack", "A stack", "keycard", "keycards", "active", "expired", "tested"),
    QualityBatchContext("chargers_bin", "A bin", "charger", "chargers", "working", "faulty", "selected"),
)

TWO_GROUP_CONTEXTS: tuple[TwoGroupContext, ...] = (
    TwoGroupContext("committee_juniors_seniors", "committee", "junior", "juniors", "senior", "seniors", "chosen"),
    TwoGroupContext("panel_engineers_designers", "panel", "engineer", "engineers", "designer", "designers", "selected"),
    TwoGroupContext("team_pitchers_hitters", "team", "pitcher", "pitchers", "hitter", "hitters", "chosen"),
    TwoGroupContext("crew_freshmen_sophomores", "robotics crew", "freshman", "freshmen", "sophomore", "sophomores", "picked"),
    TwoGroupContext("shift_nurses_doctors", "shift", "nurse", "nurses", "doctor", "doctors", "assigned"),
    TwoGroupContext("council_students_teachers", "council", "student", "students", "teacher", "teachers", "selected"),
)


@dataclass(frozen=True)
class SingleGroupSelectionContext:
    """Unordered selection of r items from a single pool of n distinct items."""

    context_id: str
    actor: str
    pool_phrase: str       # e.g. "a reading list of {n} books"
    item_singular: str
    item_plural: str
    selection_noun: str    # e.g. "book selections"
    verb: str              # e.g. "choose", "select", "pick"


@dataclass(frozen=True)
class ThreeGroupContext:
    """Simultaneous unordered selection across three distinct categories."""

    context_id: str
    group_noun: str
    a_singular: str
    a_plural: str
    b_singular: str
    b_plural: str
    c_singular: str
    c_plural: str
    verb_choose: str


@dataclass(frozen=True)
class NamedSelectionContext:
    """Unordered selection from a named pool of people/items with inclusion/exclusion constraints."""

    context_id: str
    group_noun: str        # e.g. "committee", "panel", "task force"
    member_plural: str     # e.g. "applicants", "members", "finalists"
    verb_choose: str       # e.g. "chosen", "selected", "picked"
    names: tuple[str, ...]


@dataclass(frozen=True)
class PartitionContext:
    """Partitioning n distinct members into labeled or unlabeled equal-size groups."""

    context_id: str
    member_plural: str
    unlabeled_group_plural: str
    reserve_group_singular: str
    labeled_names: tuple[str, str, str]
    verb_into: str


SINGLE_GROUP_SELECTION_CONTEXTS: tuple[SingleGroupSelectionContext, ...] = (
    SingleGroupSelectionContext("reading_books", "A student", "a reading list of {n} books", "book", "books", "book combinations", "choose"),
    SingleGroupSelectionContext("pizza_toppings", "A customer", "a menu of {n} pizza toppings", "topping", "toppings", "topping combinations", "pick"),
    SingleGroupSelectionContext("club_volunteers", "A coordinator", "a roster of {n} volunteers", "volunteer", "volunteers", "volunteer groups", "select"),
    SingleGroupSelectionContext("playlist_songs", "A DJ", "a catalog of {n} songs", "song", "songs", "song sets", "select"),
    SingleGroupSelectionContext("electives_catalog", "An advisor", "a list of {n} elective courses", "elective", "electives", "course combinations", "choose"),
    SingleGroupSelectionContext("exhibit_paintings", "A curator", "a collection of {n} paintings", "painting", "paintings", "gallery exhibits", "select"),
    SingleGroupSelectionContext("ice_cream_flavors", "A diner", "a case of {n} ice cream flavors", "flavor", "flavors", "flavor combinations", "pick"),
    SingleGroupSelectionContext("research_topics", "A lab partner", "a list of {n} experiment topics", "topic", "topics", "topic sets", "choose"),
)

THREE_GROUP_CONTEXTS: tuple[ThreeGroupContext, ...] = (
    ThreeGroupContext("banquet_courses", "tasting menu", "appetizer", "appetizers", "entree", "entrees", "dessert", "desserts", "selected"),
    ThreeGroupContext("council_grades", "planning committee", "sophomore", "sophomores", "junior", "juniors", "senior", "seniors", "chosen"),
    ThreeGroupContext("orchestra_sections", "chamber ensemble", "violinist", "violinists", "cellist", "cellists", "flutist", "flutists", "selected"),
    ThreeGroupContext("library_genres", "book bundle", "mystery", "mysteries", "biography", "biographies", "science book", "science books", "picked"),
    ThreeGroupContext("conference_tracks", "review board", "architect", "architects", "analyst", "analysts", "designer", "designers", "chosen"),
    ThreeGroupContext("garden_plants", "bouquet", "rose variety", "rose varieties", "tulip variety", "tulip varieties", "lily variety", "lily varieties", "selected"),
)

NAMED_SELECTION_CONTEXTS: tuple[NamedSelectionContext, ...] = (
    NamedSelectionContext("council_members", "committee", "members", "chosen", ("Alex", "Jordan", "Maya", "Devon")),
    NamedSelectionContext("panel_applicants", "panel", "applicants", "selected", ("Elena", "Marcus", "Priya", "Sam")),
    NamedSelectionContext("squad_players", "starting unit", "players", "picked", ("Liam", "Noah", "Chloe", "Zoe")),
    NamedSelectionContext("board_finalists", "advisory board", "finalists", "selected", ("Nora", "Owen", "Tariq", "Grace")),
    NamedSelectionContext("crew_technicians", "inspection crew", "technicians", "assigned", ("Caleb", "Hannah", "Leo", "Sofia")),
)

PARTITION_CONTEXTS: tuple[PartitionContext, ...] = (
    PartitionContext("players_teams", "players", "teams", "reserve squad", ("Team A", "Team B", "Team C"), "split into"),
    PartitionContext("students_study_groups", "students", "study groups", "presentation group", ("Study Group 1", "Study Group 2", "Study Group 3"), "divided into"),
    PartitionContext("researchers_lab_pods", "researchers", "lab pods", "review team", ("Pod A", "Pod B", "Pod C"), "organized into"),
    PartitionContext("travelers_vans", "travelers", "vans", "shuttle group", ("Van 1", "Van 2", "Van 3"), "grouped into"),
    PartitionContext("volunteers_project_squads", "volunteers", "project squads", "logistics crew", ("Project A", "Project B", "Project C"), "divided into"),
    PartitionContext("designers_studios", "designers", "design studios", "lead panel", ("Studio 1", "Studio 2", "Studio 3"), "split into"),
)


def pick_context(
    pool: Sequence[Any],
    rng: random.Random,
    *,
    exclude_ids: Sequence[str] = (),
    settings: Mapping[str, Any] | None = None,
    pool_key: str = "default",
) -> Any:
    """Pick a context from ``pool``, avoiding repeats within a worksheet batch."""
    if not pool:
        raise ValueError("pick_context requires a non-empty pool")

    excluded = set(exclude_ids)
    batch_tracker: set[str] | None = None
    if isinstance(settings, dict):
        raw = settings.get("_batch_used_contexts")
        if isinstance(raw, dict):
            batch_tracker = raw.setdefault(pool_key, set())
            excluded.update(batch_tracker)

    candidates = [c for c in pool if getattr(c, "context_id", None) not in excluded]
    if not candidates:
        candidates = list(pool)

    chosen = candidates[rng.randrange(len(candidates))]
    if batch_tracker is not None:
        cid = getattr(chosen, "context_id", None)
        if cid is not None:
            batch_tracker.add(cid)
    return chosen
