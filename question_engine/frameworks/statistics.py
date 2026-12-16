"""Statistics framework — data sets, chart metadata, and probability prompts."""

from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from statistics import median as stats_median
from typing import Any, Literal

from .base import QuestionFramework
from .form_mix import form_slot
from ..core.metadata import question_metadata
from ..generators.utils import frac_latex, random_int_range

ChartType = Literal["dot_plot", "histogram", "box_plot", "bar_chart", "line_plot"]
MeasureType = Literal["mean", "median", "mode", "range"]
ProbabilityFormat = Literal["fraction", "decimal", "percent"]

_MEASURE_LABELS: dict[MeasureType, str] = {
    "mean": "mean",
    "median": "median",
    "mode": "mode",
    "range": "range",
}


@dataclass
class DataSetSpec:
    """Synthetic or sampled data for statistics items."""

    values: list[float] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    unit: str = ""
    frequencies: dict[str, int] = field(default_factory=dict)


@dataclass
class ChartSpec:
    """Chart rendering hints stored in question metadata."""

    chart_type: ChartType
    title: str = ""
    x_label: str = ""
    y_label: str = ""
    bin_width: float | None = None
    bins: list[tuple[float, float]] = field(default_factory=list)
    five_number_summary: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class StatisticsParams:
    size_min: int
    size_max: int
    value_min: int
    value_max: int
    integer_data_only: bool
    measure_type: str
    probability_format: ProbabilityFormat


def _bounded_int(settings: dict, key: str, default: int) -> int:
    return int(settings.get(key, default))


def _int_range(
    settings: dict,
    min_key: str,
    max_key: str,
    *,
    lo_default: int,
    hi_default: int,
) -> tuple[int, int]:
    lo = _bounded_int(settings, min_key, lo_default)
    hi = _bounded_int(settings, max_key, hi_default)
    return min(lo, hi), max(lo, hi)


def statistics_params_from_settings(settings: dict) -> StatisticsParams:
    size_min, size_max = _int_range(
        settings, "data_set_size_min", "data_set_size_max", lo_default=5, hi_default=10
    )
    value_min, value_max = _int_range(
        settings, "value_min", "value_max", lo_default=1, hi_default=20
    )
    probability_format = str(settings.get("probability_format", "fraction"))
    if probability_format not in ("fraction", "decimal", "percent"):
        probability_format = "fraction"
    return StatisticsParams(
        size_min=size_min,
        size_max=size_max,
        value_min=value_min,
        value_max=value_max,
        integer_data_only=bool(settings.get("integer_data_only", True)),
        measure_type=str(settings.get("measure_type", "random")),
        probability_format=probability_format,  # type: ignore[arg-type]
    )


def _stats_continuous_d(settings: dict) -> float | None:
    """Return continuous difficulty when present; else None (use EMH presets only)."""
    if "difficulty" not in settings or settings["difficulty"] is None:
        return None
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    return max(0.0, settings_difficulty(settings, default=6.0))


def continuous_statistics_params(settings: dict) -> StatisticsParams:
    """Merge explicit settings with continuous-D effort targets for data size/range.

    Effort is *not* just larger numbers: mid/high D prefer more points and a wider
    support so counting / binning / averaging takes more steps.
    """
    base = statistics_params_from_settings(settings)
    d = _stats_continuous_d(settings)
    if d is None:
        return base
    # Continuous overlay (caller-explicit keys still win via base defaults above
    # only when set before presets — here we refine size/value from D).
    size_min = max(3, int(4 + d / 5))
    size_max = max(size_min, int(6 + d / 2.5))
    value_min = 1
    value_max = max(6, int(8 + 1.8 * d))
    # Honor explicit overrides when the client set them without going through presets.
    if "data_set_size_min" in settings and "difficulty" in settings:
        # Prefer continuous targets when difficulty is the driver.
        pass
    return StatisticsParams(
        size_min=size_min,
        size_max=size_max,
        value_min=value_min,
        value_max=value_max,
        integer_data_only=base.integer_data_only,
        measure_type=base.measure_type,
        probability_format=base.probability_format,
    )


def _generate_data_set(settings: dict, *, params: StatisticsParams | None = None) -> list[float]:
    params = params or continuous_statistics_params(settings)
    count = random.randint(params.size_min, params.size_max)
    values: list[float] = []
    d = _stats_continuous_d(settings)
    # At higher D, bias toward fewer unique values with taller stacks (dot plots)
    # or deliberately awkward means (center/spread) — callers may reshuffle.
    if d is not None and d >= 14.0 and params.integer_data_only and random.random() < 0.45:
        n_unique = max(3, min(count - 1, int(3 + d / 8)))
        pool = [
            float(random_int_range(params.value_min, params.value_max))
            for _ in range(n_unique)
        ]
        for _ in range(count):
            values.append(random.choice(pool))
        return values
    for _ in range(count):
        if params.integer_data_only:
            values.append(float(random_int_range(params.value_min, params.value_max)))
        else:
            whole = random_int_range(params.value_min, params.value_max)
            values.append(round(whole + random.random(), 1))
    return values


def _pick_center_spread_measure(settings: dict, explicit: MeasureType | None) -> MeasureType:
    """Mode ladder: range/mode → median → mean (awkward totals) as D rises."""
    if explicit is not None:
        return explicit
    measure = str(settings.get("measure_type", "random"))
    if measure in _MEASURE_LABELS:
        return measure  # type: ignore[return-value]
    d = _stats_continuous_d(settings)
    if d is None:
        return random.choice(["mean", "median", "mode", "range"])
    if d < 4.0:
        return random.choice(["range", "range", "mode"])
    if d < 8.0:
        return random.choice(["range", "mode", "mode", "median"])
    if d < 13.0:
        return random.choice(["median", "median", "mode", "mean"])
    if d < 18.0:
        return random.choice(["mean", "mean", "median"])
    return random.choice(["mean", "mean", "mean", "median"])


def _dot_plot_task_mode(settings: dict) -> str:
    """count → compare → mode → mean/median from listed dots."""
    d = _stats_continuous_d(settings)
    if d is None:
        return "count"
    if d < 5.0:
        return "count"
    if d < 11.0:
        return random.choice(["count", "count", "total", "compare"])
    if d < 17.0:
        return random.choice(["compare", "mode", "mode", "total"])
    return random.choice(["mode", "mean", "median", "compare"])


def _histogram_task_mode(settings: dict) -> str:
    d = _stats_continuous_d(settings)
    if d is None:
        return "count_bin"
    if d < 5.0:
        return "count_bin"
    if d < 11.0:
        return random.choice(["count_bin", "count_bin", "most"])
    if d < 17.0:
        return random.choice(["most", "compare", "count_bin"])
    return random.choice(["compare", "most", "span_total"])


def _box_plot_task_mode(settings: dict) -> str:
    d = _stats_continuous_d(settings)
    if d is None:
        return random.choice(["median", "iqr", "range"])
    if d < 5.0:
        return "median"
    if d < 10.0:
        return random.choice(["median", "range", "range"])
    if d < 16.0:
        return random.choice(["range", "iqr", "iqr"])
    return random.choice(["iqr", "iqr", "q1", "q3"])


def _values_latex(values: list[float]) -> str:
    formatted = [str(int(v)) if v == int(v) else f"{v:.1f}" for v in values]
    return ",\\ ".join(formatted)


def _compute_mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _compute_median(values: list[float]) -> float:
    return float(stats_median(values))


def _compute_mode(values: list[float]) -> float:
    counts = Counter(values)
    max_count = max(counts.values())
    modes = sorted(value for value, count in counts.items() if count == max_count)
    return modes[0]


def _compute_range(values: list[float]) -> float:
    return max(values) - min(values)


def _resolve_measure(settings: dict, explicit: MeasureType | None = None) -> MeasureType:
    if explicit is not None:
        return explicit
    measure = str(settings.get("measure_type", "random"))
    if measure in _MEASURE_LABELS:
        return measure  # type: ignore[return-value]
    return random.choice(["mean", "median", "mode", "range"])


def _compute_measure(values: list[float], measure: MeasureType) -> float:
    if measure == "mean":
        return _compute_mean(values)
    if measure == "median":
        return _compute_median(values)
    if measure == "mode":
        return _compute_mode(values)
    return _compute_range(values)


def _format_numeric_answer(value: float, *, integer_only: bool) -> str:
    if value == int(value):
        return str(int(round(value)))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _format_probability(probability: Fraction, settings: dict) -> str:
    params = statistics_params_from_settings(settings)
    if params.probability_format == "decimal":
        return f"{float(probability):.2f}".rstrip("0").rstrip(".")
    if params.probability_format == "percent":
        pct = float(probability) * 100
        if pct == int(pct):
            return f"{int(pct)}\\%"
        return f"{pct:.1f}\\%"
    return frac_latex(probability)


def _frequency_table(values: list[float]) -> dict[str, int]:
    counts = Counter(values)
    return {str(int(v) if v == int(v) else v): count for v, count in sorted(counts.items())}


def _data_metadata(
    values: list[float],
    chart: ChartSpec | None = None,
) -> dict[str, Any]:
    from ..diagrams.charts import box_plot_svg, dot_plot_svg, histogram_svg

    data = DataSetSpec(
        values=values,
        frequencies=_frequency_table(values),
    )
    meta: dict[str, Any] = {
        "data_set": {
            "values": data.values,
            "labels": data.labels,
            "unit": data.unit,
            "frequencies": data.frequencies,
        },
    }
    if chart is not None:
        meta["chart_spec"] = {
            "chart_type": chart.chart_type,
            "title": chart.title,
            "x_label": chart.x_label,
            "y_label": chart.y_label,
            "bin_width": chart.bin_width,
            "bins": [{"low": low, "high": high} for low, high in chart.bins],
            "five_number_summary": chart.five_number_summary,
        }
        if chart.chart_type == "dot_plot":
            meta["diagram_svg"] = dot_plot_svg(values, title=chart.title or "Dot plot")
        elif chart.chart_type == "histogram":
            bins = chart.bins or _histogram_bins(values, int(chart.bin_width or 2))
            meta["diagram_svg"] = histogram_svg(
                values, bins, title=chart.title or "Histogram"
            )
        elif chart.chart_type == "box_plot":
            summary = chart.five_number_summary or _five_number_summary(values)
            meta["diagram_svg"] = box_plot_svg(
                summary, title=chart.title or "Box plot"
            )
    return question_metadata(**meta)



def _histogram_bins(values: list[float], bin_width: int) -> list[tuple[float, float]]:
    minimum = int(min(values))
    maximum = int(max(values))
    start = (minimum // bin_width) * bin_width
    bins: list[tuple[float, float]] = []
    edge = start
    while edge <= maximum:
        bins.append((float(edge), float(edge + bin_width)))
        edge += bin_width
    if not bins:
        bins.append((float(minimum), float(minimum + bin_width)))
    return bins


def _count_in_bin(values: list[float], low: float, high: float) -> int:
    return sum(1 for value in values if low <= value < high)


def _five_number_summary(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    n = len(ordered)
    midpoint = n // 2
    lower_half = ordered[:midpoint]
    upper_half = ordered[midpoint + (n % 2) :]
    return {
        "min": ordered[0],
        "q1": _compute_median(lower_half),
        "median": _compute_median(ordered),
        "q3": _compute_median(upper_half),
        "max": ordered[-1],
    }


class StatisticsFramework(QuestionFramework):
    """Shared batch generation for statistics and data-display types."""

    chart_type: ChartType = "dot_plot"

    def __init__(self, chart_type: ChartType = "dot_plot"):
        self.chart_type = chart_type

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        values = _generate_data_set(settings)
        chart = ChartSpec(chart_type=self.chart_type)
        return _data_metadata(values, chart)

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        raise NotImplementedError(
            "StatisticsFramework.build_prompt is abstract; use a concrete subclass."
        )

    def build_question_metadata(
        self,
        settings: dict,
        *,
        prompt_latex: str,
        prompt_text: str,
        answer: str | None,
    ) -> dict[str, Any]:
        return {}


class CenterSpreadFramework(StatisticsFramework):
    """Find mean, median, mode, or range from a listed data set."""

    def __init__(self, measure: MeasureType | None = None):
        super().__init__(chart_type="dot_plot")
        self.measure = measure
        self._last_values: list[float] = []
        self._last_chart: ChartSpec | None = None

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        params = continuous_statistics_params(settings)
        values = _generate_data_set(settings, params=params)
        measure = _pick_center_spread_measure(settings, self.measure)
        d = _stats_continuous_d(settings)
        if measure == "mode":
            # A strict majority guarantees that the requested mode exists and is unique.
            mode_value = values[0]
            values[: len(values) // 2 + 1] = [mode_value] * (len(values) // 2 + 1)
        elif measure == "mean" and d is not None and d >= 12.0:
            # Prefer a non-integer mean (extra division step) without huge magnitudes.
            for _ in range(24):
                if abs(_compute_mean(values) - round(_compute_mean(values))) > 1e-9:
                    break
                values[-1] = float(
                    random_int_range(params.value_min, params.value_max)
                )
        elif measure == "median" and d is not None and d >= 14.0 and len(values) % 2 == 0:
            # Even count → average of two middle values (more work than odd-n).
            pass
        elif measure == "median" and d is not None and d >= 14.0 and len(values) % 2 == 1:
            # Force even n at high D for median.
            values.append(float(random_int_range(params.value_min, params.value_max)))
        result = _compute_measure(values, measure)
        self._last_values = values
        self._last_chart = ChartSpec(chart_type="dot_plot", title="Data set")
        include_answer = bool(settings.get("include_answer_key", False))
        prompt = (
            f"\\text{{Find the {_MEASURE_LABELS[measure]} of the data set: }} "
            f"\\{{{_values_latex(values)}\\}}."
        )
        answer = _format_numeric_answer(result, integer_only=params.integer_data_only) if include_answer else None
        return prompt, f"{measure} of data set", answer

    def build_question_metadata(
        self,
        settings: dict,
        *,
        prompt_latex: str,
        prompt_text: str,
        answer: str | None,
    ) -> dict[str, Any]:
        if not self._last_values:
            return {}
        return _data_metadata(self._last_values, self._last_chart)


class MeanFramework(CenterSpreadFramework):
    def __init__(self) -> None:
        super().__init__(measure="mean")


class MedianFramework(CenterSpreadFramework):
    def __init__(self) -> None:
        super().__init__(measure="median")


class ModeFramework(CenterSpreadFramework):
    def __init__(self) -> None:
        super().__init__(measure="mode")


class RangeFramework(CenterSpreadFramework):
    def __init__(self) -> None:
        super().__init__(measure="range")


class StatisticalModelFramework(StatisticsFramework):
    """Predict from a small linear data table with a constant rate of change."""

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        include_answer = bool(settings.get("include_answer_key", False))
        context, x_label, y_label = random.choice(
            [
                ("A plant's height", "Weeks", "Height (cm)"),
                ("A taxi fare", "Miles traveled", "Cost (dollars)"),
                ("A savings account balance", "Weeks", "Balance (dollars)"),
            ]
        )
        slope = random.randint(2, 8)
        intercept = random.randint(4, 20)
        input_values = list(range(1, 5))
        output_values = [slope * x + intercept for x in input_values]
        target_input = 5
        rows = r" \\ ".join(
            f"{x} & {y}" for x, y in zip(input_values, output_values)
        )
        prompt = (
            f"\\text{{{context} follows a linear pattern.}}\\\\"
            f"\\begin{{array}}{{c|c}}{x_label} & {y_label}\\\\\\hline "
            f"{rows}\\end{{array}}\\\\"
            f"\\text{{Use the model to predict the {y_label.lower()} at "
            f"{x_label.lower()} = {target_input}.}}"
        )
        answer = str(slope * target_input + intercept) if include_answer else None
        return prompt, f"linear model prediction at {target_input}", answer


class DotPlotReadFramework(StatisticsFramework):
    """Read counts or measures from a dot plot."""

    def __init__(self) -> None:
        super().__init__(chart_type="dot_plot")
        self._last_values: list[float] = []
        self._last_chart: ChartSpec | None = None

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        params = continuous_statistics_params(settings)
        values = _generate_data_set(settings, params=params)
        self._last_values = values
        include_answer = bool(settings.get("include_answer_key", False))
        slot = form_slot(settings, 4)
        if slot == 1:
            self._last_chart = None
            same = list(values)
            random.shuffle(same)
            other = list(values)
            bump = 2 if (not other or other[0] < 30) else -2
            other[0] = other[0] + bump
            if sorted(other) == sorted(values):
                other[0] = other[0] + 1
            pair = [
                ("same", _values_latex(same)),
                ("other", _values_latex(other)),
            ]
            random.shuffle(pair)
            letters = ["(A)", "(B)"]
            listed = " ".join(f"{letters[i]}\\ {pair[i][1]}" for i in range(2))
            letter = letters[0 if pair[0][0] == "same" else 1]
            prompt = (
                f"\\text{{Which list makes the same dot plot as }} "
                f"\\{{{_values_latex(values)}\\}}\\text{{?}} {listed}"
            )
            return prompt, "match dot plots", letter if include_answer else None
        if slot == 2:
            self._last_chart = None
            prompt = (
                f"\\text{{Create a dot plot for the data set }} "
                f"\\{{{_values_latex(values)}\\}}."
            )
            return (
                prompt,
                "create a dot plot",
                r"\text{(dot plot of the data)}" if include_answer else None,
            )
        mode = _dot_plot_task_mode(settings)
        self._last_chart = ChartSpec(
            chart_type="dot_plot", title="Dot plot", x_label="Value", y_label="Frequency"
        )
        data_line = f"\\text{{Data: }} \\{{{_values_latex(values)}\\}}"

        if mode == "total":
            prompt = (
                f"\\text{{The dot plot shows the data set below. How many dots are there in all?}}\\\\"
                f"{data_line}"
            )
            answer = str(len(values)) if include_answer else None
            return prompt, "total dots", answer

        if mode == "compare":
            uniq = sorted(set(values))
            if len(uniq) < 2:
                uniq = [uniq[0], uniq[0] + 1]
                values.append(float(uniq[1]))
                self._last_values = values
            a, b = random.sample(uniq, 2)
            ca, cb = values.count(a), values.count(b)
            a_t = str(int(a) if a == int(a) else a)
            b_t = str(int(b) if b == int(b) else b)
            prompt = (
                f"\\text{{The dot plot shows the data set below. How many more dots are at }} "
                f"{a_t}\\text{{ than at }} {b_t}\\text{{?}}\\\\"
                f"{data_line}"
            )
            answer = str(abs(ca - cb)) if include_answer else None
            return prompt, f"compare dots {a_t} vs {b_t}", answer

        if mode == "mode":
            counts = Counter(values)
            mode_val = max(counts, key=lambda v: (counts[v], -v))
            # Ensure unique mode.
            if list(counts.values()).count(counts[mode_val]) > 1:
                mode_val = values[0]
                values[: len(values) // 2 + 1] = [mode_val] * (len(values) // 2 + 1)
                self._last_values = values
            mv = str(int(mode_val) if mode_val == int(mode_val) else mode_val)
            prompt = (
                f"\\text{{The dot plot shows the data set below. What value has the most dots?}}\\\\"
                f"{data_line}"
            )
            answer = mv if include_answer else None
            return prompt, "mode from dot plot", answer

        if mode in {"mean", "median"}:
            result = _compute_measure(values, mode)  # type: ignore[arg-type]
            prompt = (
                f"\\text{{The dot plot shows the data set below. What is the {mode}?}}\\\\"
                f"{data_line}"
            )
            answer = (
                _format_numeric_answer(result, integer_only=params.integer_data_only)
                if include_answer
                else None
            )
            return prompt, f"{mode} from dot plot", answer

        # Default: count at a value
        target = random.choice(sorted(set(values)))
        count = values.count(target)
        target_text = str(int(target) if target == int(target) else target)
        prompt = (
            f"\\text{{The dot plot shows the data set below. How many dots are at }} {target_text}\\text{{?}}\\\\"
            f"{data_line}"
        )
        answer = str(count) if include_answer else None
        return prompt, f"dot count at {target_text}", answer

    def build_question_metadata(
        self,
        settings: dict,
        *,
        prompt_latex: str,
        prompt_text: str,
        answer: str | None,
    ) -> dict[str, Any]:
        if not self._last_values:
            return {}
        return _data_metadata(self._last_values, self._last_chart)


class HistogramReadFramework(StatisticsFramework):
    """Read bin counts from a histogram."""

    def __init__(self) -> None:
        super().__init__(chart_type="histogram")
        self._last_values: list[float] = []
        self._last_chart: ChartSpec | None = None

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        params = continuous_statistics_params(settings)
        values = _generate_data_set(settings, params=params)
        if form_slot(settings, 3) == 1:
            self._last_values = values
            self._last_chart = None
            same = list(values)
            random.shuffle(same)
            other = list(values)
            bump = 2 if (not other or other[0] < 30) else -2
            other[0] = other[0] + bump
            if sorted(other) == sorted(values):
                other[0] = other[0] + 1
            pair = [
                ("same", _values_latex(same)),
                ("other", _values_latex(other)),
            ]
            random.shuffle(pair)
            letters = ["(A)", "(B)"]
            listed = " ".join(f"{letters[i]}\\ {pair[i][1]}" for i in range(2))
            letter = letters[0 if pair[0][0] == "same" else 1]
            include_answer = bool(settings.get("include_answer_key", False))
            prompt = (
                f"\\text{{Which list has the same dot plot as a histogram of }} "
                f"\\{{{_values_latex(values)}\\}}\\text{{?}} {listed}"
            )
            return prompt, "match histogram to a dot plot", letter if include_answer else None
        d = _stats_continuous_d(settings)
        span = max(2, params.value_max - params.value_min)
        if d is None:
            bin_width = max(2, span // 4)
        elif d < 6.0:
            bin_width = max(2, span // 3)
        elif d < 14.0:
            bin_width = max(2, span // 5)
        else:
            bin_width = max(2, min(5, span // 6))
        bins = _histogram_bins(values, bin_width)
        populated_bins = [
            bin_range
            for bin_range in bins
            if _count_in_bin(values, bin_range[0], bin_range[1]) > 0
        ]
        if not populated_bins:
            populated_bins = bins
        mode = _histogram_task_mode(settings)
        self._last_values = values
        self._last_chart = ChartSpec(
            chart_type="histogram",
            title="Histogram",
            x_label="Value",
            y_label="Frequency",
            bin_width=float(bin_width),
            bins=bins,
        )
        include_answer = bool(settings.get("include_answer_key", False))
        data_line = f"\\text{{Data: }} \\{{{_values_latex(values)}\\}}"

        if mode == "most":
            best = max(
                populated_bins,
                key=lambda br: _count_in_bin(values, br[0], br[1]),
            )
            low, high = int(best[0]), int(best[1])
            prompt = (
                f"\\text{{Which interval contains the most values?}}\\\\"
                f"{data_line}"
            )
            answer = f"[{low}, {high})" if include_answer else None
            return prompt, "histogram modal bin", answer

        if mode == "compare" and len(populated_bins) >= 2:
            b1, b2 = random.sample(populated_bins, 2)
            c1 = _count_in_bin(values, b1[0], b1[1])
            c2 = _count_in_bin(values, b2[0], b2[1])
            l1, h1 = int(b1[0]), int(b1[1])
            l2, h2 = int(b2[0]), int(b2[1])
            prompt = (
                f"\\text{{How many more values fall in }} [{l1},\\ {h1})\\text{{ than in }} "
                f"[{l2},\\ {h2})\\text{{?}}\\\\"
                f"{data_line}"
            )
            answer = str(abs(c1 - c2)) if include_answer else None
            return prompt, "histogram bin compare", answer

        if mode == "span_total" and len(bins) >= 2:
            i = random.randint(0, max(0, len(bins) - 2))
            j = random.randint(i, len(bins) - 1)
            low, high = int(bins[i][0]), int(bins[j][1])
            count = _count_in_bin(values, low, high)
            prompt = (
                f"\\text{{How many values fall in the combined interval }} [{low},\\ {high})\\text{{?}}\\\\"
                f"{data_line}"
            )
            answer = str(count) if include_answer else None
            return prompt, f"histogram span [{low}, {high})", answer

        target = random.choice(populated_bins)
        count = _count_in_bin(values, target[0], target[1])
        low = int(target[0])
        high = int(target[1])
        prompt = (
            f"\\text{{How many values fall in the interval }} [{low},\\ {high})\\text{{?}}\\\\"
            f"{data_line}"
        )
        answer = str(count) if include_answer else None
        return prompt, f"histogram bin [{low}, {high})", answer

    def build_question_metadata(
        self,
        settings: dict,
        *,
        prompt_latex: str,
        prompt_text: str,
        answer: str | None,
    ) -> dict[str, Any]:
        if not self._last_values:
            return {}
        return _data_metadata(self._last_values, self._last_chart)


class BoxPlotBasicsFramework(StatisticsFramework):
    """Find median, IQR, or range from a box plot summary."""

    def __init__(self) -> None:
        super().__init__(chart_type="box_plot")
        self._last_values: list[float] = []
        self._last_chart: ChartSpec | None = None

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        params = continuous_statistics_params(settings)
        values = _generate_data_set(settings, params=params)
        # Ensure enough points for a stable five-number summary at higher D.
        d = _stats_continuous_d(settings)
        if d is not None and d >= 10.0 and len(values) < 8:
            while len(values) < 8:
                values.append(float(random_int_range(params.value_min, params.value_max)))
        summary = _five_number_summary(values)
        slot = form_slot(settings, 5)
        # Slots 1 and 2 are the forms a short seeded set should show:
        # read the maximum, and create the plot from the data table.
        if slot == 1:
            question = "max"
        elif slot == 2:
            question = "draw"
        else:
            question = _box_plot_task_mode(settings)
        self._last_values = values
        # A "create the box plot" item gives the table, not a finished plot.
        self._last_chart = None if question == "draw" else ChartSpec(
            chart_type="box_plot",
            title="Box plot",
            x_label="Value",
            five_number_summary=summary,
        )
        include_answer = bool(settings.get("include_answer_key", False))
        if question == "draw":
            listed = _values_latex(values)
            answer = (
                f"{_format_numeric_answer(summary['min'], integer_only=True)}, "
                f"{_format_numeric_answer(summary['q1'], integer_only=True)}, "
                f"{_format_numeric_answer(summary['median'], integer_only=True)}, "
                f"{_format_numeric_answer(summary['q3'], integer_only=True)}, "
                f"{_format_numeric_answer(summary['max'], integer_only=True)}"
            ) if include_answer else None
            prompt = (
                f"\\text{{Create a box plot for the data set }} \\{{{listed}\\}}. "
                f"\\text{{Give the five-number summary (min, Q1, median, Q3, max).}}"
            )
            return prompt, "create a box plot", answer
        if question == "max":
            result = summary["max"]
            label = "maximum"
        elif question == "median":
            result = summary["median"]
            label = "median"
        elif question == "iqr":
            result = summary["q3"] - summary["q1"]
            label = "interquartile range"
        elif question == "q1":
            result = summary["q1"]
            label = "first quartile (Q1)"
        elif question == "q3":
            result = summary["q3"]
            label = "third quartile (Q3)"
        else:
            result = summary["max"] - summary["min"]
            label = "range"
        prompt = f"\\text{{From the box plot, find the {label}.}}"
        answer = _format_numeric_answer(result, integer_only=params.integer_data_only) if include_answer else None
        return prompt, f"box plot {label}", answer

    def build_question_metadata(
        self,
        settings: dict,
        *,
        prompt_latex: str,
        prompt_text: str,
        answer: str | None,
    ) -> dict[str, Any]:
        if not self._last_values:
            return {}
        return _data_metadata(self._last_values, self._last_chart)


class SingleEventProbabilityFramework(StatisticsFramework):
    """Probability of a single event from a finite sample space."""

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        include_answer = bool(settings.get("include_answer_key", False))
        scenario = random.choice(["marbles", "spinner", "dice"])
        if scenario == "marbles":
            red = random.randint(2, 8)
            blue = random.randint(2, 8)
            total = red + blue
            color = random.choice(["red", "blue"])
            favorable = red if color == "red" else blue
            prompt = (
                f"\\text{{A bag has {red} red marbles and {blue} blue marbles. "
                f"What is the probability of drawing a {color} marble?}}"
            )
            text = f"P({color} marble)"
        elif scenario == "spinner":
            sections = random.randint(4, 8)
            target = random.randint(1, sections)
            prompt = (
                f"\\text{{A spinner has {sections} equal sections numbered 1 through {sections}. "
                f"What is the probability of landing on {target}?}}"
            )
            favorable = 1
            total = sections
            text = f"P({target})"
        else:
            total = 6
            target = random.randint(1, 6)
            prompt = (
                f"\\text{{A fair die is rolled. What is the probability of rolling a {target}?}}"
            )
            favorable = 1
            text = f"P({target})"
        probability = Fraction(favorable, total)
        answer = _format_probability(probability, settings) if include_answer else None
        return prompt, text, answer


_CARD_RANKS: tuple[tuple[str, str], ...] = (
    ("an ace", "aces"),
    ("a king", "kings"),
    ("a queen", "queens"),
    ("a jack", "jacks"),
)

_CARD_SUITS: tuple[tuple[str, str], ...] = (
    ("a heart", "hearts"),
    ("a diamond", "diamonds"),
    ("a club", "clubs"),
    ("a spade", "spades"),
)

_DEFECTIVE_RATE_POOL: tuple[Fraction, ...] = (
    Fraction(1, 25),
    Fraction(1, 20),
    Fraction(1, 15),
    Fraction(1, 12),
    Fraction(1, 10),
    Fraction(1, 8),
    Fraction(1, 6),
    Fraction(1, 5),
    Fraction(2, 25),
    Fraction(2, 15),
    Fraction(3, 20),
    Fraction(1, 4),
)


def _compound_probability_mode(settings: dict) -> str:
    """Partition sibling topics: symbolic probability notation vs narrative word problems."""
    explicit = str(settings.get("probability_mode") or "").strip().lower()
    if explicit in ("symbolic", "word_problems"):
        return explicit
    topic_id = str(settings.get("_topic_id") or "").lower()
    if "word_problem" in topic_id:
        return "word_problems"
    return "symbolic"


def _proper_fraction_pool(denom_min: int, denom_max: int) -> list[Fraction]:
    """Return sorted reduced proper fractions n/d with denom_min <= d <= denom_max."""
    return [
        Fraction(n, d)
        for d in range(denom_min, denom_max + 1)
        for n in range(1, d)
        if math.gcd(n, d) == 1
    ]


def _sample_proper_fraction(
    denom_min: int,
    denom_max: int,
    *,
    rng: random.Random | None = None,
) -> Fraction:
    """Sample a reduced proper fraction n/d with denom_min <= d <= denom_max."""
    chooser = rng if rng is not None else random
    return chooser.choice(_proper_fraction_pool(denom_min, denom_max))


def _indef_article_num(n: int) -> str:
    """Return 'an' for numbers pronounced with an initial vowel sound (8, 11, 18, 80-89)."""
    return "an" if n in (8, 11, 18) or 80 <= n <= 89 else "a"


def _material_denom_bounds(material_d: float, *, floor_min: int = 2, cap_max: int = 10) -> tuple[int, int]:
    """Map continuous material_d to a smooth, non-absurd proper-fraction denominator range."""
    m = max(0.0, float(material_d))
    lo = min(cap_max - 2, max(floor_min, int(floor_min + m / 3.5)))
    hi = min(cap_max, max(lo + 2, int(floor_min + 3 + m * 0.85)))
    return lo, hi


def _material_container_bounds(material_d: float, *, floor_min: int = 2, cap_max: int = 9) -> tuple[int, int]:
    """Map continuous material_d to realistic per-color container item counts."""
    m = max(0.0, float(material_d))
    lo = min(cap_max - 2, max(floor_min, int(floor_min + m / 3.5)))
    hi = min(cap_max, max(lo + 2, int(floor_min + 3 + m * 0.55)))
    return lo, hi


def _build_symbolic_forms() -> tuple[Any, ...]:
    from .form_selector import FormSpec

    return (
        FormSpec("sym_indep_product", d_cost=1.5, d_spread=4.5, d_min=0.0, d_max=10.0, tags=frozenset({"independent", "direct_product"})),
        FormSpec("sym_dep_product", d_cost=4.5, d_spread=5.0, d_min=0.0, d_max=13.0, tags=frozenset({"dependent", "direct_product"})),
        FormSpec("sym_indep_single_complement", d_cost=6.0, d_spread=5.0, d_min=1.0, d_max=15.0, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"independent", "complement"})),
        FormSpec("sym_indep_find_missing", d_cost=9.5, d_spread=5.5, d_min=4.0, d_max=18.0, tags=frozenset({"independent", "inverse"})),
        FormSpec("sym_dep_find_conditional", d_cost=10.5, d_spread=5.5, d_min=4.0, d_max=19.0, tags=frozenset({"dependent", "inverse"})),
        FormSpec("sym_indep_neither", d_cost=11.0, d_spread=5.5, d_min=5.0, d_max=20.0, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"independent", "double_complement"})),
        FormSpec("sym_three_indep_product", d_cost=13.5, d_spread=5.5, d_min=7.0, d_max=22.0, tags=frozenset({"independent", "three_stage"})),
        FormSpec("sym_dep_chain_three", d_cost=14.5, d_spread=5.5, d_min=8.0, d_max=23.0, tags=frozenset({"dependent", "three_stage"})),
        FormSpec("sym_indep_reverse_complement", d_cost=15.5, d_spread=5.5, d_min=9.0, d_max=24.0, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"independent", "inverse", "complement"})),
        FormSpec("sym_dep_complement_conditional", d_cost=16.5, d_spread=5.5, d_min=10.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"dependent", "inverse", "complement"})),
        FormSpec("sym_indep_at_least_one_three", d_cost=19.0, d_spread=5.5, d_min=12.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"independent", "three_stage", "at_least_one"})),
        FormSpec("sym_indep_reverse_union", d_cost=20.0, d_spread=5.5, d_min=13.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"addition_rule"}), tags=frozenset({"independent", "inverse", "union"})),
        FormSpec("sym_three_indep_reverse", d_cost=20.5, d_spread=5.5, d_min=13.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"independent", "three_stage", "inverse"})),
        FormSpec("sym_total_probability", d_cost=23.0, d_spread=5.5, d_min=16.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"total_probability"}), tags=frozenset({"dependent", "total_probability"})),
        FormSpec("sym_indep_reverse_at_least_one", d_cost=23.5, d_spread=5.5, d_min=16.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"independent", "three_stage", "inverse", "at_least_one"})),
        FormSpec("sym_indep_reverse_exactly_one", d_cost=24.0, d_spread=5.5, d_min=17.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"independent", "inverse", "exactly_one"})),
        FormSpec("sym_dep_chain_three_reverse", d_cost=24.5, d_spread=5.5, d_min=17.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"dependent", "three_stage", "inverse"})),
        FormSpec("sym_bayes_posterior", d_cost=22.0, d_spread=5.5, d_min=14.0, d_max=None, skill_relation="external_overlap", required_skills=frozenset({"bayes_theorem"}), tags=frozenset({"dependent", "bayes"})),
    )


def _build_word_problem_forms() -> tuple[Any, ...]:
    from .form_selector import FormSpec

    return (
        FormSpec("wp_coin_die", d_cost=1.5, d_spread=4.5, d_min=0.0, d_max=9.0, tags=frozenset({"independent", "fair_device"})),
        FormSpec("wp_spinner_coin", d_cost=2.0, d_spread=4.5, d_min=0.0, d_max=9.0, tags=frozenset({"independent", "fair_device"})),
        FormSpec("wp_container_replace", d_cost=4.0, d_spread=5.0, d_min=0.0, d_max=13.0, tags=frozenset({"independent", "with_replacement"})),
        FormSpec("wp_two_dice", d_cost=5.5, d_spread=5.0, d_min=1.0, d_max=14.0, tags=frozenset({"independent", "fair_device"})),
        FormSpec("wp_binary_trials_two", d_cost=6.5, d_spread=5.0, d_min=2.0, d_max=15.0, tags=frozenset({"independent", "bernoulli"})),
        FormSpec("wp_container_two_no_replace", d_cost=10.0, d_spread=5.5, d_min=4.0, d_max=18.0, tags=frozenset({"dependent", "without_replacement"})),
        FormSpec("wp_quality_batch_two_no_replace", d_cost=10.5, d_spread=5.5, d_min=4.0, d_max=18.0, tags=frozenset({"dependent", "without_replacement"})),
        FormSpec("wp_cards_two_no_replace", d_cost=11.0, d_spread=5.5, d_min=5.0, d_max=19.0, tags=frozenset({"dependent", "cards"})),
        FormSpec("wp_at_least_one_independent", d_cost=13.5, d_spread=6.0, d_min=6.0, d_max=23.0, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"independent", "at_least_one"})),
        FormSpec("wp_binary_trials_three_mixed", d_cost=15.0, d_spread=5.5, d_min=8.0, d_max=23.0, tags=frozenset({"independent", "three_stage", "bernoulli"})),
        FormSpec("wp_container_three_ordered_no_replace", d_cost=15.5, d_spread=5.5, d_min=9.0, d_max=24.0, tags=frozenset({"dependent", "three_stage", "without_replacement"})),
        FormSpec("wp_indep_plus_two_dep", d_cost=16.5, d_spread=5.5, d_min=10.0, d_max=24.0, tags=frozenset({"independent", "dependent", "three_stage"})),
        FormSpec("wp_cards_three_no_replace", d_cost=19.5, d_spread=5.5, d_min=13.0, d_max=None, tags=frozenset({"dependent", "three_stage", "cards"})),
        FormSpec("wp_at_least_one_no_replace", d_cost=20.0, d_spread=5.5, d_min=13.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"complement_rule"}), tags=frozenset({"dependent", "three_stage", "at_least_one"})),
        FormSpec("wp_same_color_no_replace", d_cost=21.5, d_spread=5.5, d_min=14.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"addition_rule"}), tags=frozenset({"dependent", "multi_branch"})),
        FormSpec("wp_exactly_one_three_no_replace", d_cost=23.0, d_spread=5.5, d_min=16.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"addition_rule"}), tags=frozenset({"dependent", "three_stage", "exactly_one"})),
        FormSpec("wp_container_four_no_replace", d_cost=23.5, d_spread=5.5, d_min=17.0, d_max=None, tags=frozenset({"dependent", "four_stage", "without_replacement"})),
        FormSpec("wp_total_prob_narrative", d_cost=24.0, d_spread=5.5, d_min=17.0, d_max=None, skill_relation="recent_coreq", required_skills=frozenset({"total_probability"}), tags=frozenset({"dependent", "total_probability"})),
        FormSpec("wp_bayes_factory", d_cost=22.0, d_spread=5.5, d_min=14.0, d_max=None, skill_relation="external_overlap", required_skills=frozenset({"bayes_theorem"}), tags=frozenset({"dependent", "bayes"})),
    )


_SYMBOLIC_COMPOUND_FORMS = _build_symbolic_forms()
_WORD_PROBLEM_COMPOUND_FORMS = _build_word_problem_forms()
_COMPOUND_RECENT_COREQS: tuple[str, ...] = (
    "complement_rule",
    "addition_rule",
    "total_probability",
)


class CompoundIndependentProbabilityFramework(StatisticsFramework):
    """Probability of compound independent or dependent events.

    Uses smooth overlapping soft-D ``FormSpec`` curves (``form_selector.py``),
    a constrained 3-axis difficulty split (``core`` / ``material`` /
    ``composition``), curriculum-relative skill gating (with opt-in external
    overlaps such as ``bayes_theorem``), and decoupled context skins
    (``word_problems/contexts.py``) so sibling topics stay disjoint and every
    difficulty level produces genuinely varied textbook problems.
    """

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(
        self,
        settings: dict,
        *,
        prompt_latex: str,
        prompt_text: str,
        answer: str | None,
    ) -> dict[str, Any]:
        meta = settings.pop("_last_item_meta", None)
        return dict(meta) if isinstance(meta, dict) else {}

    def _build_symbolic_form(
        self,
        form_id: str,
        *,
        material_d: float,
        rng: random.Random,
    ) -> tuple[str, str, Fraction]:
        lo, hi = _material_denom_bounds(material_d, floor_min=2, cap_max=10)
        mid_lo = max(3, lo)
        mid_hi = max(mid_lo + 2, min(10, hi))

        if form_id == "sym_indep_product":
            p_a = _sample_proper_fraction(2, min(6, hi), rng=rng)
            p_b = _sample_proper_fraction(2, min(6, hi), rng=rng)
            prompt = (
                f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(B) = {frac_latex(p_b)}"
                f"\\text{{, find }} P(A \\text{{ and }} B)."
            )
            return prompt, f"P(A and B) independent; P(A)={p_a}, P(B)={p_b}", p_a * p_b

        if form_id == "sym_dep_product":
            p_a = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            p_ba = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            prompt = (
                f"\\text{{Given }} P(A) = {frac_latex(p_a)} \\text{{ and }} "
                f"P(B \\mid A) = {frac_latex(p_ba)}\\text{{, find }} P(A \\text{{ and }} B)."
            )
            return prompt, f"P(A and B) dependent; P(A)={p_a}, P(B|A)={p_ba}", p_a * p_ba

        if form_id == "sym_indep_single_complement":
            p_a = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            p_b = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            if rng.choice([True, False]):
                prompt = (
                    f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(B) = {frac_latex(p_b)}"
                    f"\\text{{, find }} P(A \\text{{ and not }} B)."
                )
                return prompt, f"P(A and not B) independent; P(A)={p_a}, P(B)={p_b}", p_a * (Fraction(1, 1) - p_b)
            prompt = (
                f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(B) = {frac_latex(p_b)}"
                f"\\text{{, find }} P(\\text{{not }} A \\text{{ and }} B)."
            )
            return prompt, f"P(not A and B) independent; P(A)={p_a}, P(B)={p_b}", (Fraction(1, 1) - p_a) * p_b

        if form_id == "sym_indep_find_missing":
            p_a = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            p_b = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            p_ab = p_a * p_b
            prompt = (
                f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(A \\text{{ and }} B) = {frac_latex(p_ab)}"
                f"\\text{{, find }} P(B)."
            )
            return prompt, f"Find P(B) independent; P(A)={p_a}, P(A and B)={p_ab}", p_b

        if form_id == "sym_dep_find_conditional":
            p_first = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            p_cond = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            p_ab = p_first * p_cond
            if rng.choice([True, False]):
                prompt = (
                    f"\\text{{Given }} P(A) = {frac_latex(p_first)} \\text{{ and }} "
                    f"P(A \\text{{ and }} B) = {frac_latex(p_ab)}\\text{{, find }} P(B \\mid A)."
                )
                return prompt, f"Find P(B|A); P(A)={p_first}, P(A and B)={p_ab}", p_cond
            prompt = (
                f"\\text{{Given }} P(B) = {frac_latex(p_first)} \\text{{ and }} "
                f"P(A \\text{{ and }} B) = {frac_latex(p_ab)}\\text{{, find }} P(A \\mid B)."
            )
            return prompt, f"Find P(A|B); P(B)={p_first}, P(A and B)={p_ab}", p_cond

        if form_id == "sym_indep_neither":
            p_a = _sample_proper_fraction(max(3, lo), max(6, mid_hi), rng=rng)
            p_b = _sample_proper_fraction(max(3, lo), max(6, mid_hi), rng=rng)
            prompt = (
                f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(B) = {frac_latex(p_b)}"
                f"\\text{{, find }} P(\\text{{not }} A \\text{{ and not }} B)."
            )
            return (
                prompt,
                f"P(not A and not B) independent; P(A)={p_a}, P(B)={p_b}",
                (Fraction(1, 1) - p_a) * (Fraction(1, 1) - p_b),
            )

        if form_id == "sym_three_indep_product":
            p_a = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_b = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_c = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            if rng.choice([True, False]):
                prompt = (
                    f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and }} "
                    f"P(C) = {frac_latex(p_c)}\\text{{, find }} P(A \\text{{ and }} B \\text{{ and }} C)."
                )
                return prompt, f"P(A and B and C) independent; P(A)={p_a}, P(B)={p_b}, P(C)={p_c}", p_a * p_b * p_c
            prompt = (
                f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and }} "
                f"P(C) = {frac_latex(p_c)}\\text{{, find }} P(A \\text{{ and }} B \\text{{ and not }} C)."
            )
            return (
                prompt,
                f"P(A and B and not C) independent; P(A)={p_a}, P(B)={p_b}, P(C)={p_c}",
                p_a * p_b * (Fraction(1, 1) - p_c),
            )

        if form_id == "sym_dep_chain_three":
            p_a = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_ba = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_cab = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            prompt = (
                f"\\text{{Given }} P(A) = {frac_latex(p_a)}\\text{{, }} "
                f"P(B \\mid A) = {frac_latex(p_ba)}\\text{{, and }} "
                f"P(C \\mid A \\text{{ and }} B) = {frac_latex(p_cab)}"
                f"\\text{{, find }} P(A \\text{{ and }} B \\text{{ and }} C)."
            )
            return prompt, f"P(A and B and C) chain rule; P(A)={p_a}, P(B|A)={p_ba}, P(C|A and B)={p_cab}", p_a * p_ba * p_cab

        if form_id == "sym_indep_reverse_complement":
            p_a = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            p_b = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            if rng.choice([True, False]):
                p_na_b = (Fraction(1, 1) - p_a) * p_b
                prompt = (
                    f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)} \\text{{ and }} "
                    f"P(\\text{{not }} A \\text{{ and }} B) = {frac_latex(p_na_b)}"
                    f"\\text{{, find }} P(B)."
                )
                return prompt, f"Find P(B) from P(not A and B); P(A)={p_a}, P(not A and B)={p_na_b}", p_b
            p_a_nb = p_a * (Fraction(1, 1) - p_b)
            prompt = (
                f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)} \\text{{ and }} "
                f"P(A \\text{{ and not }} B) = {frac_latex(p_a_nb)}"
                f"\\text{{, find }} P(B)."
            )
            return prompt, f"Find P(B) from P(A and not B); P(A)={p_a}, P(A and not B)={p_a_nb}", p_b

        if form_id == "sym_dep_complement_conditional":
            p_a = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            p_ba = _sample_proper_fraction(mid_lo, mid_hi, rng=rng)
            p_a_nb = p_a * (Fraction(1, 1) - p_ba)
            prompt = (
                f"\\text{{Given }} P(A) = {frac_latex(p_a)} \\text{{ and }} "
                f"P(A \\text{{ and not }} B) = {frac_latex(p_a_nb)}"
                f"\\text{{, find }} P(B \\mid A)."
            )
            return prompt, f"Find P(B|A) from P(A and not B); P(A)={p_a}, P(A and not B)={p_a_nb}", p_ba

        if form_id == "sym_indep_at_least_one_three":
            p_a = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_b = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_c = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            prompt = (
                f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and }} "
                f"P(C) = {frac_latex(p_c)}\\text{{, find the probability that at least one of }} "
                f"A\\text{{, }} B\\text{{, or }} C \\text{{ occurs.}}"
            )
            prob = Fraction(1, 1) - (Fraction(1, 1) - p_a) * (Fraction(1, 1) - p_b) * (Fraction(1, 1) - p_c)
            return prompt, f"P(at least one of A, B, C) independent; P(A)={p_a}, P(B)={p_b}, P(C)={p_c}", prob

        if form_id == "sym_indep_reverse_union":
            p_a = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_b = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_union = p_a + p_b - p_a * p_b
            prompt = (
                f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)} \\text{{ and }} "
                f"P(A \\text{{ or }} B) = {frac_latex(p_union)}"
                f"\\text{{, find }} P(B)."
            )
            return prompt, f"Find P(B) from independent union; P(A)={p_a}, P(A or B)={p_union}", p_b

        if form_id == "sym_three_indep_reverse":
            p_a = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_b = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            p_c = _sample_proper_fraction(mid_lo, min(9, mid_hi), rng=rng)
            if rng.choice([True, False]):
                p_ab_nc = p_a * p_b * (Fraction(1, 1) - p_c)
                prompt = (
                    f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and }} "
                    f"P(A \\text{{ and }} B \\text{{ and not }} C) = {frac_latex(p_ab_nc)}"
                    f"\\text{{, find }} P(C)."
                )
                return prompt, f"Find P(C) from P(A and B and not C); P(A)={p_a}, P(B)={p_b}, P(A and B and not C)={p_ab_nc}", p_c
            p_a_nb_c = p_a * (Fraction(1, 1) - p_b) * p_c
            prompt = (
                f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)}\\text{{, }} P(C) = {frac_latex(p_c)}\\text{{, and }} "
                f"P(A \\text{{ and not }} B \\text{{ and }} C) = {frac_latex(p_a_nb_c)}"
                f"\\text{{, find }} P(B)."
            )
            return prompt, f"Find P(B) from P(A and not B and C); P(A)={p_a}, P(C)={p_c}, P(A and not B and C)={p_a_nb_c}", p_b

        if form_id == "sym_total_probability":
            p_a = _sample_proper_fraction(3, min(8, mid_hi), rng=rng)
            p_ba, p_bna = rng.sample(_proper_fraction_pool(3, min(8, mid_hi)), 2)
            p_b = p_a * p_ba + (Fraction(1, 1) - p_a) * p_bna
            if rng.choice([True, False]):
                prompt = (
                    f"\\text{{Given }} P(A) = {frac_latex(p_a)}\\text{{, }} "
                    f"P(B \\mid A) = {frac_latex(p_ba)}\\text{{, and }} "
                    f"P(B \\mid \\text{{not }} A) = {frac_latex(p_bna)}\\text{{, find }} P(B)."
                )
                return prompt, f"Total probability P(B); P(A)={p_a}, P(B|A)={p_ba}, P(B|not A)={p_bna}", p_b
            prompt = (
                f"\\text{{Given }} P(A) = {frac_latex(p_a)}\\text{{, }} "
                f"P(B \\mid A) = {frac_latex(p_ba)}\\text{{, and }} "
                f"P(B) = {frac_latex(p_b)}\\text{{, find }} P(B \\mid \\text{{not }} A)."
            )
            return prompt, f"Reverse total probability P(B|not A); P(A)={p_a}, P(B|A)={p_ba}, P(B)={p_b}", p_bna

        if form_id == "sym_indep_reverse_at_least_one":
            p_a = _sample_proper_fraction(2, 6, rng=rng)
            p_b = _sample_proper_fraction(2, 6, rng=rng)
            p_c = _sample_proper_fraction(2, 6, rng=rng)
            p_at_least = Fraction(1, 1) - (Fraction(1, 1) - p_a) * (Fraction(1, 1) - p_b) * (Fraction(1, 1) - p_c)
            prompt = (
                f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and the probability that "
                f"at least one of }} A\\text{{, }} B\\text{{, or }} C \\text{{ occurs is }} {frac_latex(p_at_least)}"
                f"\\text{{, find }} P(C)."
            )
            return prompt, f"Find P(C) from P(at least one of A, B, C)={p_at_least}; P(A)={p_a}, P(B)={p_b}", p_c

        if form_id == "sym_indep_reverse_exactly_one":
            # Denom >= 3 guarantees P(A) != 1/2 so 1 - 2*P(A) != 0
            p_a = _sample_proper_fraction(3, min(9, mid_hi), rng=rng)
            p_b = _sample_proper_fraction(3, min(9, mid_hi), rng=rng)
            p_exact1 = p_a * (Fraction(1, 1) - p_b) + (Fraction(1, 1) - p_a) * p_b
            prompt = (
                f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)} \\text{{ and the probability that exactly one of }} "
                f"A \\text{{ or }} B \\text{{ occurs is }} {frac_latex(p_exact1)}"
                f"\\text{{, find }} P(B)."
            )
            return prompt, f"Find P(B) from P(exactly one of A or B)={p_exact1}; P(A)={p_a}", p_b

        if form_id == "sym_bayes_posterior":
            p_a = _sample_proper_fraction(3, 7, rng=rng)
            p_ba, p_bna = rng.sample(_proper_fraction_pool(3, 7), 2)
            p_b = p_a * p_ba + (Fraction(1, 1) - p_a) * p_bna
            prob = (p_a * p_ba) / p_b
            prompt = (
                f"\\text{{Given }} P(A) = {frac_latex(p_a)}\\text{{, }} "
                f"P(B \\mid A) = {frac_latex(p_ba)}\\text{{, and }} "
                f"P(B \\mid \\text{{not }} A) = {frac_latex(p_bna)}\\text{{, find }} P(A \\mid B)."
            )
            return prompt, f"Bayes posterior P(A|B); P(A)={p_a}, P(B|A)={p_ba}, P(B|not A)={p_bna}", prob

        # sym_dep_chain_three_reverse
        p_a = _sample_proper_fraction(2, 7, rng=rng)
        p_nba = _sample_proper_fraction(2, 7, rng=rng)
        p_ba = Fraction(1, 1) - p_nba
        p_cab = _sample_proper_fraction(2, 7, rng=rng)
        p_ab_nc = p_a * p_ba * (Fraction(1, 1) - p_cab)
        prompt = (
            f"\\text{{Given }} P(A) = {frac_latex(p_a)}\\text{{, }} "
            f"P(\\text{{not }} B \\mid A) = {frac_latex(p_nba)}\\text{{, and }} "
            f"P(A \\text{{ and }} B \\text{{ and not }} C) = {frac_latex(p_ab_nc)}"
            f"\\text{{, find }} P(C \\mid A \\text{{ and }} B)."
        )
        return (
            prompt,
            f"Find P(C|A and B) from P(not B|A) and P(A and B and not C)={p_ab_nc}; P(A)={p_a}, P(not B|A)={p_nba}",
            p_cab,
        )

    def _build_word_problem_form(
        self,
        form_id: str,
        *,
        d: float,
        material_d: float,
        rng: random.Random,
        settings: dict,
    ) -> tuple[str, str, Fraction, str]:
        from ..word_problems.contexts import (
            BINARY_TRIAL_CONTEXTS,
            CONTAINER_DRAW_CONTEXTS,
            QUALITY_BATCH_CONTEXTS,
            pick_context,
        )

        c_lo, c_hi = _material_container_bounds(material_d, floor_min=2, cap_max=8)
        f_lo, f_hi = _material_denom_bounds(material_d, floor_min=3, cap_max=8)

        if form_id == "wp_coin_die":
            side = rng.choice(["heads", "tails"])
            die_event, die_prob = rng.choice([
                ("rolling an even number", Fraction(1, 2)),
                ("rolling an odd number", Fraction(1, 2)),
                ("rolling a number greater than 4", Fraction(2, 6)),
                ("rolling a number less than 3", Fraction(2, 6)),
                ("rolling a 6", Fraction(1, 6)),
                ("rolling a number greater than 2", Fraction(4, 6)),
            ])
            prompt = (
                f"\\text{{A fair coin is flipped and a fair six-sided die is rolled. "
                f"What is the probability of getting {side} and {die_event}?}}"
            )
            return prompt, f"P({side} and {die_event})", Fraction(1, 2) * die_prob, "coin_and_die"

        if form_id == "wp_spinner_coin":
            sections = rng.choice([4, 5, 6, 8, 10])
            target = rng.randint(1, sections)
            side = rng.choice(["heads", "tails"])
            art = _indef_article_num(target)
            prompt = (
                f"\\text{{A fair coin is flipped and a spinner with {sections} equal sections "
                f"(numbered 1 to {sections}) is spun. "
                f"What is the probability of getting {side} and spinning {art} {target}?}}"
            )
            return prompt, f"P({side} and {target})", Fraction(1, 2) * Fraction(1, sections), "coin_and_spinner"

        if form_id == "wp_container_replace":
            ctx = pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container")
            n_colors = 3 if (material_d >= 1.5 or d >= 4.0) else 2
            cols = rng.sample(ctx.categories, n_colors)
            counts = {col: rng.randint(c_lo, min(6, c_hi)) for col in cols}
            total = sum(counts.values())
            c1 = rng.choice(cols)
            c2 = rng.choice(cols)
            ask = (
                f"{ctx.verb_draw_ing} {c1} both times"
                if c1 == c2
                else f"{ctx.verb_draw_ing} {c1} first and {c2} second"
            )
            if n_colors == 2:
                desc = f"{counts[cols[0]]} {cols[0]} and {counts[cols[1]]} {cols[1]} {ctx.item_plural}"
            else:
                desc = f"{counts[cols[0]]} {cols[0]}, {counts[cols[1]]} {cols[1]}, and {counts[cols[2]]} {cols[2]} {ctx.item_plural}"
            prompt = (
                f"\\text{{{ctx.container_article} has {desc}. "
                f"You draw one {ctx.item_singular}, replace it, then draw again. "
                f"What is the probability of {ask}?}}"
            )
            prob = Fraction(counts[c1], total) * Fraction(counts[c2], total)
            return prompt, f"P({c1} then {c2}, with replacement)", prob, ctx.context_id

        if form_id == "wp_two_dice":
            ev1, p1 = rng.choice([
                ("an even number", Fraction(1, 2)),
                ("an odd number", Fraction(1, 2)),
                ("a number greater than 4", Fraction(1, 3)),
                ("a 5 or 6", Fraction(1, 3)),
                ("a number less than 5", Fraction(2, 3)),
                ("a multiple of 3", Fraction(1, 3)),
            ])
            ev2, p2 = rng.choice([
                ("an odd number", Fraction(1, 2)),
                ("an even number", Fraction(1, 2)),
                ("a 3", Fraction(1, 6)),
                ("a number greater than 2", Fraction(2, 3)),
                ("a 1 or 2", Fraction(1, 3)),
                ("a number at most 4", Fraction(2, 3)),
            ])
            prompt = (
                f"\\text{{Two fair six-sided dice are rolled. "
                f"What is the probability of rolling {ev1} on the first die and {ev2} on the second die?}}"
            )
            return prompt, f"P({ev1} and {ev2})", p1 * p2, "two_dice"

        if form_id == "wp_binary_trials_two":
            ctx = pick_context(BINARY_TRIAL_CONTEXTS, rng, settings=settings, pool_key="binary_trial")
            p_hit = _sample_proper_fraction(f_lo, f_hi, rng=rng)
            q_miss = Fraction(1, 1) - p_hit
            ask_text, prob = rng.choice([
                (ctx.ok_both, p_hit * p_hit),
                (ctx.ok_then_fail, p_hit * q_miss),
                (ctx.fail_then_ok, q_miss * p_hit),
                (ctx.fail_both, q_miss * q_miss),
            ])
            prompt = (
                f"\\text{{{ctx.actor_intro} {ctx.success_verb_3sg} independently with probability }} "
                f"{frac_latex(p_hit)}\\text{{. If {ctx.actor_pronoun} {ctx.action_take} 2 {ctx.trial_plural}, "
                f"what is the probability that {ctx.actor_pronoun} {ask_text}?}}"
            )
            return prompt, f"P(2 {ctx.trial_plural}: {ask_text}, p={p_hit})", prob, ctx.context_id

        if form_id == "wp_container_two_no_replace":
            ctx = pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container")
            cols = rng.sample(ctx.categories, 3)
            counts = {col: rng.randint(max(3, c_lo), max(5, c_hi)) for col in cols}
            total = sum(counts.values())
            c1 = rng.choice(cols)
            c2 = rng.choice(cols)
            n1 = counts[c1]
            n2 = counts[c2] - (1 if c1 == c2 else 0)
            ask = (
                f"{ctx.verb_draw_ing} {c1} both times"
                if c1 == c2
                else f"{ctx.verb_draw_ing} {c1} first and {c2} second"
            )
            prompt = (
                f"\\text{{{ctx.container_article} has {counts[cols[0]]} {cols[0]}, {counts[cols[1]]} {cols[1]}, "
                f"and {counts[cols[2]]} {cols[2]} {ctx.item_plural}. "
                f"Two {ctx.item_plural} are {ctx.verb_draw} one at a time without replacement. "
                f"What is the probability of {ask}?}}"
            )
            prob = Fraction(n1, total) * Fraction(n2, total - 1)
            return prompt, f"P({c1} then {c2}, no replacement)", prob, ctx.context_id

        if form_id == "wp_quality_batch_two_no_replace":
            ctx = pick_context(QUALITY_BATCH_CONTEXTS, rng, settings=settings, pool_key="quality_batch")
            good = rng.randint(max(4, c_lo + 1), max(6, c_hi + 1))
            bad = rng.randint(max(2, c_lo), max(4, c_hi - 1))
            total = good + bad
            case = rng.choice(["both_good", "both_bad", "good_then_bad", "bad_then_good"])
            if case == "both_good":
                ask_text = f"both {ctx.item_plural} are {ctx.good_adj}"
                prob = Fraction(good, total) * Fraction(good - 1, total - 1)
            elif case == "both_bad":
                ask_text = f"both {ctx.item_plural} are {ctx.bad_adj}"
                prob = Fraction(bad, total) * Fraction(bad - 1, total - 1)
            elif case == "good_then_bad":
                ask_text = f"the first {ctx.item_singular} is {ctx.good_adj} and the second is {ctx.bad_adj}"
                prob = Fraction(good, total) * Fraction(bad, total - 1)
            else:
                ask_text = f"the first {ctx.item_singular} is {ctx.bad_adj} and the second is {ctx.good_adj}"
                prob = Fraction(bad, total) * Fraction(good, total - 1)
            prompt = (
                f"\\text{{{ctx.container_article} contains {good} {ctx.good_adj} {ctx.item_plural} and "
                f"{bad} {ctx.bad_adj} {ctx.item_plural}. "
                f"Two {ctx.item_plural} are {ctx.verb_select} one at a time without replacement. "
                f"What is the probability that {ask_text}?}}"
            )
            return prompt, f"P({ask_text}, {good} {ctx.good_adj}, {bad} {ctx.bad_adj})", prob, ctx.context_id

        if form_id == "wp_cards_two_no_replace":
            card_sub = rng.choice(["same_rank", "same_suit", "diff_rank", "diff_suit", "special"])
            if card_sub == "same_rank":
                _, plural = rng.choice(_CARD_RANKS)
                desc = f"two {plural}"
                prob = Fraction(4, 52) * Fraction(3, 51)
            elif card_sub == "same_suit":
                _, plural = rng.choice(_CARD_SUITS)
                desc = f"two {plural}"
                prob = Fraction(13, 52) * Fraction(12, 51)
            elif card_sub == "diff_rank":
                (r1_sing, _), (r2_sing, _) = rng.sample(_CARD_RANKS, 2)
                desc = f"{r1_sing} first and {r2_sing} second"
                prob = Fraction(4, 52) * Fraction(4, 51)
            elif card_sub == "diff_suit":
                (s1_sing, _), (s2_sing, _) = rng.sample(_CARD_SUITS, 2)
                desc = f"{s1_sing} first and {s2_sing} second"
                prob = Fraction(13, 52) * Fraction(13, 51)
            else:
                desc, prob = rng.choice([
                    ("two face cards", Fraction(12, 52) * Fraction(11, 51)),
                    ("two red cards", Fraction(26, 52) * Fraction(25, 51)),
                    ("two black cards", Fraction(26, 52) * Fraction(25, 51)),
                    ("a face card first and an ace second", Fraction(12, 52) * Fraction(4, 51)),
                ])
            prompt = (
                f"\\text{{Two cards are drawn one at a time without replacement from a standard 52-card deck. "
                f"What is the probability of drawing {desc}?}}"
            )
            return prompt, f"P({desc}, no replacement)", prob, "standard_deck"

        if form_id == "wp_at_least_one_independent":
            # Trial count scales smoothly with d/material_d (2 -> 3 -> 4), decoupled from context!
            n_trials = 2 if d < 11.0 else (3 if d < 17.5 else 4)
            sub = rng.choice(["die", "spinner", "binary_trial", "binary_trial"])
            if sub == "die":
                target = rng.randint(1, 6)
                prompt = (
                    f"\\text{{A fair six-sided die is rolled {n_trials} times. "
                    f"What is the probability of rolling at least one {target}?}}"
                )
                return prompt, f"P(at least one {target} in {n_trials} rolls)", Fraction(1, 1) - Fraction(5, 6) ** n_trials, "fair_die"
            if sub == "spinner":
                sections = rng.choice([4, 5, 6, 8])
                target = rng.randint(1, sections)
                prompt = (
                    f"\\text{{A spinner with {sections} equal sections numbered 1 through {sections} "
                    f"is spun {n_trials} times. What is the probability of landing on {target} at least once?}}"
                )
                return (
                    prompt,
                    f"P(at least one {target} in {n_trials} spins)",
                    Fraction(1, 1) - Fraction(sections - 1, sections) ** n_trials,
                    "fair_spinner",
                )
            ctx = pick_context(BINARY_TRIAL_CONTEXTS, rng, settings=settings, pool_key="binary_trial")
            p_hit = _sample_proper_fraction(3, min(7, f_hi), rng=rng)
            prompt = (
                f"\\text{{{ctx.actor_intro} {ctx.success_verb_3sg} independently with probability }} "
                f"{frac_latex(p_hit)}\\text{{. If {ctx.actor_pronoun} {ctx.action_take} {n_trials} {ctx.trial_plural}, "
                f"what is the probability of {ctx.success_once}?}}"
            )
            prob = Fraction(1, 1) - (Fraction(1, 1) - p_hit) ** n_trials
            return prompt, f"P(at least one in {n_trials} {ctx.trial_plural}, p={p_hit})", prob, ctx.context_id

        if form_id == "wp_binary_trials_three_mixed":
            ctx = pick_context(BINARY_TRIAL_CONTEXTS, rng, settings=settings, pool_key="binary_trial")
            p_hit = _sample_proper_fraction(f_lo, f_hi, rng=rng)
            q_miss = Fraction(1, 1) - p_hit
            ask_text, prob = rng.choice([
                (ctx.ok2_fail1, p_hit * p_hit * q_miss),
                (ctx.ok1_fail2, p_hit * q_miss * q_miss),
                (ctx.fail1_ok2, q_miss * p_hit * p_hit),
            ])
            prompt = (
                f"\\text{{{ctx.actor_intro} {ctx.success_verb_3sg} independently with probability }} "
                f"{frac_latex(p_hit)}\\text{{. If {ctx.actor_pronoun} {ctx.action_take} 3 {ctx.trial_plural}, "
                f"what is the probability that {ctx.actor_pronoun} {ask_text}?}}"
            )
            return prompt, f"P(3 {ctx.trial_plural}: {ask_text}, p={p_hit})", prob, ctx.context_id

        if form_id == "wp_container_three_ordered_no_replace":
            ctx = pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container")
            cols = rng.sample(ctx.categories, 3)
            counts = {col: rng.randint(max(3, c_lo), max(6, c_hi)) for col in cols}
            total = sum(counts.values())
            sub = rng.choice(["all_same", "all_distinct", "two_then_one", "one_then_two"])
            desc = f"{counts[cols[0]]} {cols[0]}, {counts[cols[1]]} {cols[1]}, and {counts[cols[2]]} {cols[2]} {ctx.item_plural}"
            if sub == "all_same":
                c = rng.choice(cols)
                n = counts[c]
                prompt = (
                    f"\\text{{{ctx.container_article} has {desc}. "
                    f"Three {ctx.item_plural} are {ctx.verb_draw} in order without replacement. "
                    f"What is the probability that all three are {c}?}}"
                )
                prob = Fraction(n, total) * Fraction(n - 1, total - 1) * Fraction(n - 2, total - 2)
                return prompt, f"P(3 {c} without replacement)", prob, ctx.context_id
            if sub == "all_distinct":
                c1, c2, c3 = rng.sample(cols, 3)
                prompt = (
                    f"\\text{{{ctx.container_article} has {desc}. "
                    f"Three {ctx.item_plural} are {ctx.verb_draw} in order without replacement. "
                    f"What is the probability of {ctx.verb_draw_ing} {c1} first, {c2} second, and {c3} third?}}"
                )
                prob = Fraction(counts[c1], total) * Fraction(counts[c2], total - 1) * Fraction(counts[c3], total - 2)
                return prompt, f"P({c1}, {c2}, {c3} without replacement)", prob, ctx.context_id
            if sub == "two_then_one":
                c1, c2 = rng.sample(cols, 2)
                n1, n2 = counts[c1], counts[c2]
                prompt = (
                    f"\\text{{{ctx.container_article} has {desc}. "
                    f"Three {ctx.item_plural} are {ctx.verb_draw} in order without replacement. "
                    f"What is the probability that the first two are {c1} and the third is {c2}?}}"
                )
                prob = Fraction(n1, total) * Fraction(n1 - 1, total - 1) * Fraction(n2, total - 2)
                return prompt, f"P({c1}, {c1}, {c2} without replacement)", prob, ctx.context_id
            c1, c2 = rng.sample(cols, 2)
            n1, n2 = counts[c1], counts[c2]
            prompt = (
                f"\\text{{{ctx.container_article} has {desc}. "
                f"Three {ctx.item_plural} are {ctx.verb_draw} in order without replacement. "
                f"What is the probability that the first is {c1} and the last two are {c2}?}}"
            )
            prob = Fraction(n1, total) * Fraction(n2, total - 1) * Fraction(n2 - 1, total - 2)
            return prompt, f"P({c1}, {c2}, {c2} without replacement)", prob, ctx.context_id

        if form_id == "wp_indep_plus_two_dep":
            if rng.choice([True, False]):
                ctx = pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container")
                die_ev, die_p = rng.choice([
                    ("a number greater than 4", Fraction(2, 6)),
                    ("an even number", Fraction(3, 6)),
                    ("an odd number", Fraction(3, 6)),
                    ("a multiple of 3", Fraction(2, 6)),
                    ("a number less than 3", Fraction(2, 6)),
                    ("a number greater than 2", Fraction(4, 6)),
                ])
                cols = rng.sample(ctx.categories, 3)
                counts = {col: rng.randint(max(3, c_lo), max(6, c_hi)) for col in cols}
                total = sum(counts.values())
                c1, c2 = rng.choice(cols), rng.choice(cols)
                n1 = counts[c1]
                n2 = counts[c2] - (1 if c1 == c2 else 0)
                draw_ask = f"{c1} both times" if c1 == c2 else f"{c1} first and {c2} second"
                container_lower = ctx.container_article[0].lower() + ctx.container_article[1:]
                prompt = (
                    f"\\text{{A fair six-sided die is rolled, and two {ctx.item_plural} are {ctx.verb_draw} one at a time without replacement "
                    f"from {container_lower} containing {counts[cols[0]]} {cols[0]}, {counts[cols[1]]} {cols[1]}, and {counts[cols[2]]} {cols[2]} {ctx.item_plural}. "
                    f"What is the probability of rolling {die_ev} and {ctx.verb_draw_ing} {draw_ask}?}}"
                )
                return prompt, f"P(die {die_ev} and {c1}, {c2} without replacement)", die_p * Fraction(n1, total) * Fraction(n2, total - 1), f"die+{ctx.context_id}"
            sections = rng.choice([5, 6, 8, 10])
            spin_ev, spin_p = rng.choice([
                ("a 1", Fraction(1, sections)),
                ("an odd number", Fraction((sections + 1) // 2, sections)),
                ("a number at most 2", Fraction(2, sections)),
                ("an even number", Fraction(sections // 2, sections)),
            ])
            card_sub = rng.choice(["same_rank", "same_suit", "diff_rank", "special"])
            if card_sub == "same_rank":
                _, plural = rng.choice(_CARD_RANKS)
                card_desc, card_prob = f"two {plural}", Fraction(4, 52) * Fraction(3, 51)
            elif card_sub == "same_suit":
                _, plural = rng.choice(_CARD_SUITS)
                card_desc, card_prob = f"two {plural}", Fraction(13, 52) * Fraction(12, 51)
            elif card_sub == "diff_rank":
                (r1_sing, _), (r2_sing, _) = rng.sample(_CARD_RANKS, 2)
                card_desc, card_prob = f"{r1_sing} first and {r2_sing} second", Fraction(4, 52) * Fraction(4, 51)
            else:
                card_desc, card_prob = rng.choice([
                    ("two face cards", Fraction(12, 52) * Fraction(11, 51)),
                    ("a face card first and an ace second", Fraction(12, 52) * Fraction(4, 51)),
                ])
            prompt = (
                f"\\text{{A spinner with {sections} equal sections (numbered 1 to {sections}) is spun, "
                f"and two cards are drawn one at a time without replacement from a standard 52-card deck. "
                f"What is the probability of spinning {spin_ev} and drawing {card_desc}?}}"
            )
            return prompt, f"P(spin {spin_ev} and cards {card_desc} without replacement)", spin_p * card_prob, "spinner+standard_deck"

        if form_id == "wp_cards_three_no_replace":
            card_sub = rng.choice([
                "three_suit",
                "three_rank",
                "two_then_one_rank",
                "three_face",
                "three_diff_ranks",
                "two_face_then_ace",
            ])
            if card_sub == "three_suit":
                _, plural = rng.choice(_CARD_SUITS)
                desc, prob = f"three {plural}", Fraction(13, 52) * Fraction(12, 51) * Fraction(11, 50)
            elif card_sub == "three_rank":
                _, plural = rng.choice(_CARD_RANKS)
                desc, prob = f"three {plural}", Fraction(4, 52) * Fraction(3, 51) * Fraction(2, 50)
            elif card_sub == "two_then_one_rank":
                (_, r1_plural), (r2_sing, _) = rng.sample(_CARD_RANKS, 2)
                desc, prob = f"two {r1_plural} followed by {r2_sing}", Fraction(4, 52) * Fraction(3, 51) * Fraction(4, 50)
            elif card_sub == "three_face":
                desc, prob = "three face cards", Fraction(12, 52) * Fraction(11, 51) * Fraction(10, 50)
            elif card_sub == "three_diff_ranks":
                (r1_sing, _), (r2_sing, _), (r3_sing, _) = rng.sample(_CARD_RANKS, 3)
                desc, prob = f"{r1_sing} first, {r2_sing} second, and {r3_sing} third", Fraction(4, 52) * Fraction(4, 51) * Fraction(4, 50)
            else:
                desc, prob = "two face cards followed by an ace", Fraction(12, 52) * Fraction(11, 51) * Fraction(4, 50)
            prompt = (
                f"\\text{{Three cards are drawn one at a time without replacement from a standard 52-card deck. "
                f"What is the probability of drawing {desc}?}}"
            )
            return prompt, f"P({desc}, no replacement)", prob, "standard_deck"

        if form_id == "wp_at_least_one_no_replace":
            if rng.choice([True, False]):
                ctx = pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container")
                cols = rng.sample(ctx.categories, 3)
                counts = {col: rng.randint(max(3, c_lo), max(6, c_hi)) for col in cols}
                total = sum(counts.values())
                target_c = rng.choice(cols)
                other = total - counts[target_c]
                prompt = (
                    f"\\text{{{ctx.container_article} has {counts[cols[0]]} {cols[0]}, {counts[cols[1]]} {cols[1]}, "
                    f"and {counts[cols[2]]} {cols[2]} {ctx.item_plural}. "
                    f"Three {ctx.item_plural} are {ctx.verb_draw} without replacement. "
                    f"What is the probability of {ctx.verb_draw_ing} at least one {target_c} {ctx.item_singular}?}}"
                )
                prob = Fraction(1, 1) - Fraction(other, total) * Fraction(other - 1, total - 1) * Fraction(other - 2, total - 2)
                return prompt, f"P(at least one {target_c} in 3 draws without replacement)", prob, ctx.context_id
            ctx = pick_context(QUALITY_BATCH_CONTEXTS, rng, settings=settings, pool_key="quality_batch")
            good = rng.randint(max(5, c_lo + 2), max(7, c_hi + 2))
            bad = rng.randint(max(3, c_lo), max(5, c_hi))
            total = good + bad
            prompt = (
                f"\\text{{{ctx.container_article} contains {good} {ctx.good_adj} {ctx.item_plural} and "
                f"{bad} {ctx.bad_adj} {ctx.item_plural}. "
                f"Three {ctx.item_plural} are {ctx.verb_select} without replacement. "
                f"What is the probability that at least one of the three {ctx.item_plural} is {ctx.bad_adj}?}}"
            )
            prob = Fraction(1, 1) - Fraction(good, total) * Fraction(good - 1, total - 1) * Fraction(good - 2, total - 2)
            return prompt, f"P(at least one {ctx.bad_adj} {ctx.item_singular} in 3 draws)", prob, ctx.context_id

        if form_id == "wp_same_color_no_replace":
            ctx = pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container")
            cols = rng.sample(ctx.categories, 3)
            n_draw = 3 if d >= 21.0 else 2
            counts = {col: rng.randint(max(3, c_lo), max(6, c_hi)) for col in cols}
            total = sum(counts.values())
            desc = f"{counts[cols[0]]} {cols[0]}, {counts[cols[1]]} {cols[1]}, and {counts[cols[2]]} {cols[2]} {ctx.item_plural}"
            if n_draw == 2:
                prompt = (
                    f"\\text{{{ctx.container_article} has {desc}. "
                    f"Two {ctx.item_plural} are {ctx.verb_draw} without replacement. "
                    f"What is the probability that both {ctx.item_plural} are the same color?}}"
                )
                num = sum(n * (n - 1) for n in counts.values())
                prob = Fraction(num, total * (total - 1))
                return prompt, "P(both same color without replacement)", prob, ctx.context_id
            prompt = (
                f"\\text{{{ctx.container_article} has {desc}. "
                f"Three {ctx.item_plural} are {ctx.verb_draw} without replacement. "
                f"What is the probability that all three {ctx.item_plural} are the same color?}}"
            )
            num = sum(n * (n - 1) * (n - 2) for n in counts.values())
            prob = Fraction(num, total * (total - 1) * (total - 2))
            return prompt, "P(all three same color without replacement)", prob, ctx.context_id

        if form_id == "wp_exactly_one_three_no_replace":
            ctx = pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container")
            cols = rng.sample(ctx.categories, 3)
            counts = {col: rng.randint(max(3, c_lo), max(6, c_hi)) for col in cols}
            total = sum(counts.values())
            target_c = rng.choice(cols)
            k = counts[target_c]
            other = total - k
            prompt = (
                f"\\text{{{ctx.container_article} has {counts[cols[0]]} {cols[0]}, {counts[cols[1]]} {cols[1]}, "
                f"and {counts[cols[2]]} {cols[2]} {ctx.item_plural}. "
                f"Three {ctx.item_plural} are {ctx.verb_draw} without replacement. "
                f"What is the probability that exactly one of the three {ctx.item_plural} is {target_c}?}}"
            )
            prob = Fraction(3, 1) * Fraction(k, total) * Fraction(other, total - 1) * Fraction(other - 1, total - 2)
            return prompt, f"P(exactly one {target_c} in 3 draws without replacement)", prob, ctx.context_id

        if form_id == "wp_container_four_no_replace":
            ctx = pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container")
            cols = rng.sample(ctx.categories, 3)
            counts = {col: rng.randint(max(4, c_lo + 1), max(7, c_hi)) for col in cols}
            total = sum(counts.values())
            desc = f"{counts[cols[0]]} {cols[0]}, {counts[cols[1]]} {cols[1]}, and {counts[cols[2]]} {cols[2]} {ctx.item_plural}"
            if rng.choice([True, False]):
                c = rng.choice(cols)
                n = counts[c]
                prompt = (
                    f"\\text{{{ctx.container_article} has {desc}. "
                    f"Four {ctx.item_plural} are {ctx.verb_draw} in order without replacement. "
                    f"What is the probability that all four are {c}?}}"
                )
                prob = Fraction(n, total) * Fraction(n - 1, total - 1) * Fraction(n - 2, total - 2) * Fraction(n - 3, total - 3)
                return prompt, f"P(4 {c} without replacement)", prob, ctx.context_id
            c1, c2 = rng.sample(cols, 2)
            n1, n2 = counts[c1], counts[c2]
            prompt = (
                f"\\text{{{ctx.container_article} has {desc}. "
                f"Four {ctx.item_plural} are {ctx.verb_draw} in order without replacement. "
                f"What is the probability that the first two are {c1} and the last two are {c2}?}}"
            )
            prob = Fraction(n1, total) * Fraction(n1 - 1, total - 1) * Fraction(n2, total - 2) * Fraction(n2 - 1, total - 3)
            return prompt, f"P({c1}, {c1}, {c2}, {c2} without replacement)", prob, ctx.context_id

        if form_id == "wp_bayes_factory":
            p_a = _sample_proper_fraction(3, 7, rng=rng)
            d_a, d_b = rng.sample(_DEFECTIVE_RATE_POOL, 2)
            p_def = p_a * d_a + (Fraction(1, 1) - p_a) * d_b
            prob = (p_a * d_a) / p_def
            prompt = (
                f"\\text{{A factory uses two machines. Machine A produces }} {frac_latex(p_a)} "
                f"\\text{{ of all items and Machine B produces the rest. Machine A has a defective rate of }} "
                f"{frac_latex(d_a)}\\text{{, and Machine B has a defective rate of }} {frac_latex(d_b)}"
                f"\\text{{. Given that a randomly selected item is defective, what is the probability that it was produced by Machine A?}}"
            )
            return prompt, f"Bayes defective from Machine A; P(A)={p_a}, dA={d_a}, dB={d_b}", prob, "factory_machines"

        # wp_total_prob_narrative
        sub = rng.choice(["machines", "weather", "transfer"])
        if sub == "machines":
            p_a = _sample_proper_fraction(3, 7, rng=rng)
            d_a, d_b = rng.sample(_DEFECTIVE_RATE_POOL, 2)
            prompt = (
                f"\\text{{A factory uses two machines. Machine A produces }} {frac_latex(p_a)} "
                f"\\text{{ of all items and Machine B produces the rest. Machine A has a defective rate of }} "
                f"{frac_latex(d_a)}\\text{{, and Machine B has a defective rate of }} {frac_latex(d_b)}"
                f"\\text{{. If one item is selected at random, what is the probability that it is defective?}}"
            )
            return prompt, f"Total probability defective item; P(A)={p_a}, dA={d_a}, dB={d_b}", p_a * d_a + (Fraction(1, 1) - p_a) * d_b, "factory_machines"
        if sub == "weather":
            p_rain = _sample_proper_fraction(3, 7, rng=rng)
            low_pool = [f for f in _proper_fraction_pool(3, 10) if f <= Fraction(1, 3)]
            high_pool = [f for f in _proper_fraction_pool(2, 8) if Fraction(1, 2) <= f <= Fraction(5, 6)]
            r_lo = rng.choice(low_pool)
            r_hi = rng.choice(high_pool)
            prompt = (
                f"\\text{{The probability that it rains today is }} {frac_latex(p_rain)}"
                f"\\text{{. If it rains, a commuter is late with probability }} {frac_latex(r_hi)}"
                f"\\text{{; if it does not rain, the commuter is late with probability }} {frac_latex(r_lo)}"
                f"\\text{{. What is the probability that the commuter is late today?}}"
            )
            return prompt, f"Total probability commuter late; P(rain)={p_rain}, P(late|rain)={r_hi}, P(late|dry)={r_lo}", p_rain * r_hi + (Fraction(1, 1) - p_rain) * r_lo, "commuter_weather"
        ctx = pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container")
        c_first, c_second = rng.sample(ctx.categories, 2)
        asym_pairs = [(a, b) for a in range(2, 7) for b in range(2, 7) if a != b]
        r1, b1 = rng.choice(asym_pairs)
        r2, b2 = rng.choice(asym_pairs)
        container_word = ctx.container_article.split()[-1].capitalize()
        prompt = (
            f"\\text{{{container_word} 1 has {r1} {c_first} and {b1} {c_second} {ctx.item_plural}, and "
            f"{container_word} 2 has {r2} {c_first} and {b2} {c_second} {ctx.item_plural}. "
            f"One {ctx.item_singular} is {ctx.verb_draw} at random from {container_word} 1 and placed into {container_word} 2, "
            f"and then one {ctx.item_singular} is {ctx.verb_draw} at random from {container_word} 2. "
            f"What is the probability that the {ctx.item_singular} {ctx.verb_draw} from {container_word} 2 is {c_first}?}}"
        )
        prob = (
            Fraction(r1, r1 + b1) * Fraction(r2 + 1, r2 + b2 + 1)
            + Fraction(b1, r1 + b1) * Fraction(r2, r2 + b2 + 1)
        )
        return prompt, f"Two-{container_word.lower()} transfer; 1=({r1},{b1}), 2=({r2},{b2})", prob, f"transfer_{ctx.context_id}"

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from .form_selector import (
            resolve_rng,
            resolve_skill_policy,
            select_form,
            split_difficulty_budget,
        )

        include_answer = bool(settings.get("include_answer_key", False))
        d = _stats_continuous_d(settings)
        if d is None:
            tier = str(settings.get("difficulty_tier", "medium")).strip().lower()
            d = {"easy": 1.0, "medium": 10.0, "hard": 20.0}.get(tier, 8.0)

        mode = _compound_probability_mode(settings)
        rng = resolve_rng(settings, salt=f"compound_prob:{mode}:d={d:.3f}")
        policy = resolve_skill_policy(
            settings,
            recent_coreqs=_COMPOUND_RECENT_COREQS,
            old_prereqs=("fractions",),
        )
        split = split_difficulty_budget(
            d,
            rng=rng,
            allow_composition=bool(policy.allowed_skills),
        )

        if mode == "word_problems":
            form = select_form(
                _WORD_PROBLEM_COMPOUND_FORMS,
                d=d,
                rng=rng,
                skill_policy=policy,
                settings=settings,
            )
            prompt, text, probability, context_id = self._build_word_problem_form(
                form.form_id,
                d=d,
                material_d=split.material_d,
                rng=rng,
                settings=settings,
            )
        else:
            form = select_form(
                _SYMBOLIC_COMPOUND_FORMS,
                d=d,
                rng=rng,
                skill_policy=policy,
                settings=settings,
            )
            prompt, text, probability = self._build_symbolic_form(
                form.form_id,
                material_d=split.material_d,
                rng=rng,
            )
            context_id = "symbolic"

        settings["_last_item_meta"] = {
            "form_id": form.form_id,
            "context_id": context_id,
            "difficulty_split": split.to_metadata(),
            "skill_relation": form.skill_relation,
            "skill_tags": sorted(form.tags | form.required_skills),
        }

        answer = _format_probability(probability, settings) if include_answer else None
        return prompt, text, answer


class CountingPrincipleFramework(StatisticsFramework):
    """Fundamental counting principle — scales from 2-stage to constrained multi-stage."""

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        include_answer = bool(settings.get("include_answer_key", False))
        d = _stats_continuous_d(settings)
        if d is None:
            tier = str(settings.get("difficulty_tier", "medium")).strip().lower()
            d = {"easy": 2.0, "medium": 10.0, "hard": 20.0}.get(tier, 8.0)

        if d < 6.0:
            entrees = random.randint(3, 6)
            desserts = random.randint(2, 5)
            prompt = (
                f"\\text{{A restaurant offers {entrees} entrees and {desserts} desserts. "
                f"How many entree-dessert combinations are possible?}}"
            )
            result = entrees * desserts
            text = f"{entrees} x {desserts} outcomes"
        elif d < 14.0:
            if random.choice([True, False]):
                shirts = random.randint(4, 8)
                pants = random.randint(3, 6)
                shoes = random.randint(2, 5)
                prompt = (
                    f"\\text{{A store sells {shirts} shirts, {pants} pairs of pants, and {shoes} pairs of shoes. "
                    f"How many shirt-pants-shoes outfits are possible?}}"
                )
                result = shirts * pants * shoes
                text = f"{shirts} x {pants} x {shoes} outcomes"
            else:
                apps = random.randint(3, 6)
                mains = random.randint(4, 7)
                drinks = random.randint(3, 5)
                prompt = (
                    f"\\text{{A lunch special includes 1 of {apps} appetizers, 1 of {mains} entrees, "
                    f"and 1 of {drinks} drinks. How many different lunch specials can be ordered?}}"
                )
                result = apps * mains * drinks
                text = f"{apps} x {mains} x {drinks} outcomes"
        else:
            variant = random.choice(["no_repeat_code", "alpha_digit_code", "four_stage"])
            if variant == "no_repeat_code":
                n_pool = random.randint(5, 9)
                slots = random.choice([3, 4])
                letters_end = chr(ord("A") + n_pool - 1)
                prompt = (
                    f"\\text{{How many {slots}-letter codes can be formed from the letters A through {letters_end} "
                    f"if no letter may be repeated?}}"
                )
                result = 1
                for k in range(slots):
                    result *= n_pool - k
                text = f"{n_pool}P{slots} codes"
            elif variant == "alpha_digit_code":
                n_letters = random.choice([2, 3])
                n_digits = random.choice([2, 3])
                letter_choices = random.choice([4, 5, 6, 8])
                digit_choices = random.choice([5, 6, 8, 10])
                letters_end = chr(ord("A") + letter_choices - 1)
                digits_end = digit_choices - 1
                if random.choice([True, False]):
                    prompt = (
                        f"\\text{{An ID code consists of {n_letters} letters from A–{letters_end} "
                        f"followed by {n_digits} digits from 0–{digits_end}. "
                        f"If repetition is allowed, how many codes are possible?}}"
                    )
                    result = (letter_choices ** n_letters) * (digit_choices ** n_digits)
                    text = "code with repetition"
                else:
                    prompt = (
                        f"\\text{{An ID code consists of {n_letters} distinct letters from A–{letters_end} "
                        f"followed by {n_digits} distinct digits from 0–{digits_end}. "
                        f"How many codes are possible?}}"
                    )
                    result = 1
                    for k in range(n_letters):
                        result *= letter_choices - k
                    for k in range(n_digits):
                        result *= digit_choices - k
                    text = "code without repetition"
            else:
                colors = random.randint(4, 7)
                sizes = random.randint(3, 5)
                styles = random.randint(3, 6)
                fabrics = random.randint(2, 4)
                prompt = (
                    f"\\text{{A jacket comes in {colors} colors, {sizes} sizes, {styles} styles, "
                    f"and {fabrics} fabric options. How many distinct jackets are available?}}"
                )
                result = colors * sizes * styles * fabrics
                text = f"{colors}x{sizes}x{styles}x{fabrics} outcomes"
        answer = str(result) if include_answer else None
        return prompt, text, answer


class MutuallyExclusiveProbabilityFramework(StatisticsFramework):
    """Probability of mutually exclusive (D low) and overlapping/Venn (D mid/high) unions."""

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        include_answer = bool(settings.get("include_answer_key", False))
        d = _stats_continuous_d(settings)
        if d is None:
            tier = str(settings.get("difficulty_tier", "medium")).strip().lower()
            d = {"easy": 2.0, "medium": 10.0, "hard": 20.0}.get(tier, 8.0)

        if d < 6.0:
            red = random.randint(2, 6)
            blue = random.randint(2, 6)
            green = random.randint(2, 6)
            total = red + blue + green
            color_a, color_b = random.sample(["red", "blue", "green"], 2)
            counts = {"red": red, "blue": blue, "green": green}
            favorable = counts[color_a] + counts[color_b]
            prompt = (
                f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                f"What is the probability of drawing a {color_a} or {color_b} marble?}}"
            )
            probability = Fraction(favorable, total)
            text = f"P({color_a} or {color_b})"
        elif d < 14.0:
            if random.choice([True, False]):
                suit = random.choice(["heart", "diamond", "club", "spade"])
                rank_label, rank_total, overlap = random.choice([
                    ("king", 4, 1),
                    ("queen", 4, 1),
                    ("ace", 4, 1),
                    ("face card", 12, 3),
                ])
                prompt = (
                    f"\\text{{One card is drawn from a standard 52-card deck. "
                    f"What is the probability of drawing a {suit} or a {rank_label}?}}"
                )
                probability = Fraction(13 + rank_total - overlap, 52)
                text = f"P({suit} or {rank_label})"
            else:
                n_max = random.choice([12, 15, 18, 20])
                a_div, b_div = random.choice([(2, 3), (2, 5), (3, 4), (3, 5)])
                favorable = sum(
                    1 for k in range(1, n_max + 1) if k % a_div == 0 or k % b_div == 0
                )
                prompt = (
                    f"\\text{{An integer is chosen at random from 1 to {n_max}. "
                    f"What is the probability that it is divisible by {a_div} or divisible by {b_div}?}}"
                )
                probability = Fraction(favorable, n_max)
                text = f"P(div by {a_div} or {b_div})"
        else:
            if random.choice([True, False]):
                total = random.choice([24, 30, 36, 40, 48, 50])
                both = random.randint(3, total // 4)
                only_a = random.randint(4, total // 3)
                only_b = random.randint(4, total // 3)
                while only_a + only_b + both >= total:
                    only_a = max(2, only_a - 1)
                    only_b = max(2, only_b - 1)
                count_a = only_a + both
                count_b = only_b + both
                ask_neither = random.choice([True, False])
                if ask_neither:
                    prompt = (
                        f"\\text{{In a class of {total} students, {count_a} play soccer, "
                        f"{count_b} play basketball, and {both} play both sports. "
                        f"If one student is selected at random, what is the probability they play neither sport?}}"
                    )
                    probability = Fraction(total - (count_a + count_b - both), total)
                    text = "P(neither)"
                else:
                    prompt = (
                        f"\\text{{In a class of {total} students, {count_a} play soccer, "
                        f"{count_b} play basketball, and {both} play both sports. "
                        f"If one student is selected at random, what is the probability they play soccer or basketball?}}"
                    )
                    probability = Fraction(count_a + count_b - both, total)
                    text = "P(soccer or basketball)"
            else:
                n_max = random.choice([24, 30, 36, 40, 48])
                a_div, b_div = random.choice([(2, 3), (3, 4), (3, 5), (4, 6)])
                favorable = sum(
                    1 for k in range(1, n_max + 1) if k % a_div == 0 or k % b_div == 0
                )
                if random.choice([True, False]):
                    prompt = (
                        f"\\text{{An integer is chosen at random from 1 to {n_max}. "
                        f"What is the probability that it is a multiple of {a_div} or a multiple of {b_div}?}}"
                    )
                    probability = Fraction(favorable, n_max)
                    text = f"P(mult {a_div} or {b_div})"
                else:
                    prompt = (
                        f"\\text{{An integer is chosen at random from 1 to {n_max}. "
                        f"What is the probability that it is neither a multiple of {a_div} nor a multiple of {b_div}?}}"
                    )
                    probability = Fraction(n_max - favorable, n_max)
                    text = f"P(neither mult {a_div} nor {b_div})"
        answer = _format_probability(probability, settings) if include_answer else None
        return prompt, text, answer


def _count_noun(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def _indef_article_word(noun: str, *, capitalize: bool = False) -> str:
    art = "an" if noun.lstrip()[:1].lower() in "aeiou" else "a"
    if capitalize:
        art = art.capitalize()
    return f"{art} {noun}"


def _comb_pair_notation(n: Any, r: Any, style: str) -> tuple[str, str]:
    """Return (latex, plain_text) for C(n, r) in varied textbook notations."""
    if style == "binom":
        return rf"\binom{{{n}}}{{{r}}}", f"C({n}, {r})"
    if style == "func":
        return f"C({n}, {r})", f"C({n}, {r})"
    n_str = str(n)
    txt_n = f"({n_str})" if any(ch in n_str for ch in (" ", "+", "-")) else n_str
    return rf"{{}}_{{{n}}}C_{{{r}}}", f"{txt_n}C{r}"


def _build_combination_forms() -> tuple[Any, ...]:
    from .form_selector import FormSpec

    return (
        # Low D (0..8.5): 1-step direct notation & simple single-group selection
        FormSpec("comb_eval_direct", d_cost=1.0, d_spread=3.5, d_min=0.0, d_max=7.5, tags=frozenset({"symbolic", "direct"})),
        FormSpec("comb_eval_symmetry_small", d_cost=2.5, d_spread=3.5, d_min=0.0, d_max=8.5, tags=frozenset({"symbolic", "symmetry"})),
        FormSpec("comb_wp_single_group", d_cost=3.8, d_spread=3.5, d_min=0.5, d_max=8.0, tags=frozenset({"word_problem", "single_group"})),
        FormSpec("comb_wp_handshake_or_pair", d_cost=5.0, d_spread=3.5, d_min=1.0, d_max=8.5, tags=frozenset({"word_problem", "pair_counting"})),
        # Mid D (5..20): Multi-term expressions, product rule, constraints, card hands, course intros
        FormSpec("comb_eval_arith_combo", d_cost=9.0, d_spread=4.0, d_min=5.5, d_max=15.0, tags=frozenset({"symbolic", "multi_term"})),
        FormSpec("comb_wp_two_group_product", d_cost=10.0, d_spread=4.0, d_min=5.5, d_max=17.5, tags=frozenset({"word_problem", "product_rule"})),
        FormSpec(
            "comb_geo_points_and_diagonals",
            d_cost=9.5,
            d_spread=4.0,
            d_min=5.0,
            d_max=16.5,
            skill_relation="recent_coreq",
            required_skills=frozenset({"geo_counting"}),
            tags=frozenset({"word_problem", "geometry"}),
        ),
        FormSpec("comb_wp_must_include_exclude", d_cost=11.5, d_spread=4.0, d_min=6.5, d_max=19.0, tags=frozenset({"word_problem", "constraint"})),
        FormSpec("comb_wp_cards_subset", d_cost=12.0, d_spread=4.0, d_min=6.5, d_max=19.5, tags=frozenset({"word_problem", "cards"})),
        FormSpec(
            "comb_a2_symmetry_chain",
            d_cost=12.5,
            d_spread=4.0,
            d_min=7.0,
            d_max=20.0,
            skill_relation="recent_coreq",
            required_skills=frozenset({"a2_algebra_comb"}),
            tags=frozenset({"symbolic", "algebra2", "symmetry"}),
        ),
        # Mid-High D (9..23): Three-group, casework, complement, never-together, course mid-high
        FormSpec("comb_wp_three_group_product", d_cost=14.5, d_spread=4.5, d_min=9.0, d_max=21.0, tags=frozenset({"word_problem", "three_group", "product_rule"})),
        FormSpec("comb_wp_at_least_at_most_casework", d_cost=16.5, d_spread=4.5, d_min=10.5, d_max=21.5, tags=frozenset({"word_problem", "casework"})),
        FormSpec(
            "comb_geo_collinear_points",
            d_cost=16.5,
            d_spread=4.5,
            d_min=10.5,
            d_max=21.5,
            skill_relation="recent_coreq",
            required_skills=frozenset({"geo_counting"}),
            tags=frozenset({"word_problem", "geometry", "complement"}),
        ),
        FormSpec(
            "comb_a2_solve_n_then_eval",
            d_cost=17.5,
            d_spread=4.5,
            d_min=11.5,
            d_max=22.0,
            skill_relation="recent_coreq",
            required_skills=frozenset({"a2_algebra_comb"}),
            tags=frozenset({"algebra2", "inverse"}),
        ),
        FormSpec("comb_wp_complement_counting", d_cost=18.0, d_spread=4.5, d_min=12.0, d_max=22.5, tags=frozenset({"word_problem", "complement"})),
        FormSpec(
            "comb_geo_parallel_grid_and_lines",
            d_cost=18.5,
            d_spread=4.5,
            d_min=12.5,
            d_max=22.5,
            skill_relation="recent_coreq",
            required_skills=frozenset({"geo_counting"}),
            tags=frozenset({"word_problem", "geometry", "product_rule"}),
        ),
        FormSpec("comb_wp_never_together", d_cost=19.5, d_spread=4.5, d_min=13.0, d_max=23.0, tags=frozenset({"word_problem", "constraint", "complement"})),
        # Top-tier High D (16.5..25, d_max=None): multi-constraint committees, partitions, 5-card complements, course capstones
        FormSpec("comb_wp_partition_and_distribution", d_cost=22.5, d_spread=3.5, d_min=16.5, d_max=None, tags=frozenset({"word_problem", "partition"})),
        FormSpec("comb_wp_cards_at_least", d_cost=23.0, d_spread=3.5, d_min=17.0, d_max=None, tags=frozenset({"word_problem", "cards", "complement"})),
        FormSpec("comb_wp_two_constraint_committee", d_cost=23.8, d_spread=3.5, d_min=17.5, d_max=None, tags=frozenset({"word_problem", "constraint", "casework"})),
        FormSpec(
            "comb_geo_multi_constraint",
            d_cost=24.0,
            d_spread=3.5,
            d_min=18.0,
            d_max=None,
            skill_relation="recent_coreq",
            required_skills=frozenset({"geo_counting"}),
            tags=frozenset({"word_problem", "geometry", "multi_constraint"}),
        ),
        FormSpec(
            "comb_a2_ratio_chain",
            d_cost=22.5,
            d_spread=3.5,
            d_min=16.5,
            d_max=None,
            skill_relation="recent_coreq",
            required_skills=frozenset({"a2_algebra_comb"}),
            tags=frozenset({"symbolic", "algebra2", "inverse"}),
        ),
        FormSpec(
            "comb_a2_poly_comb_identity",
            d_cost=24.0,
            d_spread=3.5,
            d_min=18.0,
            d_max=None,
            skill_relation="recent_coreq",
            required_skills=frozenset({"a2_algebra_comb"}),
            tags=frozenset({"symbolic", "algebra2", "inverse", "identity"}),
        ),
    )


_COMBINATION_FORMS = _build_combination_forms()

_POLYGON_NAMES: dict[int, str] = {
    6: "hexagon",
    7: "heptagon",
    8: "octagon",
    9: "nonagon",
    10: "decagon",
    12: "dodecagon",
}


class CombinationsFramework(StatisticsFramework):
    """Counting unordered combinations across symbolic, geometric, algebraic, and contextual forms.

    Uses smooth overlapping soft-D ``FormSpec`` curves (``form_selector.py``),
    a constrained 3-axis difficulty split (``core`` / ``material`` /
    ``composition``), Geometry vs Algebra 2 prerequisite gating, and decoupled
    selection contexts (``word_problems/contexts.py``).
    """

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(
        self,
        settings: dict,
        *,
        prompt_latex: str,
        prompt_text: str,
        answer: str | None,
    ) -> dict[str, Any]:
        meta = settings.pop("_last_item_meta", None)
        return dict(meta) if isinstance(meta, dict) else {}

    def _build_form(
        self,
        form_id: str,
        *,
        d: float,
        core_d: float,
        material_d: float,
        course: str,
        rng: random.Random,
        settings: dict,
    ) -> tuple[str, str, int, str]:
        from ..word_problems.contexts import (
            NAMED_SELECTION_CONTEXTS,
            QUALITY_BATCH_CONTEXTS,
            SINGLE_GROUP_SELECTION_CONTEXTS,
            THREE_GROUP_CONTEXTS,
            TWO_GROUP_CONTEXTS,
            pick_context,
        )

        m = max(0.0, float(material_d))
        n_lo = min(8, 4 + int(m / 2.8))
        n_hi = min(14, max(n_lo + 3, 7 + int(m * 0.85)))

        if form_id == "comb_eval_direct":
            style = rng.choice(["c_sub", "binom", "func"])
            if d < 2.2:
                n = rng.randint(4, 7)
                r = rng.choice([1, 2, n - 1, n] if d < 1.0 else [1, 2, 3, n - 1])
                r = max(1, min(n, r))
            else:
                n = rng.randint(max(5, n_lo), min(11, n_hi))
                r = rng.randint(2, min(4, n - 1))
            tex_expr, txt_expr = _comb_pair_notation(n, r, style)
            return (
                rf"\text{{Evaluate }} {tex_expr}.",
                f"Evaluate {txt_expr}.",
                math.comb(n, r),
                f"symbolic_{style}",
            )

        if form_id == "comb_eval_symmetry_small":
            style = rng.choice(["c_sub", "binom", "func"])
            n = rng.randint(max(5, n_lo), min(11, n_hi))
            k = rng.randint(1, min(3, (n - 1) // 2))
            r = n - k
            tex_expr, txt_expr = _comb_pair_notation(n, r, style)
            return (
                rf"\text{{Evaluate }} {tex_expr}.",
                f"Evaluate {txt_expr}.",
                math.comb(n, r),
                f"symmetry_{style}",
            )

        if form_id == "comb_wp_single_group":
            ctx = pick_context(SINGLE_GROUP_SELECTION_CONTEXTS, rng, settings=settings, pool_key="comb_single")
            n = rng.randint(max(6, n_lo + 1), min(13, n_hi))
            r = rng.randint(2, min(4, n - 1))
            pool_desc = ctx.pool_phrase.format(n=n)
            tpl = rng.choice(["how_many_combos", "must_choose", "in_how_many_ways"])
            if tpl == "how_many_combos":
                sentence = (
                    f"{ctx.actor} is choosing {r} {ctx.item_plural} from {pool_desc}. "
                    f"How many different {ctx.selection_noun} are possible?"
                )
            elif tpl == "must_choose":
                sentence = (
                    f"{ctx.actor} needs to {ctx.verb} {r} {ctx.item_plural} from {pool_desc}. "
                    f"How many different groups of {r} {ctx.item_plural} can be formed?"
                )
            else:
                sentence = (
                    f"From {pool_desc}, how many different subsets of {r} {ctx.item_plural} "
                    f"can {ctx.actor[0].lower() + ctx.actor[1:]} {ctx.verb}?"
                )
            return rf"\text{{{sentence}}}", sentence, math.comb(n, r), ctx.context_id

        if form_id == "comb_wp_handshake_or_pair":
            n = rng.randint(max(5, n_lo + 1), min(14, n_hi + 1))
            pair_sub = rng.choice(["handshakes", "tournament", "network", "flavors"])
            if pair_sub == "handshakes":
                sentence = (
                    f"At a conference of {n} delegates, each delegate shakes hands exactly once with every other delegate. "
                    f"How many handshakes take place in all?"
                )
            elif pair_sub == "tournament":
                sentence = (
                    f"In a round-robin chess league with {n} players, every player plays each other player exactly once. "
                    f"How many matches are played?"
                )
            elif pair_sub == "network":
                sentence = (
                    f"A lab connects {n} computers so that every pair of computers has one direct cable between them. "
                    f"How many cables are required?"
                )
            else:
                sentence = (
                    f"An ice cream shop offers {n} distinct toppings. "
                    f"How many different two-topping pairs can a customer select?"
                )
            return rf"\text{{{sentence}}}", sentence, math.comb(n, 2), f"pair_{pair_sub}"

        if form_id == "comb_eval_arith_combo":
            style = rng.choice(["c_sub", "binom", "func"])
            op = rng.choice(["prod", "sum", "diff", "quot"])
            arith_hi = min(11, max(7, n_hi - 1))
            r_cap = 3 if m < 2.5 else 4
            if op == "prod":
                n1 = rng.randint(4, min(8, arith_hi))
                r1 = rng.randint(2, min(3, n1 - 1))
                n2 = rng.randint(4, min(8, arith_hi))
                r2 = rng.randint(2, min(3, n2 - 1))
                t1, p1 = _comb_pair_notation(n1, r1, style)
                t2, p2 = _comb_pair_notation(n2, r2, style)
                return (
                    rf"\text{{Evaluate }} {t1} \cdot {t2}.",
                    f"Evaluate {p1} * {p2}.",
                    math.comb(n1, r1) * math.comb(n2, r2),
                    f"arith_prod_{style}",
                )
            if op == "sum":
                n1 = rng.randint(5, arith_hi)
                r1 = rng.randint(2, min(r_cap, n1 - 1))
                n2 = rng.randint(5, arith_hi)
                r2 = rng.randint(2, min(r_cap, n2 - 1))
                t1, p1 = _comb_pair_notation(n1, r1, style)
                t2, p2 = _comb_pair_notation(n2, r2, style)
                return (
                    rf"\text{{Evaluate }} {t1} + {t2}.",
                    f"Evaluate {p1} + {p2}.",
                    math.comb(n1, r1) + math.comb(n2, r2),
                    f"arith_sum_{style}",
                )
            if op == "diff":
                n1 = rng.randint(7, arith_hi)
                r1 = rng.randint(3, min(r_cap, n1 - 1))
                n2 = rng.randint(5, n1 - 1)
                r2 = rng.randint(2, min(3, n2 - 1))
                while math.comb(n1, r1) <= math.comb(n2, r2):
                    n1 += 1
                t1, p1 = _comb_pair_notation(n1, r1, style)
                t2, p2 = _comb_pair_notation(n2, r2, style)
                return (
                    rf"\text{{Evaluate }} {t1} - {t2}.",
                    f"Evaluate {p1} - {p2}.",
                    math.comb(n1, r1) - math.comb(n2, r2),
                    f"arith_diff_{style}",
                )
            # Exact integer quotient scaled by material_d: C(n, r) / C(n, r - 1) = mult
            r = rng.randint(2, 3 if m < 3.0 else 4)
            max_mult = 3 if (m < 3.0 or r >= 4) else 4
            mult = rng.randint(2, max_mult)
            n = mult * r + r - 1
            t1, p1 = _comb_pair_notation(n, r, style)
            t2, p2 = _comb_pair_notation(n, r - 1, style)
            return (
                rf"\text{{Evaluate }} \frac{{{t1}}}{{{t2}}}.",
                f"Evaluate {p1} / {p2}.",
                mult,
                f"arith_quot_{style}",
            )

        if form_id == "comb_wp_two_group_product":
            ctx = pick_context(TWO_GROUP_CONTEXTS, rng, settings=settings, pool_key="comb_two_group")
            n1 = rng.randint(max(5, n_lo), min(10, n_hi))
            n2 = rng.randint(max(4, n_lo), min(9, n_hi))
            r1 = rng.randint(2, min(4, n1 - 1))
            r2 = rng.randint(1, min(3, n2 - 1))
            r_tot = r1 + r2
            part_a = _count_noun(r1, ctx.a_singular, ctx.a_plural)
            part_b = _count_noun(r2, ctx.b_singular, ctx.b_plural)
            tpl = rng.choice(["total_size", "direct_groups"])
            if tpl == "total_size":
                sentence = (
                    f"A {ctx.group_noun} of {r_tot} is {ctx.verb_choose} from {n1} {ctx.a_plural} and {n2} {ctx.b_plural}. "
                    f"How many {ctx.group_noun}s consist of {part_a} and {part_b}?"
                )
            else:
                sentence = (
                    f"From {n1} {ctx.a_plural} and {n2} {ctx.b_plural}, how many ways can a {ctx.group_noun} "
                    f"be formed by selecting {part_a} and {part_b}?"
                )
            return (
                rf"\text{{{sentence}}}",
                sentence,
                math.comb(n1, r1) * math.comb(n2, r2),
                ctx.context_id,
            )

        if form_id == "comb_wp_must_include_exclude":
            ctx = pick_context(NAMED_SELECTION_CONTEXTS, rng, settings=settings, pool_key="comb_named")
            n = rng.randint(max(7, n_lo + 2), min(14, n_hi + 2))
            r = rng.randint(3, min(5, n - 3))
            names = list(ctx.names)
            rng.shuffle(names)
            p1, p2, p3 = names[0], names[1], names[2]
            group_a_cap = _indef_article_word(ctx.group_noun, capitalize=True)
            group_a_lo = _indef_article_word(ctx.group_noun)
            if core_d >= 9.0 or rng.random() < 0.45:
                if rng.choice([True, False]) and n - 3 >= r - 2 >= 1:
                    sentence = (
                        f"{group_a_cap} of {r} is {ctx.verb_choose} from {n} {ctx.member_plural}, "
                        f"including {p1}, {p2}, and {p3}. How many {ctx.group_noun}s include both {p1} and {p2} "
                        f"but do not include {p3}?"
                    )
                    ans = math.comb(n - 3, r - 2)
                else:
                    sentence = (
                        f"From {n} {ctx.member_plural} (including {p1} and {p2}), {group_a_lo} of {r} is {ctx.verb_choose}. "
                        f"How many {ctx.group_noun}s include {p1} and exclude {p2}?"
                    )
                    ans = math.comb(n - 2, r - 1)
            else:
                mode_c = rng.choice(["include_one", "include_two", "exclude_two"])
                if mode_c == "include_one":
                    sentence = (
                        f"From {n} {ctx.member_plural} (including {p1}), {group_a_lo} of {r} is {ctx.verb_choose}. "
                        f"How many {ctx.group_noun}s include {p1}?"
                    )
                    ans = math.comb(n - 1, r - 1)
                elif mode_c == "include_two":
                    sentence = (
                        f"{group_a_cap} of {r} is {ctx.verb_choose} from {n} {ctx.member_plural} (including {p1} and {p2}). "
                        f"How many {ctx.group_noun}s include both {p1} and {p2}?"
                    )
                    ans = math.comb(n - 2, r - 2)
                else:
                    sentence = (
                        f"{group_a_cap} of {r} is {ctx.verb_choose} from {n} {ctx.member_plural} (including {p1} and {p2}). "
                        f"How many {ctx.group_noun}s contain neither {p1} nor {p2}?"
                    )
                    ans = math.comb(n - 2, r)
            return rf"\text{{{sentence}}}", sentence, ans, ctx.context_id

        if form_id == "comb_wp_cards_subset":
            # Strictly 3- and 4-card hands for mid-D; 5-card hands belong in comb_wp_cards_at_least.
            card_sub = rng.choice(["suit_split", "rank_and_rest", "same_suit", "face_and_nonface"])
            if card_sub == "suit_split":
                (_, s1_pl), (_, s2_pl) = rng.sample(_CARD_SUITS, 2)
                r1, r2 = rng.choice([(2, 2), (1, 3), (3, 1), (1, 2), (2, 1)])
                r_tot = r1 + r2
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck contain "
                    f"exactly {_count_noun(r1, s1_pl[:-1], s1_pl)} and {_count_noun(r2, s2_pl[:-1], s2_pl)}?"
                )
                ans = math.comb(13, r1) * math.comb(13, r2)
            elif card_sub == "rank_and_rest":
                (rk_sing, rk_pl) = rng.choice(_CARD_RANKS)
                rk_bare = rk_sing.split()[-1]
                k = rng.randint(1, 2)
                r_tot = rng.choice([3, 4])
                rem = r_tot - k
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck contain "
                    f"exactly {_count_noun(k, rk_bare, rk_pl)} and {_count_noun(rem, f'non-{rk_bare}', f'non-{rk_bare}s')}?"
                )
                ans = math.comb(4, k) * math.comb(48, rem)
            elif card_sub == "same_suit":
                r_tot = rng.choice([3, 4])
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck consist entirely of cards from the same suit?"
                )
                ans = 4 * math.comb(13, r_tot)
            else:
                k = rng.randint(1, 2)
                r_tot = rng.choice([3, 4])
                rem = r_tot - k
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck contain "
                    f"exactly {_count_noun(k, 'face card', 'face cards')} and {_count_noun(rem, 'non-face card', 'non-face cards')}?"
                )
                ans = math.comb(12, k) * math.comb(40, rem)
            return rf"\text{{{sentence}}}", sentence, ans, f"cards_{card_sub}"

        if form_id == "comb_geo_points_and_diagonals":
            geo_choices = ["diagonals", "circle_quads"] if d >= 10.0 else ["diagonals", "circle_triangles", "circle_quads"]
            geo_sub = rng.choice(geo_choices)
            if geo_sub == "diagonals":
                n = rng.randint(8 if d >= 10.0 else 6, 15)
                poly = _POLYGON_NAMES.get(n)
                shape_desc = f"convex {poly} ({n} sides)" if poly else f"convex {n}-gon"
                sentence = f"How many diagonals does a {shape_desc} have?"
                ans = math.comb(n, 2) - n
            elif geo_sub == "circle_triangles":
                n = rng.randint(8 if d >= 10.0 else 6, 13)
                sentence = (
                    f"There are {n} distinct points marked on a circle. "
                    f"How many different triangles can be formed using three of these points as vertices?"
                )
                ans = math.comb(n, 3)
            else:
                n = rng.randint(7 if d >= 10.0 else 6, 12)
                sentence = (
                    f"There are {n} distinct points marked on a circle. "
                    f"How many different convex quadrilaterals can be formed with vertices among these points?"
                )
                ans = math.comb(n, 4)
            return rf"\text{{{sentence}}}", sentence, ans, f"geo_{geo_sub}"

        if form_id == "comb_a2_symmetry_chain":
            style = rng.choice(["c_sub", "binom", "func"])
            a = rng.randint(2, 5)
            b = rng.randint(a + 1, 7)
            n = a + b
            c_choices = [v for v in range(2, min(5, n)) if v not in (a, b)]
            c = rng.choice(c_choices)
            t1, p1 = _comb_pair_notation("n", a, style)
            t2, p2 = _comb_pair_notation("n", b, style)
            t3, p3 = _comb_pair_notation("n", c, style)
            prompt_tex = (
                rf"\text{{If }} {t1} = {t2} \text{{ for an integer }} n \ge {b}\text{{, find }} {t3}."
            )
            prompt_txt = f"If {p1} = {p2} for an integer n >= {b}, find {p3}."
            return prompt_tex, prompt_txt, math.comb(n, c), f"a2_sym_{style}"

        if form_id == "comb_wp_three_group_product":
            ctx = pick_context(THREE_GROUP_CONTEXTS, rng, settings=settings, pool_key="comb_three_group")
            n1 = rng.randint(4, 8)
            n2 = rng.randint(4, 8)
            n3 = rng.randint(4, 8)
            r1 = rng.randint(2, min(3, n1 - 1))
            r2 = rng.randint(2, min(3, n2 - 1))
            r3 = rng.randint(1, min(3, n3 - 1))
            sentence = (
                f"A {ctx.group_noun} is {ctx.verb_choose} from {n1} {ctx.a_plural}, {n2} {ctx.b_plural}, "
                f"and {n3} {ctx.c_plural}. How many ways can it be formed with "
                f"{_count_noun(r1, ctx.a_singular, ctx.a_plural)}, "
                f"{_count_noun(r2, ctx.b_singular, ctx.b_plural)}, and "
                f"{_count_noun(r3, ctx.c_singular, ctx.c_plural)}?"
            )
            ans = math.comb(n1, r1) * math.comb(n2, r2) * math.comb(n3, r3)
            return rf"\text{{{sentence}}}", sentence, ans, ctx.context_id

        if form_id == "comb_wp_at_least_at_most_casework":
            if rng.random() < 0.65:
                ctx = pick_context(TWO_GROUP_CONTEXTS, rng, settings=settings, pool_key="comb_two_group")
                r = rng.choice([4, 5])
                n2 = rng.randint(r, 8)
                if rng.choice([True, False]):
                    k = r - 2 if core_d >= 11.0 else r - 1
                    k = max(2, k)
                    n1 = rng.randint(max(5, k + 1), 8)
                    sentence = (
                        f"A {ctx.group_noun} of {r} is {ctx.verb_choose} from {n1} {ctx.a_plural} and {n2} {ctx.b_plural}. "
                        f"How many {ctx.group_noun}s include at least {k} {ctx.a_plural}?"
                    )
                    ans = sum(
                        math.comb(n1, j) * math.comb(n2, r - j)
                        for j in range(k, min(r, n1) + 1)
                        if 0 <= r - j <= n2
                    )
                else:
                    k = 2 if (core_d >= 11.0 and r >= 4) else 1
                    n1 = rng.randint(max(5, k + 1), 8)
                    sentence = (
                        f"A {ctx.group_noun} of {r} is {ctx.verb_choose} from {n1} {ctx.a_plural} and {n2} {ctx.b_plural}. "
                        f"How many {ctx.group_noun}s include at most {_count_noun(k, ctx.a_singular, ctx.a_plural)}?"
                    )
                    ans = sum(
                        math.comb(n1, j) * math.comb(n2, r - j)
                        for j in range(0, min(k, n1) + 1)
                        if 0 <= r - j <= n2
                    )
                return rf"\text{{{sentence}}}", sentence, ans, ctx.context_id
            ctx_q = pick_context(QUALITY_BATCH_CONTEXTS, rng, settings=settings, pool_key="quality_batch")
            r = rng.choice([3, 4])
            good = rng.randint(max(6, r + 1), 10)
            bad = rng.randint(3, 5)
            k_bad = 1 if r == 3 else rng.choice([1, 2])
            sentence = (
                f"{ctx_q.container_article} contains {good} {ctx_q.good_adj} {ctx_q.item_plural} and "
                f"{bad} {ctx_q.bad_adj} {ctx_q.item_plural}. "
                f"How many ways can {r} {ctx_q.item_plural} be {ctx_q.verb_select} so that at most "
                f"{_count_noun(k_bad, ctx_q.item_singular, ctx_q.item_plural)} "
                f"{'is' if k_bad == 1 else 'are'} {ctx_q.bad_adj}?"
            )
            ans = sum(
                math.comb(bad, j) * math.comb(good, r - j)
                for j in range(0, min(k_bad, bad) + 1)
                if 0 <= r - j <= good
            )
            return rf"\text{{{sentence}}}", sentence, ans, ctx_q.context_id

        if form_id == "comb_wp_complement_counting":
            comp_sub = rng.choice(["two_group_both", "three_group_not_all_same", "quality_at_least_one"])
            if comp_sub == "two_group_both":
                ctx = pick_context(TWO_GROUP_CONTEXTS, rng, settings=settings, pool_key="comb_two_group")
                n1 = rng.randint(5, 9)
                n2 = rng.randint(5, 9)
                r = rng.randint(3, min(5, n1, n2))
                sentence = (
                    f"A {ctx.group_noun} of {r} is {ctx.verb_choose} from {n1} {ctx.a_plural} and {n2} {ctx.b_plural}. "
                    f"How many {ctx.group_noun}s include at least 1 {ctx.a_singular} and at least 1 {ctx.b_singular}?"
                )
                ans = math.comb(n1 + n2, r) - math.comb(n1, r) - math.comb(n2, r)
                return rf"\text{{{sentence}}}", sentence, ans, ctx.context_id
            if comp_sub == "three_group_not_all_same":
                ctx3 = pick_context(THREE_GROUP_CONTEXTS, rng, settings=settings, pool_key="comb_three_group")
                r = rng.choice([3, 4])
                n1 = rng.randint(r, 7)
                n2 = rng.randint(r, 7)
                n3 = rng.randint(r, 7)
                sentence = (
                    f"A {ctx3.group_noun} of {r} is {ctx3.verb_choose} from {n1} {ctx3.a_plural}, {n2} {ctx3.b_plural}, "
                    f"and {n3} {ctx3.c_plural}. How many {ctx3.group_noun}s include at least two different types "
                    f"(not all {ctx3.a_plural}, all {ctx3.b_plural}, or all {ctx3.c_plural})?"
                )
                ans = math.comb(n1 + n2 + n3, r) - math.comb(n1, r) - math.comb(n2, r) - math.comb(n3, r)
                return rf"\text{{{sentence}}}", sentence, ans, ctx3.context_id
            ctx_q = pick_context(QUALITY_BATCH_CONTEXTS, rng, settings=settings, pool_key="quality_batch")
            good = rng.randint(7, 10)
            bad = rng.randint(3, 5)
            r = rng.choice([4, 5])
            sentence = (
                f"{ctx_q.container_article} contains {good} {ctx_q.good_adj} {ctx_q.item_plural} and "
                f"{bad} {ctx_q.bad_adj} {ctx_q.item_plural}. "
                f"How many ways can {r} {ctx_q.item_plural} be {ctx_q.verb_select} so that at least 1 {ctx_q.item_singular} is {ctx_q.bad_adj}?"
            )
            ans = math.comb(good + bad, r) - math.comb(good, r)
            return rf"\text{{{sentence}}}", sentence, ans, ctx_q.context_id

        if form_id == "comb_wp_never_together":
            ctx_n = pick_context(NAMED_SELECTION_CONTEXTS, rng, settings=settings, pool_key="comb_named")
            p1, p2 = rng.sample(list(ctx_n.names), 2)
            if core_d >= 11.5 and rng.choice([True, False]):
                ctx_g = pick_context(TWO_GROUP_CONTEXTS, rng, settings=settings, pool_key="comb_two_group")
                n1 = rng.randint(5, 8)
                n2 = rng.randint(4, 7)
                r1 = rng.randint(3, min(4, n1 - 1))
                r2 = rng.randint(2, min(3, n2 - 1))
                sentence = (
                    f"{_indef_article_word(ctx_g.group_noun, capitalize=True)} consisting of "
                    f"{_count_noun(r1, ctx_g.a_singular, ctx_g.a_plural)} "
                    f"and {_count_noun(r2, ctx_g.b_singular, ctx_g.b_plural)} is {ctx_g.verb_choose} from "
                    f"{n1} {ctx_g.a_plural} (including {p1} and {p2}) and {n2} {ctx_g.b_plural}. "
                    f"If {p1} and {p2} will not serve together, how many {ctx_g.group_noun}s are possible?"
                )
                ans = (math.comb(n1, r1) - math.comb(n1 - 2, r1 - 2)) * math.comb(n2, r2)
                return rf"\text{{{sentence}}}", sentence, ans, f"{ctx_g.context_id}+{ctx_n.context_id}"
            n = rng.randint(7, 13)
            r = rng.randint(3, 5)
            sentence = (
                f"{_indef_article_word(ctx_n.group_noun, capitalize=True)} of {r} is {ctx_n.verb_choose} from {n} {ctx_n.member_plural}, "
                f"including {p1} and {p2}. If {p1} and {p2} cannot both be on the {ctx_n.group_noun}, "
                f"how many different {ctx_n.group_noun}s are possible?"
            )
            ans = math.comb(n, r) - math.comb(n - 2, r - 2)
            return rf"\text{{{sentence}}}", sentence, ans, ctx_n.context_id

        if form_id == "comb_wp_partition_and_distribution":
            part_pool = (
                ["unlabeled_three", "unlabeled_mixed", "unlabeled_two", "labeled_three"]
                if d < 22.5
                else ["unlabeled_three", "unlabeled_mixed", "unlabeled_three", "unlabeled_two"]
            )
            part_sub = rng.choice(part_pool)
            if part_sub == "unlabeled_three":
                k = rng.choice([3, 4])
                n = 3 * k
                sentence = (
                    f"In how many ways can {n} players be split into three unlabeled teams of {k} players each?"
                )
                ans = (math.comb(n, k) * math.comb(n - k, k)) // 6
                return rf"\text{{{sentence}}}", sentence, ans, "partition_unlabeled_three"
            if part_sub == "unlabeled_mixed":
                a = rng.choice([3, 4])
                c = rng.choice([v for v in (2, 3, 4) if v != a])
                n = 2 * a + c
                sentence = (
                    f"In how many ways can {n} players be split into two unlabeled teams of {a} players each "
                    f"and one labeled reserve squad of {c} players?"
                )
                ans = (math.comb(n, c) * math.comb(2 * a, a)) // 2
                return rf"\text{{{sentence}}}", sentence, ans, "partition_unlabeled_mixed"
            if part_sub == "unlabeled_two":
                k = rng.randint(4, 6)
                n = 2 * k
                sentence = (
                    f"In how many ways can {n} players be split into two unlabeled teams of {k} players each?"
                )
                ans = math.comb(n, k) // 2
                return rf"\text{{{sentence}}}", sentence, ans, "partition_unlabeled_two"
            a = rng.randint(3, 4)
            b = rng.randint(3, 4)
            c = rng.randint(2, 4)
            n = a + b + c
            sub = rng.choice(["projects", "vans", "tasks"])
            if sub == "projects":
                sentence = (
                    f"In how many ways can {n} distinct volunteers be divided into "
                    f"Project A ({a} volunteers), Project B ({b} volunteers), and Project C ({c} volunteers)?"
                )
            elif sub == "vans":
                sentence = (
                    f"In how many ways can {n} travelers be assigned to "
                    f"Van 1 ({a} travelers), Van 2 ({b} travelers), and Van 3 ({c} travelers)?"
                )
            else:
                sentence = (
                    f"In how many ways can {n} students be placed into "
                    f"Lab Group 1 ({a} students), Lab Group 2 ({b} students), and Lab Group 3 ({c} students)?"
                )
            ans = math.comb(n, a) * math.comb(n - a, b)
            return rf"\text{{{sentence}}}", sentence, ans, f"partition_labeled_{sub}"

        if form_id == "comb_wp_cards_at_least":
            r_tot = 5 if d >= 18.0 else rng.choice([4, 5])
            sub = rng.choice([
                "two_suits_both",
                "at_least_two_rank",
                "at_least_two_face",
                "both_colors",
                "at_most_one_suit",
                "at_least_one_rank",
            ])
            if sub == "two_suits_both":
                (_, s1_pl), (_, s2_pl) = rng.sample(_CARD_SUITS, 2)
                s1_sing, s2_sing = s1_pl[:-1], s2_pl[:-1]
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck contain "
                    f"at least 1 {s1_sing} and at least 1 {s2_sing}?"
                )
                ans = math.comb(52, r_tot) - 2 * math.comb(39, r_tot) + math.comb(26, r_tot)
            elif sub == "at_least_one_rank":
                rk_sing, _ = rng.choice(_CARD_RANKS)
                rk_bare = rk_sing.split()[-1]
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck contain at least 1 {rk_bare}?"
                )
                ans = math.comb(52, r_tot) - math.comb(48, r_tot)
            elif sub == "at_least_two_rank":
                _, rk_pl = rng.choice(_CARD_RANKS)
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck contain at least 2 {rk_pl}?"
                )
                ans = math.comb(52, r_tot) - math.comb(48, r_tot) - 4 * math.comb(48, r_tot - 1)
            elif sub == "at_most_one_suit":
                _, s_pl = rng.choice(_CARD_SUITS)
                s_sing = s_pl[:-1]
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck contain at most 1 {s_sing}?"
                )
                ans = math.comb(39, r_tot) + 13 * math.comb(39, r_tot - 1)
            elif sub == "at_least_two_face":
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck contain at least 2 face cards?"
                )
                ans = math.comb(52, r_tot) - math.comb(40, r_tot) - 12 * math.comb(40, r_tot - 1)
            else:
                sentence = (
                    f"How many {r_tot}-card hands from a standard 52-card deck contain at least 1 red card and at least 1 black card?"
                )
                ans = math.comb(52, r_tot) - 2 * math.comb(26, r_tot)
            return rf"\text{{{sentence}}}", sentence, ans, f"cards_{sub}"

        if form_id == "comb_wp_two_constraint_committee":
            ctx_g = pick_context(TWO_GROUP_CONTEXTS, rng, settings=settings, pool_key="comb_two_group")
            ctx_n = pick_context(NAMED_SELECTION_CONTEXTS, rng, settings=settings, pool_key="comb_named")
            sub = rng.choice(["double_min", "never_together_and_min", "include_exclude_and_min"])
            if sub == "double_min":
                ctx3 = pick_context(THREE_GROUP_CONTEXTS, rng, settings=settings, pool_key="comb_three_group")
                r = rng.choice([6, 7])
                n1 = rng.randint(4, 6)
                n2 = rng.randint(4, 6)
                n3 = rng.randint(3, 5)
                sentence = (
                    f"{_indef_article_word(ctx3.group_noun, capitalize=True)} of {r} is {ctx3.verb_choose} from "
                    f"{n1} {ctx3.a_plural}, {n2} {ctx3.b_plural}, and {n3} {ctx3.c_plural}. "
                    f"How many {ctx3.group_noun}s include at least 2 {ctx3.a_plural}, at least 2 {ctx3.b_plural}, "
                    f"and at least 1 {ctx3.c_singular}?"
                )
                ans = sum(
                    math.comb(n1, i) * math.comb(n2, j) * math.comb(n3, r - i - j)
                    for i in range(2, min(n1, r - 3) + 1)
                    for j in range(2, min(n2, r - i - 1) + 1)
                    if 1 <= r - i - j <= n3
                )
                return rf"\text{{{sentence}}}", sentence, ans, f"two_const_3group_min_{ctx3.context_id}"
            if sub == "never_together_and_min":
                p1, p2 = rng.sample(list(ctx_n.names), 2)
                r = rng.choice([4, 5])
                n1 = rng.randint(5, 8)
                n2 = rng.randint(4, 7)
                k = 2
                sentence = (
                    f"A {ctx_g.group_noun} of {r} is {ctx_g.verb_choose} from {n1} {ctx_g.a_plural} (including {p1} and {p2}) "
                    f"and {n2} {ctx_g.b_plural}. How many {ctx_g.group_noun}s include at least {k} {ctx_g.b_plural} "
                    f"and do not include both {p1} and {p2}?"
                )
                ans = sum(
                    (math.comb(n1, j) - (math.comb(n1 - 2, j - 2) if j >= 2 else 0)) * math.comb(n2, r - j)
                    for j in range(0, min(n1, r - k) + 1)
                    if k <= r - j <= n2
                )
                return rf"\text{{{sentence}}}", sentence, ans, f"two_const_rival_{ctx_g.context_id}"
            p1, p2 = rng.sample(list(ctx_n.names), 2)
            r = rng.choice([4, 5])
            n1 = rng.randint(5, 8)
            n2 = rng.randint(5, 8)
            k = 2
            sentence = (
                f"A {ctx_g.group_noun} of {r} is {ctx_g.verb_choose} from {n1} {ctx_g.a_plural} (including {p1}) "
                f"and {n2} {ctx_g.b_plural} (including {p2}). How many {ctx_g.group_noun}s include {p1}, "
                f"exclude {p2}, and include at least {k} {ctx_g.b_plural}?"
            )
            ans = sum(
                math.comb(n2 - 1, s) * math.comb(n1 - 1, r - 1 - s)
                for s in range(k, min(r - 1, n2 - 1) + 1)
                if 0 <= r - 1 - s <= n1 - 1
            )
            return rf"\text{{{sentence}}}", sentence, ans, f"two_const_inc_exc_{ctx_g.context_id}"

        if form_id == "comb_geo_collinear_points":
            k = rng.randint(3, 5)
            n = rng.randint(k + 4, k + 9)
            if rng.choice([True, False]):
                sentence = (
                    f"There are {n} points in a plane, of which {k} are collinear and no other three are collinear. "
                    f"How many different triangles can be formed using three of these points as vertices?"
                )
                ans = math.comb(n, 3) - math.comb(k, 3)
                cid = "geo_collinear_triangles"
            else:
                sentence = (
                    f"There are {n} points in a plane, of which {k} lie on the same line and no other three are collinear. "
                    f"How many distinct lines are determined by pairs of these points?"
                )
                ans = math.comb(n, 2) - math.comb(k, 2) + 1
                cid = "geo_collinear_lines"
            return rf"\text{{{sentence}}}", sentence, ans, cid

        if form_id == "comb_geo_parallel_grid_and_lines":
            if rng.choice([True, False]):
                m_lines = rng.randint(4, 8)
                n_lines = rng.randint(4, 8)
                sentence = (
                    f"A family of {m_lines} parallel lines is intersected by another family of {n_lines} parallel lines "
                    f"not parallel to the first. How many parallelograms are formed?"
                )
                ans = math.comb(m_lines, 2) * math.comb(n_lines, 2)
                return rf"\text{{{sentence}}}", sentence, ans, "geo_parallel_grid"
            a = rng.randint(4, 7)
            b = rng.randint(4, 7)
            sentence = (
                f"Two parallel lines have {a} marked points on the first line and {b} marked points on the second line. "
                f"How many triangles can be formed with vertices at three of these points?"
            )
            ans = math.comb(a + b, 3) - math.comb(a, 3) - math.comb(b, 3)
            return rf"\text{{{sentence}}}", sentence, ans, "geo_two_parallel_lines"

        if form_id == "comb_geo_multi_constraint":
            geo_hard = rng.choice(["ngon_no_shared_sides", "three_parallel_lines", "two_collinear_subsets"])
            if geo_hard == "ngon_no_shared_sides":
                n = rng.randint(8, 14)
                poly = _POLYGON_NAMES.get(n)
                shape_desc = f"convex {poly} ({n} sides)" if poly else f"convex {n}-gon"
                sentence = (
                    f"How many triangles can be formed using the vertices of a {shape_desc} "
                    f"that share no sides with the polygon?"
                )
                ans = math.comb(n, 3) - n * (n - 3)
                return rf"\text{{{sentence}}}", sentence, ans, "geo_ngon_no_sides"
            if geo_hard == "three_parallel_lines":
                a = rng.randint(3, 5)
                b = rng.randint(3, 5)
                c = rng.randint(3, 5)
                sentence = (
                    f"Three parallel lines have {a} marked points on the first line, {b} marked points on the second line, "
                    f"and {c} marked points on the third line, with no three points on different lines collinear. "
                    f"How many triangles can be formed using three of these points as vertices?"
                )
                ans = math.comb(a + b + c, 3) - math.comb(a, 3) - math.comb(b, 3) - math.comb(c, 3)
                return rf"\text{{{sentence}}}", sentence, ans, "geo_three_parallel_lines"
            a = rng.randint(3, 5)
            b = rng.randint(3, 5)
            c = rng.randint(2, 5)
            n = a + b + c
            sentence = (
                f"There are {n} points in a plane: {a} lie on one line, {b} lie on a second parallel line, "
                f"and {c} additional points lie off both lines, with no other three points collinear. "
                f"How many different triangles can be formed using three of these points as vertices?"
            )
            ans = math.comb(n, 3) - math.comb(a, 3) - math.comb(b, 3)
            return rf"\text{{{sentence}}}", sentence, ans, "geo_two_collinear_subsets"

        if form_id == "comb_a2_solve_n_then_eval":
            sub = rng.choice(["quad_sym", "tournament", "linear_ratio"])
            if sub == "quad_sym":
                n = rng.randint(6, 13)
                k = math.comb(n, 2)
                r = rng.choice([3, 4])
                style = rng.choice(["c_sub", "binom", "func"])
                t_eq, p_eq = _comb_pair_notation("n", 2, style)
                t_ask, p_ask = _comb_pair_notation("n", r, style)
                return (
                    rf"\text{{If }} {t_eq} = {k}\text{{, find }} {t_ask}.",
                    f"If {p_eq} = {k}, find {p_ask}.",
                    math.comb(n, r),
                    f"a2_solve_n_sym_{style}",
                )
            if sub == "linear_ratio":
                mult = rng.randint(3, 6)
                n = 2 * mult + 1
                r = rng.choice([3, 4])
                style = rng.choice(["c_sub", "binom", "func"])
                t2, p2 = _comb_pair_notation("n", 2, style)
                t1, p1 = _comb_pair_notation("n", 1, style)
                t_ask, p_ask = _comb_pair_notation("n", r, style)
                return (
                    rf"\text{{If }} {t2} = {mult} \cdot {t1}\text{{ for }} n \ge 2\text{{, find }} {t_ask}.",
                    f"If {p2} = {mult} * {p1} for n >= 2, find {p_ask}.",
                    math.comb(n, r),
                    f"a2_solve_n_linear_{style}",
                )
            n = rng.randint(6, 13)
            k = math.comb(n, 2)
            r = rng.choice([3, 4])
            sentence = (
                f"In a round-robin tournament, every pair of teams plays one match, for a total of {k} matches. "
                f"How many different {r}-team groups can be chosen from the teams in the tournament?"
            )
            return rf"\text{{{sentence}}}", sentence, math.comb(n, r), "a2_solve_n_tournament"

        if form_id == "comb_a2_ratio_chain":
            style = rng.choice(["c_sub", "binom", "func"])
            if rng.choice([True, False]):
                mult = rng.randint(2, 4)
                n = 3 * mult + 2
                r_target = rng.choice([4, 5]) if n >= 10 else 4
                t_hi, p_hi = _comb_pair_notation("n", 3, style)
                t_lo, p_lo = _comb_pair_notation("n", 2, style)
                t_ask, p_ask = _comb_pair_notation("n", r_target, style)
                return (
                    rf"\text{{If }} {t_hi} = {mult} \cdot {t_lo}\text{{ for }} n \ge 3\text{{, find }} {t_ask}.",
                    f"If {p_hi} = {mult} * {p_lo} for n >= 3, find {p_ask}.",
                    math.comb(n, r_target),
                    f"a2_ratio_chain_3_2_{style}",
                )
            mult = rng.randint(2, 3)
            n = 4 * mult + 3
            r_target = rng.choice([2, 5])
            t_hi, p_hi = _comb_pair_notation("n", 4, style)
            t_lo, p_lo = _comb_pair_notation("n", 3, style)
            t_ask, p_ask = _comb_pair_notation("n", r_target, style)
            return (
                rf"\text{{If }} {t_hi} = {mult} \cdot {t_lo}\text{{ for }} n \ge 4\text{{, find }} {t_ask}.",
                f"If {p_hi} = {mult} * {p_lo} for n >= 4, find {p_ask}.",
                math.comb(n, r_target),
                f"a2_ratio_chain_4_3_{style}",
            )

        # comb_a2_poly_comb_identity (also safe fallback)
        style = rng.choice(["c_sub", "binom", "func"])
        if rng.choice([True, False]):
            n = rng.randint(6, 12)
            k = math.comb(n, 2) + math.comb(n, 3)
            r_target = rng.choice([4, 5]) if n >= 8 else rng.choice([3, 4])
            t2, p2 = _comb_pair_notation("n", 2, style)
            t3, p3 = _comb_pair_notation("n", 3, style)
            t_ask, p_ask = _comb_pair_notation("n", r_target, style)
            return (
                rf"\text{{If }} {t2} + {t3} = {k}\text{{ for }} n \ge 3\text{{, find }} {t_ask}.",
                f"If {p2} + {p3} = {k} for n >= 3, find {p_ask}.",
                math.comb(n, r_target),
                f"a2_pascal_sum_{style}",
            )
        mult = rng.randint(3, 5)
        n = 3 * mult - 1
        r_target = rng.choice([4, 5]) if n >= 10 else 4
        t_left, p_left = _comb_pair_notation("n + 1", 3, style)
        t_right, p_right = _comb_pair_notation("n", 2, style)
        t_ask, p_ask = _comb_pair_notation("n", r_target, style)
        return (
            rf"\text{{If }} {t_left} = {mult} \cdot {t_right}\text{{ for }} n \ge 3\text{{, find }} {t_ask}.",
            f"If {p_left} = {mult} * {p_right} for n >= 3, find {p_ask}.",
            math.comb(n, r_target),
            f"a2_shifted_ratio_{style}",
        )

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from .form_selector import (
            resolve_rng,
            resolve_skill_policy,
            select_form,
            split_difficulty_budget,
        )

        include_answer = bool(settings.get("include_answer_key", False))
        d = _stats_continuous_d(settings)
        if d is None:
            tier = str(settings.get("difficulty_tier", "medium")).strip().lower()
            d = {"easy": 2.0, "medium": 10.0, "hard": 20.0}.get(tier, 8.0)

        topic_id = str(settings.get("_topic_id") or "").lower()
        if topic_id.startswith("geo_"):
            course = "geo"
            recent_coreqs: tuple[str, ...] = ("geo_counting",)
        elif topic_id.startswith("a2_"):
            course = "a2"
            recent_coreqs = ("a2_algebra_comb",)
        else:
            course = "general"
            recent_coreqs = ()

        rng = resolve_rng(settings, salt=f"combinations:{course}:d={d:.3f}")
        policy = resolve_skill_policy(
            settings,
            default_skills=("combinatorics",),
            recent_coreqs=recent_coreqs,
        )
        split = split_difficulty_budget(
            d,
            rng=rng,
            allow_composition=bool(recent_coreqs),
        )
        form = select_form(
            _COMBINATION_FORMS,
            d=d,
            rng=rng,
            skill_policy=policy,
            settings=settings,
        )
        prompt_latex, prompt_text, total_ways, context_id = self._build_form(
            form.form_id,
            d=d,
            core_d=split.core_d,
            material_d=split.material_d,
            course=course,
            rng=rng,
            settings=settings,
        )
        settings["_last_item_meta"] = {
            "form_id": form.form_id,
            "context_id": context_id,
            "course": course,
            "difficulty_split": split.to_metadata(),
            "skill_relation": form.skill_relation,
            "skill_tags": sorted(form.tags | form.required_skills),
        }
        answer = str(total_ways) if include_answer else None
        return prompt_latex, prompt_text, answer

