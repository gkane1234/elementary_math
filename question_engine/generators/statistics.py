"""Statistics and probability question generators."""

from __future__ import annotations

from typing import Callable

from ..core.models import Question
from ..frameworks.statistics import (
    BoxPlotBasicsFramework,
    CenterSpreadFramework,
    CompoundIndependentProbabilityFramework,
    CountingPrincipleFramework,
    DotPlotReadFramework,
    HistogramReadFramework,
    MeanFramework,
    MedianFramework,
    ModeFramework,
    MutuallyExclusiveProbabilityFramework,
    RangeFramework,
    SingleEventProbabilityFramework,
    StatisticalModelFramework,
)

_MEAN = MeanFramework()
_MEDIAN = MedianFramework()
_MODE = ModeFramework()
_RANGE = RangeFramework()
_CENTER_SPREAD = CenterSpreadFramework()
_DOT_PLOT_READ = DotPlotReadFramework()
_HISTOGRAM_READ = HistogramReadFramework()
_BOX_PLOT_BASICS = BoxPlotBasicsFramework()
_PROBABILITY_SINGLE = SingleEventProbabilityFramework()
_PROBABILITY_COMPOUND = CompoundIndependentProbabilityFramework()
_PROBABILITY_MUTUALLY_EXCLUSIVE = MutuallyExclusiveProbabilityFramework()
_COUNTING_PRINCIPLE = CountingPrincipleFramework()
_STATISTICAL_MODEL = StatisticalModelFramework()


def _batch(framework, topic: str, settings: dict) -> list[Question]:
    return framework.generate_batch(topic, settings)


def stats_mean(topic: str, settings: dict) -> list[Question]:
    return _batch(_MEAN, topic, settings)


def stats_median(topic: str, settings: dict) -> list[Question]:
    return _batch(_MEDIAN, topic, settings)


def stats_mode(topic: str, settings: dict) -> list[Question]:
    return _batch(_MODE, topic, settings)


def stats_range(topic: str, settings: dict) -> list[Question]:
    return _batch(_RANGE, topic, settings)


def stats_center_spread(topic: str, settings: dict) -> list[Question]:
    return _batch(_CENTER_SPREAD, topic, settings)


def stats_dot_plot_read(topic: str, settings: dict) -> list[Question]:
    return _batch(_DOT_PLOT_READ, topic, settings)


def stats_histogram_read(topic: str, settings: dict) -> list[Question]:
    return _batch(_HISTOGRAM_READ, topic, settings)


def stats_box_plot_basics(topic: str, settings: dict) -> list[Question]:
    return _batch(_BOX_PLOT_BASICS, topic, settings)


def stats_statistical_model(topic: str, settings: dict) -> list[Question]:
    return _batch(_STATISTICAL_MODEL, topic, settings)


def stats_probability_single(topic: str, settings: dict) -> list[Question]:
    return _batch(_PROBABILITY_SINGLE, topic, settings)


def stats_probability_compound_independent(topic: str, settings: dict) -> list[Question]:
    return _batch(_PROBABILITY_COMPOUND, topic, settings)


def stats_probability_mutually_exclusive(topic: str, settings: dict) -> list[Question]:
    return _batch(_PROBABILITY_MUTUALLY_EXCLUSIVE, topic, settings)


def stats_counting_principle(topic: str, settings: dict) -> list[Question]:
    return _batch(_COUNTING_PRINCIPLE, topic, settings)


def _stats_permutations(topic: str, settings: dict) -> list[Question]:
    from ..generators.utils import _make_questions
    from question_engine.settings.params import apply_counting_continuous_knobs
    import math
    import random

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_counting_continuous_knobs(settings)
    n_min = int(local.get("counting_n_min", 5))
    n_max = int(local.get("counting_n_max", 10))
    r_max = int(local.get("counting_r_max", 4))

    def build():
        n = random.randint(n_min, n_max)
        r = random.randint(2, min(r_max, n))
        prompt = rf"\text{{Evaluate }} {{}}_{{{n}}}P_{{{r}}}."
        answer = str(math.perm(n, r))
        return prompt, "permutation", answer if keyed else None

    return _make_questions(topic, count, keyed, build)


def _stats_combinations(topic: str, settings: dict) -> list[Question]:
    from ..generators.utils import _make_questions
    from question_engine.settings.params import apply_counting_continuous_knobs
    import math
    import random

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_counting_continuous_knobs(settings)
    n_min = int(local.get("counting_n_min", 5))
    n_max = int(local.get("counting_n_max", 12))
    r_max = int(local.get("counting_r_max", 5))

    def build():
        n = random.randint(n_min, n_max)
        r = random.randint(2, min(r_max, n))
        prompt = rf"\text{{Evaluate }} {{}}_{{{n}}}C_{{{r}}}."
        answer = str(math.comb(n, r))
        return prompt, "combination", answer if keyed else None

    return _make_questions(topic, count, keyed, build)


def _perm_comb_mode(topic: str, settings: dict) -> str:
    """Partition counting topics vs probability-with-permutations-and-combinations."""
    explicit = str(settings.get("perm_comb_mode") or "").strip().lower()
    if explicit in ("counting", "probability"):
        return explicit
    tl = (topic or "").lower()
    if "probability_with" in tl or "with_permutations" in tl:
        return "probability"
    return "counting"


def _perm_comb_continuous_d(settings: dict) -> float:
    raw = settings.get("difficulty")
    if raw is not None:
        try:
            return max(0.0, float(raw))
        except (TypeError, ValueError):
            pass
    tier = str(settings.get("difficulty_tier", "medium")).strip().lower()
    return {"easy": 2.0, "medium": 10.0, "hard": 20.0}.get(tier, 8.0)


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count} {word}"


def _build_perm_comb_counting(d: float) -> tuple[str, int]:
    """Build a counting problem (permutations vs combinations) scaled to ``d``."""
    import math
    import random

    if d < 4.0:
        variant = random.choice(["lineup_perm", "choose_comb", "race_perm", "pizza_comb"])
        n = random.randint(4, 8)
        r = 2
        if variant == "lineup_perm":
            return f"How many ways can {r} students be lined up from a class of {n}?", math.perm(n, r)
        if variant == "choose_comb":
            return f"How many ways can {r} students be chosen from a class of {n}?", math.comb(n, r)
        if variant == "race_perm":
            return f"In a race with {n} runners, how many ways can first and second place be awarded?", math.perm(n, 2)
        return f"How many different {r}-topping pizzas can be made from {n} available toppings?", math.comb(n, r)

    if d < 8.0:
        variant = random.choice(["officers_perm", "shelf_perm", "committee_comb", "reading_comb"])
        n = random.randint(7, 12)
        r = random.randint(3, 4)
        if variant == "officers_perm":
            return (
                f"A club of {n} members is electing a president, vice president, and secretary. "
                "How many slates of officers are possible?",
                math.perm(n, 3),
            )
        if variant == "shelf_perm":
            return f"How many ways can {r} books from {n} distinct books be arranged in a row on a shelf?", math.perm(n, r)
        if variant == "committee_comb":
            return f"How many {r}-person committees can be formed from a group of {n} people?", math.comb(n, r)
        return f"A student must choose {r} books to read from a list of {n} books. How many combinations are possible?", math.comb(n, r)

    if d < 13.0:
        variant = random.choice(["code_perm", "trophies_perm", "exam_comb", "two_group_comb"])
        if variant == "code_perm":
            n = random.randint(8, 14)
            r = random.randint(3, 5)
            return f"How many {r}-letter codes without repeated letters can be formed from {n} distinct letters?", math.perm(n, r)
        if variant == "trophies_perm":
            n = random.randint(9, 15)
            r = random.randint(3, 5)
            return f"How many ways can {r} trophies from a collection of {n} be arranged in order in a display case?", math.perm(n, r)
        if variant == "exam_comb":
            n = random.randint(10, 16)
            r = random.randint(4, 6)
            return f"On an exam, a student must select {r} problems to solve out of {n} problems. How many selections are possible?", math.comb(n, r)
        a = random.randint(4, 7)
        b = random.randint(4, 7)
        r1 = random.randint(2, min(3, a - 1))
        r2 = random.randint(2, min(3, b - 1))
        return (
            f"From {_plural(a, 'junior')} and {_plural(b, 'senior')}, how many committees of "
            f"{_plural(r1, 'junior')} and {_plural(r2, 'senior')} can be formed?",
            math.comb(a, r1) * math.comb(b, r2),
        )

    if d < 18.0:
        variant = random.choice(["two_group_comb_mid", "must_include_comb", "must_exclude_comb", "adjacent_lineup_perm"])
        if variant == "two_group_comb_mid":
            a = random.randint(6, 10)
            b = random.randint(6, 10)
            r1 = random.randint(2, 4)
            r2 = random.randint(2, 4)
            return (
                f"From {_plural(a, 'junior')} and {_plural(b, 'senior')}, how many committees of "
                f"{_plural(r1, 'junior')} and {_plural(r2, 'senior')} can be selected?",
                math.comb(a, r1) * math.comb(b, r2),
            )
        if variant == "must_include_comb":
            n = random.randint(10, 16)
            r = random.randint(4, 6)
            return (
                f"A committee of {r} is chosen from {n} members. "
                "If 1 specific member must be included, how many committees are possible?",
                math.comb(n - 1, r - 1),
            )
        if variant == "must_exclude_comb":
            n = random.randint(10, 16)
            r = random.randint(4, 6)
            return (
                f"A team of {r} is chosen from {n} players. "
                "If 2 specific players cannot be selected, how many teams are possible?",
                math.comb(n - 2, r),
            )
        n = random.randint(5, 8)
        return (
            f"How many ways can {n} students be lined up in a row "
            "if 2 specific students must stand next to each other?",
            2 * math.factorial(n - 1),
        )

    if d < 23.0:
        variant = random.choice(["officers_plus_committee", "at_least_one_comb", "choose_then_arrange", "at_least_k_comb"])
        if variant == "officers_plus_committee":
            n = random.randint(8, 13)
            k = random.randint(2, 4)
            return (
                f"From {n} club members, how many ways can a president and vice president be chosen, "
                f"along with a {k}-person committee from the remaining members?",
                math.perm(n, 2) * math.comb(n - 2, k),
            )
        if variant == "at_least_one_comb":
            a = random.randint(3, 6)
            b = random.randint(5, 9)
            r = random.randint(3, 4)
            return (
                f"A committee of {r} is selected from {_plural(a, 'teacher')} and {_plural(b, 'student')}. "
                "How many committees include at least 1 teacher?",
                math.comb(a + b, r) - math.comb(b, r),
            )
        if variant == "choose_then_arrange":
            a = random.randint(4, 7)
            b = random.randint(4, 7)
            r1 = random.randint(1, 2)
            r2 = random.randint(2, 3)
            return (
                f"From {_plural(a, 'novel')} and {_plural(b, 'biography', 'biographies')}, "
                f"how many ways can {_plural(r1, 'novel')} and {_plural(r2, 'biography', 'biographies')} "
                "be chosen and then arranged in a row on a shelf?",
                math.comb(a, r1) * math.comb(b, r2) * math.factorial(r1 + r2),
            )
        a = random.randint(4, 8)
        b = random.randint(4, 8)
        r = random.choice([3, 4])
        k = r - 1
        return (
            f"From {_plural(a, 'woman', 'women')} and {_plural(b, 'man', 'men')}, "
            f"how many committees of {r} can be formed with at least {k} women?",
            sum(math.comb(a, i) * math.comb(b, r - i) for i in range(k, min(a, r) + 1)),
        )

    variant = random.choice(["three_group_comb", "grouped_books_perm", "three_group_at_least_both", "separate_officers_two_groups"])
    if variant == "three_group_comb":
        a = random.randint(5, 8)
        b = random.randint(5, 8)
        c = random.randint(5, 8)
        r1 = random.randint(2, 3)
        r2 = random.randint(2, 3)
        r3 = random.randint(2, 3)
        return (
            f"From {_plural(a, 'freshman', 'freshmen')}, {_plural(b, 'sophomore')}, and {_plural(c, 'junior')}, "
            f"how many committees of {_plural(r1, 'freshman', 'freshmen')}, {_plural(r2, 'sophomore')}, "
            f"and {_plural(r3, 'junior')} can be selected?",
            math.comb(a, r1) * math.comb(b, r2) * math.comb(c, r3),
        )
    if variant == "grouped_books_perm":
        a = random.randint(3, 5)
        b = random.randint(3, 5)
        return (
            f"How many ways can {a} math books and {b} science books be arranged in a row on a shelf "
            "if all books of the same subject must stay together?",
            2 * math.factorial(a) * math.factorial(b),
        )
    if variant == "three_group_at_least_both":
        a = random.randint(4, 6)
        b = random.randint(4, 6)
        c = random.randint(4, 6)
        r = 4
        total = math.comb(a + b + c, r)
        no_teacher = math.comb(b + c, r)
        no_student = math.comb(a + b, r)
        neither = math.comb(b, r)
        return (
            f"From {_plural(a, 'teacher')}, {_plural(b, 'parent')}, and {_plural(c, 'student')}, "
            f"how many {r}-person panels include at least 1 teacher and at least 1 student?",
            total - no_teacher - no_student + neither,
        )
    a = random.randint(4, 7)
    b = random.randint(5, 8)
    r2 = random.randint(2, 3)
    return (
        f"From {_plural(a, 'senior')} and {_plural(b, 'junior')}, how many ways can a senior president "
        f"and senior vice president be chosen along with {_plural(r2, 'junior representative')}?",
        math.perm(a, 2) * math.comb(b, r2),
    )


def _build_perm_comb_probability(d: float):
    """Build a probability-with-permutations-or-combinations problem scaled to ``d``."""
    from fractions import Fraction
    import math
    import random

    if d < 4.0:
        variant = random.choice(["prob_comb_all_group", "prob_comb_specific_set", "prob_perm_exact_order"])
        if variant == "prob_comb_all_group":
            a = random.randint(3, 5)
            b = random.randint(3, 5)
            r = 2
            return (
                f"A committee of {r} is chosen at random from {a} girls and {b} boys. "
                f"What is the probability that all {r} chosen are girls?",
                Fraction(math.comb(a, r), math.comb(a + b, r)),
            )
        if variant == "prob_comb_specific_set":
            n = random.randint(5, 8)
            r = 2
            return (
                f"A bag contains {n} tiles numbered 1 through {n}. If {r} tiles are chosen at random, "
                f"what is the probability of choosing the {r} lowest-numbered tiles?",
                Fraction(1, math.comb(n, r)),
            )
        n = random.randint(4, 7)
        return (
            f"{n} runners compete in a race. If all finishing orders are equally likely, "
            "what is the probability that 2 specific friends finish first and second in that exact order?",
            Fraction(1, math.perm(n, 2)),
        )

    if d < 8.0:
        variant = random.choice(["prob_comb_marbles", "prob_comb_honors", "prob_perm_playlist", "prob_perm_photo"])
        if variant == "prob_comb_marbles":
            a = random.randint(4, 7)
            b = random.randint(3, 6)
            r = 3
            return (
                f"A box holds {a} red marbles and {b} blue marbles. If {r} marbles are selected at random, "
                f"what is the probability that all {r} are red?",
                Fraction(math.comb(a, r), math.comb(a + b, r)),
            )
        if variant == "prob_comb_honors":
            n = random.randint(8, 12)
            k = random.randint(4, 6)
            r = 3
            return (
                f"A group of {r} students is randomly selected from {n} applicants, including {k} honor students. "
                f"What is the probability that all {r} selected are honor students?",
                Fraction(math.comb(k, r), math.comb(n, r)),
            )
        if variant == "prob_perm_playlist":
            n = random.randint(6, 10)
            r = 3
            return (
                f"A playlist of {n} distinct songs is shuffled randomly. "
                f"What is the probability that your {r} favorite songs play first in your exact favorite order?",
                Fraction(1, math.perm(n, r)),
            )
        n = random.randint(6, 10)
        r = 3
        return (
            f"{n} finalists line up randomly for a photo. "
            f"What is the probability that {r} specific friends stand in the first {r} spots in alphabetical order?",
            Fraction(1, math.perm(n, r)),
        )

    if d < 13.0:
        variant = random.choice(["prob_two_group_committee", "prob_two_group_tokens", "prob_perm_first_r"])
        if variant == "prob_two_group_committee":
            a = random.randint(4, 7)
            b = random.randint(4, 7)
            r1 = random.randint(2, min(3, a - 1))
            r2 = random.randint(1, min(3, b - 1))
            r = r1 + r2
            return (
                f"A committee of {r} is chosen at random from {_plural(a, 'junior')} and {_plural(b, 'senior')}. "
                f"What is the probability that it has {_plural(r1, 'junior')} and {_plural(r2, 'senior')}?",
                Fraction(math.comb(a, r1) * math.comb(b, r2), math.comb(a + b, r)),
            )
        if variant == "prob_two_group_tokens":
            a = random.randint(5, 8)
            b = random.randint(4, 7)
            r1 = random.randint(2, 3)
            r2 = random.randint(2, 3)
            r = r1 + r2
            return (
                f"From a jar with {a} green and {b} yellow tokens, {r} tokens are drawn at random. "
                f"What is the probability of drawing {r1} green and {r2} yellow tokens?",
                Fraction(math.comb(a, r1) * math.comb(b, r2), math.comb(a + b, r)),
            )
        n = random.randint(8, 13)
        k = random.randint(4, 6)
        r = 3
        return (
            f"{n} books, including {k} mysteries, are arranged randomly on a shelf. "
            f"What is the probability that the first {r} books on the left are all mysteries?",
            Fraction(math.perm(k, r), math.perm(n, r)),
        )

    if d < 18.0:
        variant = random.choice(["prob_at_least_one", "prob_adjacent_row", "prob_code_vowels", "prob_two_group_exact_larger"])
        if variant == "prob_at_least_one":
            a = random.randint(3, 6)
            b = random.randint(6, 10)
            r = random.randint(3, 4)
            return (
                f"A team of {r} is chosen at random from {_plural(a, 'pitcher')} and {_plural(b, 'hitter')}. "
                "What is the probability that the team includes at least 1 pitcher?",
                Fraction(math.comb(a + b, r) - math.comb(b, r), math.comb(a + b, r)),
            )
        if variant == "prob_adjacent_row":
            n = random.randint(6, 12)
            return (
                f"{n} people sit randomly in a row of {n} chairs. "
                "What is the probability that 2 specific people sit next to each other?",
                Fraction(2 * math.factorial(n - 1), math.factorial(n)),
            )
        if variant == "prob_code_vowels":
            n = random.randint(9, 14)
            k = random.randint(4, 6)
            r = random.randint(3, min(4, k))
            return (
                f"A {r}-letter code is formed at random without repetition from {n} distinct letters, including {k} vowels. "
                f"What is the probability that all {r} letters in the code are vowels?",
                Fraction(math.perm(k, r), math.perm(n, r)),
            )
        a = random.randint(6, 9)
        b = random.randint(6, 9)
        r1 = random.randint(2, 4)
        r2 = random.randint(2, 4)
        r = r1 + r2
        return (
            f"A jury of {r} is selected at random from {_plural(a, 'man', 'men')} and {_plural(b, 'woman', 'women')}. "
            f"What is the probability of selecting {_plural(r1, 'man', 'men')} and {_plural(r2, 'woman', 'women')}?",
            Fraction(math.comb(a, r1) * math.comb(b, r2), math.comb(a + b, r)),
        )

    if d < 23.0:
        variant = random.choice(["prob_three_group_exact", "prob_at_least_k", "prob_grouped_books", "prob_officers_specific_pair"])
        if variant == "prob_three_group_exact":
            a = random.randint(4, 7)
            b = random.randint(4, 7)
            c = random.randint(4, 7)
            r1 = random.randint(1, 2)
            r2 = random.randint(2, 3)
            r3 = random.randint(1, 2)
            r = r1 + r2 + r3
            return (
                f"A committee of {r} is chosen at random from {_plural(a, 'freshman', 'freshmen')}, "
                f"{_plural(b, 'sophomore')}, and {_plural(c, 'junior')}. "
                f"What is the probability of selecting {_plural(r1, 'freshman', 'freshmen')}, "
                f"{_plural(r2, 'sophomore')}, and {_plural(r3, 'junior')}?",
                Fraction(math.comb(a, r1) * math.comb(b, r2) * math.comb(c, r3), math.comb(a + b + c, r)),
            )
        if variant == "prob_at_least_k":
            a = random.randint(4, 6)
            b = random.randint(5, 8)
            r = 4
            k = 2
            fav = sum(math.comb(a, i) * math.comb(b, r - i) for i in range(k, min(a, r) + 1))
            return (
                f"From {a} defective and {b} working calculators, {r} are tested at random. "
                f"What is the probability that at least {k} of the tested calculators are defective?",
                Fraction(fav, math.comb(a + b, r)),
            )
        if variant == "prob_grouped_books":
            a = random.randint(3, 5)
            b = random.randint(3, 5)
            return (
                f"{a} math books and {b} history books are placed randomly in a row on a shelf. "
                "What is the probability that all books of the same subject are grouped together?",
                Fraction(2 * math.factorial(a) * math.factorial(b), math.factorial(a + b)),
            )
        n = random.randint(7, 12)
        return (
            f"From {n} candidates, a president, vice president, and secretary are chosen at random. "
            "What is the probability that 2 specific friends are among the 3 officers?",
            Fraction(math.comb(n - 2, 1) * math.factorial(3), math.perm(n, 3)),
        )

    variant = random.choice(["prob_three_group_at_least_both", "prob_two_group_at_least_k_3group", "prob_team_and_leader", "prob_three_group_exact_hard"])
    if variant == "prob_three_group_at_least_both":
        a = random.randint(4, 6)
        b = random.randint(4, 6)
        c = random.randint(4, 6)
        r = 4
        total = math.comb(a + b + c, r)
        fav = total - math.comb(b + c, r) - math.comb(a + b, r) + math.comb(b, r)
        return (
            f"A panel of {r} is selected at random from {_plural(a, 'teacher')}, {_plural(b, 'parent')}, "
            f"and {_plural(c, 'student')}. What is the probability that the panel includes at least 1 teacher "
            "and at least 1 student?",
            Fraction(fav, total),
        )
    if variant == "prob_two_group_at_least_k_3group":
        a = random.randint(4, 6)
        b = random.randint(4, 6)
        c = random.randint(4, 6)
        r = 5
        k = 2
        fav = sum(math.comb(a, i) * math.comb(b + c, r - i) for i in range(k, min(a, r) + 1))
        return (
            f"A bag contains {a} gold, {b} silver, and {c} bronze coins. If {r} coins are drawn at random, "
            f"what is the probability of drawing at least {k} gold coins?",
            Fraction(fav, math.comb(a + b + c, r)),
        )
    if variant == "prob_team_and_leader":
        a = random.randint(4, 7)
        b = random.randint(4, 7)
        r1 = random.randint(2, 3)
        r2 = random.randint(2, 3)
        r = r1 + r2
        return (
            f"From {_plural(a, 'engineer')} and {_plural(b, 'designer')}, a team of {r} is chosen at random, "
            "and then a team leader is chosen at random from the team. What is the probability that the team has "
            f"{_plural(r1, 'engineer')} and {_plural(r2, 'designer')}, and an engineer is chosen as leader?",
            Fraction(math.comb(a, r1) * math.comb(b, r2) * r1, math.comb(a + b, r) * r),
        )
    a = random.randint(5, 8)
    b = random.randint(5, 8)
    c = random.randint(5, 8)
    r1 = random.randint(2, 3)
    r2 = random.randint(2, 3)
    r3 = random.randint(2, 3)
    r = r1 + r2 + r3
    return (
        f"A delegation of {r} is chosen at random from {_plural(a, 'physicist')}, {_plural(b, 'chemist')}, "
        f"and {_plural(c, 'biologist')}. What is the probability of selecting {_plural(r1, 'physicist')}, "
        f"{_plural(r2, 'chemist')}, and {_plural(r3, 'biologist')}?",
        Fraction(math.comb(a, r1) * math.comb(b, r2) * math.comb(c, r3), math.comb(a + b + c, r)),
    )


def _stats_permutations_vs_combinations(topic: str, settings: dict) -> list[Question]:
    from ..generators.utils import _make_questions, frac_latex

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    mode = _perm_comb_mode(topic, settings)
    d = _perm_comb_continuous_d(settings)

    def build():
        if mode == "probability":
            text, prob = _build_perm_comb_probability(d)
            answer = frac_latex(prob)
        else:
            text, value = _build_perm_comb_counting(d)
            answer = str(value)
        prompt = rf"\text{{{text}}}"
        return prompt, text, answer if keyed else None

    return _make_questions(topic, count, keyed, build, settings=settings)


GENERATORS: dict[str, Callable[[str, dict], list[Question]]] = {
    "stats_mean": stats_mean,
    "stats_median": stats_median,
    "stats_mode": stats_mode,
    "stats_range": stats_range,
    "stats_center_spread": stats_center_spread,
    "stats_dot_plot_read": stats_dot_plot_read,
    "stats_histogram_read": stats_histogram_read,
    "stats_box_plot_basics": stats_box_plot_basics,
    "stats_statistical_model": stats_statistical_model,
    "stats_probability_single": stats_probability_single,
    "stats_probability_compound_independent": stats_probability_compound_independent,
    "stats_probability_mutually_exclusive": stats_probability_mutually_exclusive,
    "stats_counting_principle": stats_counting_principle,
    "stats_permutations": _stats_permutations,
    "stats_combinations": _stats_combinations,
    "stats_permutations_vs_combinations": _stats_permutations_vs_combinations,
}
