"""Regression tests for stats_probability_mutually_exclusive chapter partitioning and correctness."""

from fractions import Fraction
import re
import unittest

from question_engine.generators.statistics import stats_probability_mutually_exclusive


TOPIC_PAIRS = [
    (
        "a2_probability_and_statistics_probability_of_mutually_exclusive_events",
        "a2_probability_and_statistics_probability_of_mutually_exclusive_events_word_problems",
    ),
    (
        "geo_probability_mutually_exclusive_events",
        "geo_probability_mutually_exclusive_events_word_problems",
    ),
    (
        "pc_probability_mutually_exclusive",
        "pc_probability_mutually_exclusive_word_problems",
    ),
]

DIFFICULTIES = [0, 5, 10, 15, 20, 25]


def _parse_fraction(ans: str) -> Fraction:
    m = re.fullmatch(r"\\frac\{(\d+)\}\{(\d+)\}", ans.strip())
    if m:
        return Fraction(int(m.group(1)), int(m.group(2)))
    return Fraction(ans.strip())


class TestMutuallyExclusiveProbability(unittest.TestCase):
    def test_mutually_exclusive_no_chapter_collision(self):
        for symbolic_topic, word_topic in TOPIC_PAIRS:
            for d in DIFFICULTIES:
                sym_qs = stats_probability_mutually_exclusive(
                    symbolic_topic,
                    {"count": 10, "difficulty": d, "seed": 100 + d, "include_answer_key": True},
                )
                word_qs = stats_probability_mutually_exclusive(
                    word_topic,
                    {"count": 10, "difficulty": d, "seed": 100 + d, "include_answer_key": True},
                )
                sym_prompt_latexs = {q.prompt_latex for q in sym_qs}
                word_prompt_latexs = {q.prompt_latex for q in word_qs}
                self.assertTrue(
                    sym_prompt_latexs.isdisjoint(word_prompt_latexs),
                    f"Collision between {symbolic_topic} and {word_topic} at D={d}",
                )

    def test_mutually_exclusive_valid_probabilities_and_determinism(self):
        for symbolic_topic, word_topic in TOPIC_PAIRS:
            for topic in (symbolic_topic, word_topic):
                for d in DIFFICULTIES:
                    settings = {"count": 8, "difficulty": d, "seed": 42 + d, "include_answer_key": True}
                    qs1 = stats_probability_mutually_exclusive(topic, settings)
                    qs2 = stats_probability_mutually_exclusive(topic, settings)
                    self.assertEqual([q.prompt_latex for q in qs1], [q.prompt_latex for q in qs2])
                    self.assertEqual([q.answer_latex for q in qs1], [q.answer_latex for q in qs2])
                    for q in qs1:
                        self.assertIsNotNone(q.answer_latex)
                        val = _parse_fraction(q.answer_latex)
                        self.assertGreaterEqual(val, Fraction(0, 1))
                        self.assertLessEqual(val, Fraction(1, 1))


if __name__ == "__main__":
    unittest.main()
