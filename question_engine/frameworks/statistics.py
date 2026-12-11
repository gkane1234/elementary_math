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


def _sample_proper_fraction(denom_min: int, denom_max: int) -> Fraction:
    """Sample a reduced proper fraction n/d with denom_min <= d <= denom_max."""
    return random.choice(_proper_fraction_pool(denom_min, denom_max))


def _indef_article_num(n: int) -> str:
    """Return 'an' for numbers pronounced with an initial vowel sound (8, 11, 18, 80-89)."""
    return "an" if n in (8, 11, 18) or 80 <= n <= 89 else "a"


class CompoundIndependentProbabilityFramework(StatisticsFramework):
    """Probability of compound independent or dependent events.

    Partitions symbolic probability-rule topics (``P(A)``, ``P(B | A)``,
    ``P(A and B)``) from narrative word-problem topics (coins, dice, spinners,
    marbles, cards, and real-world scenarios) across 6 distinct difficulty bands
    spanning ``D = 0, 5, 10, 15, 20, 25``.
    """

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def _build_symbolic(self, d: float) -> tuple[str, str, Fraction]:
        if d < 3.0:
            # Band 0 (D=0): minimal 1-step independent multiplication with small denominators 2..5
            p_a = _sample_proper_fraction(2, 5)
            p_b = _sample_proper_fraction(2, 5)
            prompt = (
                f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(B) = {frac_latex(p_b)}"
                f"\\text{{, find }} P(A \\text{{ and }} B)."
            )
            probability = p_a * p_b
            text = f"P(A and B) independent; P(A)={p_a}, P(B)={p_b}"
        elif d < 8.0:
            # Band 1 (D=5): dependent multiplication P(A)P(B|A) & single-complement independent
            scenario = random.choice(["dep_product", "indep_with_complement"])
            if scenario == "dep_product":
                p_a = _sample_proper_fraction(3, 8)
                p_ba = _sample_proper_fraction(3, 8)
                prompt = (
                    f"\\text{{Given }} P(A) = {frac_latex(p_a)} \\text{{ and }} "
                    f"P(B \\mid A) = {frac_latex(p_ba)}\\text{{, find }} P(A \\text{{ and }} B)."
                )
                probability = p_a * p_ba
                text = f"P(A and B) dependent; P(A)={p_a}, P(B|A)={p_ba}"
            else:
                p_a = _sample_proper_fraction(3, 8)
                p_b = _sample_proper_fraction(3, 8)
                if random.choice([True, False]):
                    prompt = (
                        f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                        f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(B) = {frac_latex(p_b)}"
                        f"\\text{{, find }} P(A \\text{{ and not }} B)."
                    )
                    probability = p_a * (Fraction(1, 1) - p_b)
                    text = f"P(A and not B) independent; P(A)={p_a}, P(B)={p_b}"
                else:
                    prompt = (
                        f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                        f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(B) = {frac_latex(p_b)}"
                        f"\\text{{, find }} P(\\text{{not }} A \\text{{ and }} B)."
                    )
                    probability = (Fraction(1, 1) - p_a) * p_b
                    text = f"P(not A and B) independent; P(A)={p_a}, P(B)={p_b}"
        elif d < 13.0:
            # Band 2 (D=10): inverse division (find P(B) / P(B|A)) & double complement P(not A and not B)
            scenario = random.choice([
                "indep_find_missing",
                "dep_find_conditional",
                "indep_neither",
            ])
            if scenario == "indep_find_missing":
                p_a = _sample_proper_fraction(3, 9)
                p_b = _sample_proper_fraction(3, 9)
                p_ab = p_a * p_b
                prompt = (
                    f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(A \\text{{ and }} B) = {frac_latex(p_ab)}"
                    f"\\text{{, find }} P(B)."
                )
                probability = p_b
                text = f"Find P(B) independent; P(A)={p_a}, P(A and B)={p_ab}"
            elif scenario == "dep_find_conditional":
                p_first = _sample_proper_fraction(3, 9)
                p_cond = _sample_proper_fraction(3, 9)
                p_ab = p_first * p_cond
                if random.choice([True, False]):
                    prompt = (
                        f"\\text{{Given }} P(A) = {frac_latex(p_first)} \\text{{ and }} "
                        f"P(A \\text{{ and }} B) = {frac_latex(p_ab)}\\text{{, find }} P(B \\mid A)."
                    )
                    text = f"Find P(B|A); P(A)={p_first}, P(A and B)={p_ab}"
                else:
                    prompt = (
                        f"\\text{{Given }} P(B) = {frac_latex(p_first)} \\text{{ and }} "
                        f"P(A \\text{{ and }} B) = {frac_latex(p_ab)}\\text{{, find }} P(A \\mid B)."
                    )
                    text = f"Find P(A|B); P(B)={p_first}, P(A and B)={p_ab}"
                probability = p_cond
            else:
                p_a = _sample_proper_fraction(4, 10)
                p_b = _sample_proper_fraction(4, 10)
                prompt = (
                    f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)} \\text{{ and }} P(B) = {frac_latex(p_b)}"
                    f"\\text{{, find }} P(\\text{{not }} A \\text{{ and not }} B)."
                )
                probability = (Fraction(1, 1) - p_a) * (Fraction(1, 1) - p_b)
                text = f"P(not A and not B) independent; P(A)={p_a}, P(B)={p_b}"
        elif d < 18.0:
            # Band 3 (D=15): 3-event compound rules & inverse-with-complement
            scenario = random.choice([
                "three_indep_product",
                "dep_chain_three",
                "indep_reverse_complement",
                "dep_complement_conditional",
            ])
            if scenario == "three_indep_product":
                p_a = _sample_proper_fraction(3, 9)
                p_b = _sample_proper_fraction(3, 9)
                p_c = _sample_proper_fraction(3, 9)
                if random.choice([True, False]):
                    prompt = (
                        f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                        f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and }} "
                        f"P(C) = {frac_latex(p_c)}\\text{{, find }} P(A \\text{{ and }} B \\text{{ and }} C)."
                    )
                    probability = p_a * p_b * p_c
                    text = f"P(A and B and C) independent; P(A)={p_a}, P(B)={p_b}, P(C)={p_c}"
                else:
                    prompt = (
                        f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                        f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and }} "
                        f"P(C) = {frac_latex(p_c)}\\text{{, find }} P(A \\text{{ and }} B \\text{{ and not }} C)."
                    )
                    probability = p_a * p_b * (Fraction(1, 1) - p_c)
                    text = f"P(A and B and not C) independent; P(A)={p_a}, P(B)={p_b}, P(C)={p_c}"
            elif scenario == "dep_chain_three":
                p_a = _sample_proper_fraction(3, 9)
                p_ba = _sample_proper_fraction(3, 9)
                p_cab = _sample_proper_fraction(3, 9)
                prompt = (
                    f"\\text{{Given }} P(A) = {frac_latex(p_a)}\\text{{, }} "
                    f"P(B \\mid A) = {frac_latex(p_ba)}\\text{{, and }} "
                    f"P(C \\mid A \\text{{ and }} B) = {frac_latex(p_cab)}"
                    f"\\text{{, find }} P(A \\text{{ and }} B \\text{{ and }} C)."
                )
                probability = p_a * p_ba * p_cab
                text = f"P(A and B and C) chain rule; P(A)={p_a}, P(B|A)={p_ba}, P(C|A and B)={p_cab}"
            elif scenario == "indep_reverse_complement":
                p_a = _sample_proper_fraction(4, 10)
                p_b = _sample_proper_fraction(4, 10)
                if random.choice([True, False]):
                    p_na_b = (Fraction(1, 1) - p_a) * p_b
                    prompt = (
                        f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                        f"P(A) = {frac_latex(p_a)} \\text{{ and }} "
                        f"P(\\text{{not }} A \\text{{ and }} B) = {frac_latex(p_na_b)}"
                        f"\\text{{, find }} P(B)."
                    )
                    text = f"Find P(B) from P(not A and B); P(A)={p_a}, P(not A and B)={p_na_b}"
                else:
                    p_a_nb = p_a * (Fraction(1, 1) - p_b)
                    prompt = (
                        f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                        f"P(A) = {frac_latex(p_a)} \\text{{ and }} "
                        f"P(A \\text{{ and not }} B) = {frac_latex(p_a_nb)}"
                        f"\\text{{, find }} P(B)."
                    )
                    text = f"Find P(B) from P(A and not B); P(A)={p_a}, P(A and not B)={p_a_nb}"
                probability = p_b
            else:
                p_a = _sample_proper_fraction(4, 10)
                p_ba = _sample_proper_fraction(4, 10)
                p_a_nb = p_a * (Fraction(1, 1) - p_ba)
                prompt = (
                    f"\\text{{Given }} P(A) = {frac_latex(p_a)} \\text{{ and }} "
                    f"P(A \\text{{ and not }} B) = {frac_latex(p_a_nb)}"
                    f"\\text{{, find }} P(B \\mid A)."
                )
                probability = p_ba
                text = f"Find P(B|A) from P(A and not B); P(A)={p_a}, P(A and not B)={p_a_nb}"
        elif d < 23.0:
            # Band 4 (D=20): 3-event at-least-one, independent reverse union, 3-event reverse with complement
            scenario = random.choice([
                "indep_at_least_one_three",
                "indep_reverse_union",
                "three_indep_reverse",
            ])
            if scenario == "indep_at_least_one_three":
                p_a = _sample_proper_fraction(3, 9)
                p_b = _sample_proper_fraction(3, 9)
                p_c = _sample_proper_fraction(3, 9)
                prompt = (
                    f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and }} "
                    f"P(C) = {frac_latex(p_c)}\\text{{, find the probability that at least one of }} "
                    f"A\\text{{, }} B\\text{{, or }} C \\text{{ occurs.}}"
                )
                probability = Fraction(1, 1) - (
                    (Fraction(1, 1) - p_a) * (Fraction(1, 1) - p_b) * (Fraction(1, 1) - p_c)
                )
                text = f"P(at least one of A, B, C) independent; P(A)={p_a}, P(B)={p_b}, P(C)={p_c}"
            elif scenario == "indep_reverse_union":
                p_a = _sample_proper_fraction(3, 9)
                p_b = _sample_proper_fraction(3, 9)
                p_union = p_a + p_b - p_a * p_b
                prompt = (
                    f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)} \\text{{ and }} "
                    f"P(A \\text{{ or }} B) = {frac_latex(p_union)}"
                    f"\\text{{, find }} P(B)."
                )
                probability = p_b
                text = f"Find P(B) from independent union; P(A)={p_a}, P(A or B)={p_union}"
            else:
                p_a = _sample_proper_fraction(3, 9)
                p_b = _sample_proper_fraction(3, 9)
                p_c = _sample_proper_fraction(3, 9)
                if random.choice([True, False]):
                    p_ab_nc = p_a * p_b * (Fraction(1, 1) - p_c)
                    prompt = (
                        f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                        f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and }} "
                        f"P(A \\text{{ and }} B \\text{{ and not }} C) = {frac_latex(p_ab_nc)}"
                        f"\\text{{, find }} P(C)."
                    )
                    probability = p_c
                    text = f"Find P(C) from P(A and B and not C); P(A)={p_a}, P(B)={p_b}, P(A and B and not C)={p_ab_nc}"
                else:
                    p_a_nb_c = p_a * (Fraction(1, 1) - p_b) * p_c
                    prompt = (
                        f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                        f"P(A) = {frac_latex(p_a)}\\text{{, }} P(C) = {frac_latex(p_c)}\\text{{, and }} "
                        f"P(A \\text{{ and not }} B \\text{{ and }} C) = {frac_latex(p_a_nb_c)}"
                        f"\\text{{, find }} P(B)."
                    )
                    probability = p_b
                    text = f"Find P(B) from P(A and not B and C); P(A)={p_a}, P(C)={p_c}, P(A and not B and C)={p_a_nb_c}"
        else:
            # Band 5 (D=25): multi-step symbolic synthesis
            scenario = random.choice([
                "indep_reverse_at_least_one_three",
                "total_probability_rule",
                "indep_reverse_exactly_one",
                "dep_chain_three_reverse_complement",
            ])
            if scenario == "indep_reverse_at_least_one_three":
                p_a = _sample_proper_fraction(2, 6)
                p_b = _sample_proper_fraction(2, 6)
                p_c = _sample_proper_fraction(2, 6)
                p_at_least = Fraction(1, 1) - (
                    (Fraction(1, 1) - p_a) * (Fraction(1, 1) - p_b) * (Fraction(1, 1) - p_c)
                )
                prompt = (
                    f"\\text{{Events }} A\\text{{, }} B\\text{{, and }} C \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)}\\text{{, }} P(B) = {frac_latex(p_b)}\\text{{, and the probability that "
                    f"at least one of }} A\\text{{, }} B\\text{{, or }} C \\text{{ occurs is }} {frac_latex(p_at_least)}"
                    f"\\text{{, find }} P(C)."
                )
                probability = p_c
                text = f"Find P(C) from P(at least one of A, B, C)={p_at_least}; P(A)={p_a}, P(B)={p_b}"
            elif scenario == "total_probability_rule":
                p_a = _sample_proper_fraction(3, 8)
                p_ba, p_bna = random.sample(_proper_fraction_pool(3, 8), 2)
                p_b = p_a * p_ba + (Fraction(1, 1) - p_a) * p_bna
                if random.choice([True, False]):
                    prompt = (
                        f"\\text{{Given }} P(A) = {frac_latex(p_a)}\\text{{, }} "
                        f"P(B \\mid A) = {frac_latex(p_ba)}\\text{{, and }} "
                        f"P(B \\mid \\text{{not }} A) = {frac_latex(p_bna)}\\text{{, find }} P(B)."
                    )
                    probability = p_b
                    text = f"Total probability P(B); P(A)={p_a}, P(B|A)={p_ba}, P(B|not A)={p_bna}"
                else:
                    prompt = (
                        f"\\text{{Given }} P(A) = {frac_latex(p_a)}\\text{{, }} "
                        f"P(B \\mid A) = {frac_latex(p_ba)}\\text{{, and }} "
                        f"P(B) = {frac_latex(p_b)}\\text{{, find }} P(B \\mid \\text{{not }} A)."
                    )
                    probability = p_bna
                    text = f"Reverse total probability P(B|not A); P(A)={p_a}, P(B|A)={p_ba}, P(B)={p_b}"
            elif scenario == "indep_reverse_exactly_one":
                # Reduced denom >= 3 guarantees P(A) != 1/2 so 1 - 2*P(A) != 0
                p_a = _sample_proper_fraction(3, 9)
                p_b = _sample_proper_fraction(3, 9)
                p_exact1 = p_a * (Fraction(1, 1) - p_b) + (Fraction(1, 1) - p_a) * p_b
                prompt = (
                    f"\\text{{Events }} A \\text{{ and }} B \\text{{ are independent. If }} "
                    f"P(A) = {frac_latex(p_a)} \\text{{ and the probability that exactly one of }} "
                    f"A \\text{{ or }} B \\text{{ occurs is }} {frac_latex(p_exact1)}"
                    f"\\text{{, find }} P(B)."
                )
                probability = p_b
                text = f"Find P(B) from P(exactly one of A or B)={p_exact1}; P(A)={p_a}"
            else:
                p_a = _sample_proper_fraction(2, 7)
                p_nba = _sample_proper_fraction(2, 7)
                p_ba = Fraction(1, 1) - p_nba
                p_cab = _sample_proper_fraction(2, 7)
                p_ab_nc = p_a * p_ba * (Fraction(1, 1) - p_cab)
                prompt = (
                    f"\\text{{Given }} P(A) = {frac_latex(p_a)}\\text{{, }} "
                    f"P(\\text{{not }} B \\mid A) = {frac_latex(p_nba)}\\text{{, and }} "
                    f"P(A \\text{{ and }} B \\text{{ and not }} C) = {frac_latex(p_ab_nc)}"
                    f"\\text{{, find }} P(C \\mid A \\text{{ and }} B)."
                )
                probability = p_cab
                text = f"Find P(C|A and B) from P(not B|A) and P(A and B and not C)={p_ab_nc}; P(A)={p_a}, P(not B|A)={p_nba}"
        return prompt, text, probability

    def _build_word_problem(self, d: float) -> tuple[str, str, Fraction]:
        if d < 3.0:
            # Band 0 (D=0): introductory 2-stage independent word problems
            scenario = random.choice(["coin_die", "spinner_coin", "marbles_replace"])
            if scenario == "coin_die":
                side = random.choice(["heads", "tails"])
                die_event, die_prob = random.choice([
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
                probability = Fraction(1, 2) * die_prob
                text = f"P({side} and {die_event})"
            elif scenario == "spinner_coin":
                sections = random.choice([4, 5, 6, 8, 10])
                target = random.randint(1, sections)
                side = random.choice(["heads", "tails"])
                art = _indef_article_num(target)
                prompt = (
                    f"\\text{{A fair coin is flipped and a spinner with {sections} equal sections "
                    f"(numbered 1 to {sections}) is spun. "
                    f"What is the probability of getting {side} and spinning {art} {target}?}}"
                )
                probability = Fraction(1, 2) * Fraction(1, sections)
                text = f"P({side} and {target})"
            else:
                red = random.randint(2, 5)
                blue = random.randint(2, 5)
                total = red + blue
                c1, n1 = random.choice([("red", red), ("blue", blue)])
                c2, n2 = random.choice([("red", red), ("blue", blue)])
                ask = (
                    f"drawing {c1} both times"
                    if c1 == c2
                    else f"drawing {c1} first and {c2} second"
                )
                prompt = (
                    f"\\text{{A bag has {red} red and {blue} blue marbles. "
                    f"You draw one marble, replace it, then draw again. "
                    f"What is the probability of {ask}?}}"
                )
                probability = Fraction(n1, total) * Fraction(n2, total)
                text = f"P({c1} and {c2})"
        elif d < 8.0:
            # Band 1 (D=5): richer 2-stage independent word problems (two dice, 2-shot free throws, 3-color with replacement)
            scenario = random.choice(["two_dice", "free_throws_two", "marbles_replace_three"])
            if scenario == "two_dice":
                ev1, p1 = random.choice([
                    ("an even number", Fraction(1, 2)),
                    ("an odd number", Fraction(1, 2)),
                    ("a number greater than 4", Fraction(1, 3)),
                    ("a 5 or 6", Fraction(1, 3)),
                    ("a number less than 5", Fraction(2, 3)),
                    ("a multiple of 3", Fraction(1, 3)),
                ])
                ev2, p2 = random.choice([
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
                probability = p1 * p2
                text = f"P({ev1} and {ev2})"
            elif scenario == "free_throws_two":
                p_hit = _sample_proper_fraction(3, 7)
                q_miss = Fraction(1, 1) - p_hit
                ask_text, probability = random.choice([
                    ("makes both shots", p_hit * p_hit),
                    ("makes the first shot and misses the second", p_hit * q_miss),
                    ("misses the first shot and makes the second", q_miss * p_hit),
                    ("misses both shots", q_miss * q_miss),
                ])
                prompt = (
                    f"\\text{{A basketball player makes each free throw independently with probability }} "
                    f"{frac_latex(p_hit)}\\text{{. If the player takes 2 free throws, "
                    f"what is the probability that the player {ask_text}?}}"
                )
                text = f"P(2 free throws: {ask_text}, p={p_hit})"
            else:
                red = random.randint(2, 5)
                blue = random.randint(2, 5)
                green = random.randint(2, 4)
                total = red + blue + green
                counts = {"red": red, "blue": blue, "green": green}
                c1 = random.choice(["red", "blue", "green"])
                c2 = random.choice(["red", "blue", "green"])
                ask = (
                    f"drawing {c1} both times"
                    if c1 == c2
                    else f"drawing {c1} first and {c2} second"
                )
                prompt = (
                    f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                    f"You draw one marble, replace it, then draw again. "
                    f"What is the probability of {ask}?}}"
                )
                probability = Fraction(counts[c1], total) * Fraction(counts[c2], total)
                text = f"P({c1} then {c2}, with replacement)"
        elif d < 13.0:
            # Band 2 (D=10): 2-stage dependent without replacement & 2-trial at-least-one
            scenario = random.choice([
                "marbles_no_replace",
                "cards_no_replace",
                "batteries_no_replace",
                "at_least_one_two",
            ])
            if scenario == "marbles_no_replace":
                red = random.randint(3, 7)
                blue = random.randint(3, 7)
                green = random.randint(2, 6)
                total = red + blue + green
                counts = {"red": red, "blue": blue, "green": green}
                c1 = random.choice(["red", "blue", "green"])
                c2 = random.choice(["red", "blue", "green"])
                n1 = counts[c1]
                n2 = counts[c2] - (1 if c1 == c2 else 0)
                ask = (
                    f"drawing {c1} both times"
                    if c1 == c2
                    else f"drawing {c1} first and {c2} second"
                )
                prompt = (
                    f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                    f"Two marbles are drawn one at a time without replacement. "
                    f"What is the probability of {ask}?}}"
                )
                probability = Fraction(n1, total) * Fraction(n2, total - 1)
                text = f"P({c1} then {c2}, no replacement)"
            elif scenario == "cards_no_replace":
                card_sub = random.choice([
                    "same_rank",
                    "same_suit",
                    "diff_rank",
                    "diff_suit",
                    "special",
                ])
                if card_sub == "same_rank":
                    _, plural = random.choice(_CARD_RANKS)
                    desc = f"two {plural}"
                    probability = Fraction(4, 52) * Fraction(3, 51)
                elif card_sub == "same_suit":
                    _, plural = random.choice(_CARD_SUITS)
                    desc = f"two {plural}"
                    probability = Fraction(13, 52) * Fraction(12, 51)
                elif card_sub == "diff_rank":
                    (r1_sing, _), (r2_sing, _) = random.sample(_CARD_RANKS, 2)
                    desc = f"{r1_sing} first and {r2_sing} second"
                    probability = Fraction(4, 52) * Fraction(4, 51)
                elif card_sub == "diff_suit":
                    (s1_sing, _), (s2_sing, _) = random.sample(_CARD_SUITS, 2)
                    desc = f"{s1_sing} first and {s2_sing} second"
                    probability = Fraction(13, 52) * Fraction(13, 51)
                else:
                    desc, probability = random.choice([
                        ("two face cards", Fraction(12, 52) * Fraction(11, 51)),
                        ("two red cards", Fraction(26, 52) * Fraction(25, 51)),
                        ("two black cards", Fraction(26, 52) * Fraction(25, 51)),
                        ("a face card first and an ace second", Fraction(12, 52) * Fraction(4, 51)),
                    ])
                prompt = (
                    f"\\text{{Two cards are drawn one at a time without replacement from a standard 52-card deck. "
                    f"What is the probability of drawing {desc}?}}"
                )
                text = f"P({desc}, no replacement)"
            elif scenario == "batteries_no_replace":
                working = random.randint(4, 9)
                dead = random.randint(2, 6)
                total = working + dead
                case = random.choice(["both_working", "both_dead", "working_then_dead", "dead_then_working"])
                if case == "both_working":
                    ask_text = "both batteries are working"
                    probability = Fraction(working, total) * Fraction(working - 1, total - 1)
                elif case == "both_dead":
                    ask_text = "both batteries are dead"
                    probability = Fraction(dead, total) * Fraction(dead - 1, total - 1)
                elif case == "working_then_dead":
                    ask_text = "the first battery is working and the second is dead"
                    probability = Fraction(working, total) * Fraction(dead, total - 1)
                else:
                    ask_text = "the first battery is dead and the second is working"
                    probability = Fraction(dead, total) * Fraction(working, total - 1)
                prompt = (
                    f"\\text{{A box contains {working} working batteries and {dead} dead batteries. "
                    f"Two batteries are selected one at a time without replacement. "
                    f"What is the probability that {ask_text}?}}"
                )
                text = f"P({ask_text}, {working} working, {dead} dead)"
            else:
                sub = random.choice(["die", "spinner", "trials"])
                if sub == "die":
                    target = random.randint(1, 6)
                    prompt = (
                        f"\\text{{A fair six-sided die is rolled 2 times. "
                        f"What is the probability of rolling at least one {target}?}}"
                    )
                    probability = Fraction(1, 1) - Fraction(5, 6) ** 2
                    text = f"P(at least one {target} in 2 rolls)"
                elif sub == "spinner":
                    sections = random.choice([4, 5, 6, 8])
                    target = random.randint(1, sections)
                    prompt = (
                        f"\\text{{A spinner with {sections} equal sections numbered 1 through {sections} "
                        f"is spun 2 times. What is the probability of landing on {target} at least once?}}"
                    )
                    probability = Fraction(1, 1) - Fraction(sections - 1, sections) ** 2
                    text = f"P(at least one {target} in 2 spins)"
                else:
                    p_hit = _sample_proper_fraction(3, 6)
                    if random.choice([True, False]):
                        prompt = (
                            f"\\text{{An archer hits the target independently with probability }} "
                            f"{frac_latex(p_hit)} \\text{{ on each shot. If the archer takes 2 shots, "
                            f"what is the probability of hitting the target at least once?}}"
                        )
                        text = f"P(at least one hit in 2 shots, p={p_hit})"
                    else:
                        prompt = (
                            f"\\text{{A basketball player makes each free throw independently with probability }} "
                            f"{frac_latex(p_hit)}\\text{{. If the player takes 2 free throws, "
                            f"what is the probability of making at least one?}}"
                        )
                        text = f"P(at least one free throw in 2 attempts, p={p_hit})"
                    probability = Fraction(1, 1) - (Fraction(1, 1) - p_hit) ** 2
        elif d < 18.0:
            # Band 3 (D=15): 3-stage ordered without replacement, independent + 2-draw dependent hybrid, 3-shot mixed, 3-trial at-least-one
            scenario = random.choice([
                "three_no_replace",
                "indep_plus_two_dep",
                "free_throws_three_mixed",
                "at_least_one_three",
            ])
            if scenario == "three_no_replace":
                red = random.randint(4, 8)
                blue = random.randint(4, 8)
                green = random.randint(3, 6)
                total = red + blue + green
                counts = {"red": red, "blue": blue, "green": green}
                sub = random.choice(["all_same", "all_distinct", "two_then_one", "one_then_two"])
                if sub == "all_same":
                    c = random.choice(["red", "blue", "green"])
                    n = counts[c]
                    prompt = (
                        f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                        f"Three marbles are drawn in order without replacement. "
                        f"What is the probability that all three are {c}?}}"
                    )
                    probability = (
                        Fraction(n, total)
                        * Fraction(n - 1, total - 1)
                        * Fraction(n - 2, total - 2)
                    )
                    text = f"P(3 {c} without replacement)"
                elif sub == "all_distinct":
                    c1, c2, c3 = random.sample(["red", "blue", "green"], 3)
                    prompt = (
                        f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                        f"Three marbles are drawn in order without replacement. "
                        f"What is the probability of drawing {c1} first, {c2} second, and {c3} third?}}"
                    )
                    probability = (
                        Fraction(counts[c1], total)
                        * Fraction(counts[c2], total - 1)
                        * Fraction(counts[c3], total - 2)
                    )
                    text = f"P({c1}, {c2}, {c3} without replacement)"
                elif sub == "two_then_one":
                    c1, c2 = random.sample(["red", "blue", "green"], 2)
                    n1, n2 = counts[c1], counts[c2]
                    prompt = (
                        f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                        f"Three marbles are drawn in order without replacement. "
                        f"What is the probability that the first two are {c1} and the third is {c2}?}}"
                    )
                    probability = (
                        Fraction(n1, total)
                        * Fraction(n1 - 1, total - 1)
                        * Fraction(n2, total - 2)
                    )
                    text = f"P({c1}, {c1}, {c2} without replacement)"
                else:
                    c1, c2 = random.sample(["red", "blue", "green"], 2)
                    n1, n2 = counts[c1], counts[c2]
                    prompt = (
                        f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                        f"Three marbles are drawn in order without replacement. "
                        f"What is the probability that the first is {c1} and the last two are {c2}?}}"
                    )
                    probability = (
                        Fraction(n1, total)
                        * Fraction(n2, total - 1)
                        * Fraction(n2 - 1, total - 2)
                    )
                    text = f"P({c1}, {c2}, {c2} without replacement)"
            elif scenario == "indep_plus_two_dep":
                if random.choice([True, False]):
                    die_ev, die_p = random.choice([
                        ("a number greater than 4", Fraction(2, 6)),
                        ("an even number", Fraction(3, 6)),
                        ("an odd number", Fraction(3, 6)),
                        ("a multiple of 3", Fraction(2, 6)),
                        ("a number less than 3", Fraction(2, 6)),
                        ("a number greater than 2", Fraction(4, 6)),
                    ])
                    red = random.randint(3, 7)
                    blue = random.randint(3, 7)
                    green = random.randint(2, 6)
                    total = red + blue + green
                    counts = {"red": red, "blue": blue, "green": green}
                    c1 = random.choice(["red", "blue", "green"])
                    c2 = random.choice(["red", "blue", "green"])
                    n1 = counts[c1]
                    n2 = counts[c2] - (1 if c1 == c2 else 0)
                    marble_ask = (
                        f"{c1} both times"
                        if c1 == c2
                        else f"{c1} first and {c2} second"
                    )
                    prompt = (
                        f"\\text{{A fair six-sided die is rolled, and two marbles are drawn one at a time without replacement "
                        f"from a bag containing {red} red, {blue} blue, and {green} green marbles. "
                        f"What is the probability of rolling {die_ev} and drawing {marble_ask}?}}"
                    )
                    probability = die_p * Fraction(n1, total) * Fraction(n2, total - 1)
                    text = f"P(die {die_ev} and marbles {c1}, {c2} without replacement)"
                else:
                    sections = random.choice([5, 6, 8, 10])
                    spin_ev, spin_p = random.choice([
                        ("a 1", Fraction(1, sections)),
                        ("an odd number", Fraction((sections + 1) // 2, sections)),
                        ("a number at most 2", Fraction(2, sections)),
                        ("an even number", Fraction(sections // 2, sections)),
                    ])
                    card_sub = random.choice(["same_rank", "same_suit", "diff_rank", "special"])
                    if card_sub == "same_rank":
                        _, plural = random.choice(_CARD_RANKS)
                        card_desc = f"two {plural}"
                        card_prob = Fraction(4, 52) * Fraction(3, 51)
                    elif card_sub == "same_suit":
                        _, plural = random.choice(_CARD_SUITS)
                        card_desc = f"two {plural}"
                        card_prob = Fraction(13, 52) * Fraction(12, 51)
                    elif card_sub == "diff_rank":
                        (r1_sing, _), (r2_sing, _) = random.sample(_CARD_RANKS, 2)
                        card_desc = f"{r1_sing} first and {r2_sing} second"
                        card_prob = Fraction(4, 52) * Fraction(4, 51)
                    else:
                        card_desc, card_prob = random.choice([
                            ("two face cards", Fraction(12, 52) * Fraction(11, 51)),
                            ("a face card first and an ace second", Fraction(12, 52) * Fraction(4, 51)),
                        ])
                    prompt = (
                        f"\\text{{A spinner with {sections} equal sections (numbered 1 to {sections}) is spun, "
                        f"and two cards are drawn one at a time without replacement from a standard 52-card deck. "
                        f"What is the probability of spinning {spin_ev} and drawing {card_desc}?}}"
                    )
                    probability = spin_p * card_prob
                    text = f"P(spin {spin_ev} and cards {card_desc} without replacement)"
            elif scenario == "free_throws_three_mixed":
                p_hit = _sample_proper_fraction(3, 7)
                q_miss = Fraction(1, 1) - p_hit
                ask_text, probability = random.choice([
                    ("makes the first two shots and misses the third", p_hit * p_hit * q_miss),
                    ("makes the first shot and misses the next two", p_hit * q_miss * q_miss),
                    ("misses the first shot and makes the next two", q_miss * p_hit * p_hit),
                ])
                prompt = (
                    f"\\text{{A basketball player makes each free throw independently with probability }} "
                    f"{frac_latex(p_hit)}\\text{{. If the player takes 3 free throws, "
                    f"what is the probability that the player {ask_text}?}}"
                )
                text = f"P(3 free throws: {ask_text}, p={p_hit})"
            else:
                sub = random.choice(["die", "spinner", "trials"])
                if sub == "die":
                    target = random.randint(1, 6)
                    prompt = (
                        f"\\text{{A fair six-sided die is rolled 3 times. "
                        f"What is the probability of rolling at least one {target}?}}"
                    )
                    probability = Fraction(1, 1) - Fraction(5, 6) ** 3
                    text = f"P(at least one {target} in 3 rolls)"
                elif sub == "spinner":
                    sections = random.choice([4, 5, 6, 8])
                    target = random.randint(1, sections)
                    prompt = (
                        f"\\text{{A spinner with {sections} equal sections numbered 1 through {sections} "
                        f"is spun 3 times. What is the probability of landing on {target} at least once?}}"
                    )
                    probability = Fraction(1, 1) - Fraction(sections - 1, sections) ** 3
                    text = f"P(at least one {target} in 3 spins)"
                else:
                    p_hit = _sample_proper_fraction(3, 6)
                    if random.choice([True, False]):
                        prompt = (
                            f"\\text{{An archer hits the target independently with probability }} "
                            f"{frac_latex(p_hit)} \\text{{ on each shot. If the archer takes 3 shots, "
                            f"what is the probability of hitting the target at least once?}}"
                        )
                        text = f"P(at least one hit in 3 shots, p={p_hit})"
                    else:
                        prompt = (
                            f"\\text{{A basketball player makes each free throw independently with probability }} "
                            f"{frac_latex(p_hit)}\\text{{. If the player takes 3 free throws, "
                            f"what is the probability of making at least one?}}"
                        )
                        text = f"P(at least one free throw in 3 attempts, p={p_hit})"
                    probability = Fraction(1, 1) - (Fraction(1, 1) - p_hit) ** 3
        elif d < 23.0:
            # Band 4 (D=20): hard 3-card without replacement, 4-trial at-least-one, at-least-one without replacement, 2-draw same color
            scenario = random.choice([
                "three_cards_no_replace",
                "at_least_one_four",
                "at_least_one_no_replace",
                "same_color_two_no_replace",
            ])
            if scenario == "three_cards_no_replace":
                card_sub = random.choice([
                    "three_suit",
                    "three_rank",
                    "two_then_one_rank",
                    "three_face",
                    "three_diff_ranks",
                    "two_face_then_ace",
                ])
                if card_sub == "three_suit":
                    _, plural = random.choice(_CARD_SUITS)
                    desc = f"three {plural}"
                    probability = Fraction(13, 52) * Fraction(12, 51) * Fraction(11, 50)
                elif card_sub == "three_rank":
                    _, plural = random.choice(_CARD_RANKS)
                    desc = f"three {plural}"
                    probability = Fraction(4, 52) * Fraction(3, 51) * Fraction(2, 50)
                elif card_sub == "two_then_one_rank":
                    (_, r1_plural), (r2_sing, _) = random.sample(_CARD_RANKS, 2)
                    desc = f"two {r1_plural} followed by {r2_sing}"
                    probability = Fraction(4, 52) * Fraction(3, 51) * Fraction(4, 50)
                elif card_sub == "three_face":
                    desc = "three face cards"
                    probability = Fraction(12, 52) * Fraction(11, 51) * Fraction(10, 50)
                elif card_sub == "three_diff_ranks":
                    (r1_sing, _), (r2_sing, _), (r3_sing, _) = random.sample(_CARD_RANKS, 3)
                    desc = f"{r1_sing} first, {r2_sing} second, and {r3_sing} third"
                    probability = Fraction(4, 52) * Fraction(4, 51) * Fraction(4, 50)
                else:
                    desc = "two face cards followed by an ace"
                    probability = Fraction(12, 52) * Fraction(11, 51) * Fraction(4, 50)
                prompt = (
                    f"\\text{{Three cards are drawn one at a time without replacement from a standard 52-card deck. "
                    f"What is the probability of drawing {desc}?}}"
                )
                text = f"P({desc}, no replacement)"
            elif scenario == "at_least_one_four":
                sub = random.choice(["die", "spinner", "trials"])
                if sub == "die":
                    target = random.randint(1, 6)
                    prompt = (
                        f"\\text{{A fair six-sided die is rolled 4 times. "
                        f"What is the probability of rolling at least one {target}?}}"
                    )
                    probability = Fraction(1, 1) - Fraction(5, 6) ** 4
                    text = f"P(at least one {target} in 4 rolls)"
                elif sub == "spinner":
                    sections = random.choice([5, 6, 7, 8])
                    target = random.randint(1, sections)
                    prompt = (
                        f"\\text{{A spinner with {sections} equal sections numbered 1 through {sections} "
                        f"is spun 4 times. What is the probability of landing on {target} at least once?}}"
                    )
                    probability = Fraction(1, 1) - Fraction(sections - 1, sections) ** 4
                    text = f"P(at least one {target} in 4 spins)"
                else:
                    p_hit = _sample_proper_fraction(4, 7)
                    if random.choice([True, False]):
                        prompt = (
                            f"\\text{{An archer hits the target independently with probability }} "
                            f"{frac_latex(p_hit)} \\text{{ on each shot. If the archer takes 4 shots, "
                            f"what is the probability of hitting the target at least once?}}"
                        )
                        text = f"P(at least one hit in 4 shots, p={p_hit})"
                    else:
                        prompt = (
                            f"\\text{{A basketball player makes each free throw independently with probability }} "
                            f"{frac_latex(p_hit)}\\text{{. If the player takes 4 free throws, "
                            f"what is the probability of making at least one?}}"
                        )
                        text = f"P(at least one free throw in 4 attempts, p={p_hit})"
                    probability = Fraction(1, 1) - (Fraction(1, 1) - p_hit) ** 4
            elif scenario == "at_least_one_no_replace":
                if random.choice([True, False]):
                    red = random.randint(3, 6)
                    blue = random.randint(3, 6)
                    green = random.randint(3, 6)
                    total = red + blue + green
                    counts = {"red": red, "blue": blue, "green": green}
                    target_c = random.choice(["red", "blue", "green"])
                    other = total - counts[target_c]
                    prompt = (
                        f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                        f"Three marbles are drawn without replacement. "
                        f"What is the probability of drawing at least one {target_c} marble?}}"
                    )
                    probability = Fraction(1, 1) - (
                        Fraction(other, total)
                        * Fraction(other - 1, total - 1)
                        * Fraction(other - 2, total - 2)
                    )
                    text = f"P(at least one {target_c} in 3 draws without replacement)"
                else:
                    working = random.randint(5, 9)
                    dead = random.randint(3, 6)
                    total = working + dead
                    prompt = (
                        f"\\text{{A box contains {working} working batteries and {dead} dead batteries. "
                        f"Three batteries are selected without replacement. "
                        f"What is the probability that at least one of the three batteries is dead?}}"
                    )
                    probability = Fraction(1, 1) - (
                        Fraction(working, total)
                        * Fraction(working - 1, total - 1)
                        * Fraction(working - 2, total - 2)
                    )
                    text = f"P(at least one dead battery in 3 draws, {working} working, {dead} dead)"
            else:
                red = random.randint(3, 7)
                blue = random.randint(3, 7)
                green = random.randint(3, 6)
                total = red + blue + green
                prompt = (
                    f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                    f"Two marbles are drawn without replacement. "
                    f"What is the probability that both marbles are the same color?}}"
                )
                probability = Fraction(
                    red * (red - 1) + blue * (blue - 1) + green * (green - 1),
                    total * (total - 1),
                )
                text = "P(both same color without replacement)"
        else:
            # Band 5 (D=25): 3-marble multi-branch without replacement, 4 draws without replacement, total-probability narratives
            scenario = random.choice([
                "same_color_three_no_replace",
                "exactly_one_three_draws_no_replace",
                "four_no_replace",
                "total_prob_word_problem",
            ])
            if scenario == "same_color_three_no_replace":
                red = random.randint(3, 7)
                blue = random.randint(3, 7)
                green = random.randint(3, 6)
                total = red + blue + green
                prompt = (
                    f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                    f"Three marbles are drawn without replacement. "
                    f"What is the probability that all three marbles are the same color?}}"
                )
                num = (
                    red * (red - 1) * (red - 2)
                    + blue * (blue - 1) * (blue - 2)
                    + green * (green - 1) * (green - 2)
                )
                probability = Fraction(num, total * (total - 1) * (total - 2))
                text = "P(all three same color without replacement)"
            elif scenario == "exactly_one_three_draws_no_replace":
                red = random.randint(3, 6)
                blue = random.randint(3, 6)
                green = random.randint(3, 6)
                total = red + blue + green
                counts = {"red": red, "blue": blue, "green": green}
                target_c = random.choice(["red", "blue", "green"])
                k = counts[target_c]
                other = total - k
                prompt = (
                    f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                    f"Three marbles are drawn without replacement. "
                    f"What is the probability that exactly one of the three marbles is {target_c}?}}"
                )
                probability = (
                    Fraction(3, 1)
                    * Fraction(k, total)
                    * Fraction(other, total - 1)
                    * Fraction(other - 1, total - 2)
                )
                text = f"P(exactly one {target_c} in 3 draws without replacement)"
            elif scenario == "four_no_replace":
                red = random.randint(4, 8)
                blue = random.randint(4, 8)
                green = random.randint(4, 6)
                total = red + blue + green
                counts = {"red": red, "blue": blue, "green": green}
                if random.choice([True, False]):
                    c = random.choice(["red", "blue", "green"])
                    n = counts[c]
                    prompt = (
                        f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                        f"Four marbles are drawn in order without replacement. "
                        f"What is the probability that all four are {c}?}}"
                    )
                    probability = (
                        Fraction(n, total)
                        * Fraction(n - 1, total - 1)
                        * Fraction(n - 2, total - 2)
                        * Fraction(n - 3, total - 3)
                    )
                    text = f"P(4 {c} without replacement)"
                else:
                    c1, c2 = random.sample(["red", "blue", "green"], 2)
                    n1, n2 = counts[c1], counts[c2]
                    prompt = (
                        f"\\text{{A bag has {red} red, {blue} blue, and {green} green marbles. "
                        f"Four marbles are drawn in order without replacement. "
                        f"What is the probability that the first two are {c1} and the last two are {c2}?}}"
                    )
                    probability = (
                        Fraction(n1, total)
                        * Fraction(n1 - 1, total - 1)
                        * Fraction(n2, total - 2)
                        * Fraction(n2 - 1, total - 3)
                    )
                    text = f"P({c1}, {c1}, {c2}, {c2} without replacement)"
            else:
                sub = random.choice(["machines", "weather", "transfer"])
                if sub == "machines":
                    p_a = _sample_proper_fraction(3, 7)
                    d_a, d_b = random.sample(_DEFECTIVE_RATE_POOL, 2)
                    prompt = (
                        f"\\text{{A factory uses two machines. Machine A produces }} {frac_latex(p_a)} "
                        f"\\text{{ of all items and Machine B produces the rest. Machine A has a defective rate of }} "
                        f"{frac_latex(d_a)}\\text{{, and Machine B has a defective rate of }} {frac_latex(d_b)}"
                        f"\\text{{. If one item is selected at random, what is the probability that it is defective?}}"
                    )
                    probability = p_a * d_a + (Fraction(1, 1) - p_a) * d_b
                    text = f"Total probability defective item; P(A)={p_a}, dA={d_a}, dB={d_b}"
                elif sub == "weather":
                    p_rain = _sample_proper_fraction(3, 7)
                    low_pool = [f for f in _proper_fraction_pool(3, 10) if f <= Fraction(1, 3)]
                    high_pool = [
                        f for f in _proper_fraction_pool(2, 8)
                        if Fraction(1, 2) <= f <= Fraction(5, 6)
                    ]
                    r_lo = random.choice(low_pool)
                    r_hi = random.choice(high_pool)
                    prompt = (
                        f"\\text{{The probability that it rains today is }} {frac_latex(p_rain)}"
                        f"\\text{{. If it rains, a commuter is late with probability }} {frac_latex(r_hi)}"
                        f"\\text{{; if it does not rain, the commuter is late with probability }} {frac_latex(r_lo)}"
                        f"\\text{{. What is the probability that the commuter is late today?}}"
                    )
                    probability = p_rain * r_hi + (Fraction(1, 1) - p_rain) * r_lo
                    text = f"Total probability commuter late; P(rain)={p_rain}, P(late|rain)={r_hi}, P(late|dry)={r_lo}"
                else:
                    asym_bags = [(r, b) for r in range(2, 7) for b in range(2, 7) if r != b]
                    r1, b1 = random.choice(asym_bags)
                    r2, b2 = random.choice(asym_bags)
                    prompt = (
                        f"\\text{{Bag 1 has {r1} red and {b1} blue marbles, and Bag 2 has {r2} red and {b2} blue marbles. "
                        f"One marble is drawn at random from Bag 1 and placed into Bag 2, and then one marble is drawn "
                        f"at random from Bag 2. What is the probability that the marble drawn from Bag 2 is red?}}"
                    )
                    probability = (
                        Fraction(r1, r1 + b1) * Fraction(r2 + 1, r2 + b2 + 1)
                        + Fraction(b1, r1 + b1) * Fraction(r2, r2 + b2 + 1)
                    )
                    text = f"Two-bag marble transfer; Bag1=({r1}R,{b1}B), Bag2=({r2}R,{b2}B)"
        return prompt, text, probability

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        include_answer = bool(settings.get("include_answer_key", False))
        d = _stats_continuous_d(settings)
        if d is None:
            tier = str(settings.get("difficulty_tier", "medium")).strip().lower()
            d = {"easy": 1.0, "medium": 10.0, "hard": 20.0}.get(tier, 8.0)

        mode = _compound_probability_mode(settings)
        if mode == "word_problems":
            prompt, text, probability = self._build_word_problem(d)
        else:
            prompt, text, probability = self._build_symbolic(d)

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
        mode = str(settings.get("mode", "word_problems")).strip().lower()
        d = _stats_continuous_d(settings)
        if d is None:
            tier = str(settings.get("difficulty_tier", "medium")).strip().lower()
            d = {"easy": 2.0, "medium": 10.0, "hard": 20.0}.get(tier, 8.0)

        if mode == "symbolic":
            prompt, text, probability = self._build_symbolic_prompt(d)
        else:
            prompt, text, probability = self._build_word_problem_prompt(d)

        answer = _format_probability(probability, settings) if include_answer else None
        return prompt, text, answer

    def _build_symbolic_prompt(self, d: float) -> tuple[str, str, Fraction]:
        if d < 6.0:
            denom = random.choice([8, 9, 10, 12, 15, 16, 20])
            a_num = random.randint(1, denom // 2)
            b_num = random.randint(1, denom - a_num - 1)
            pa = Fraction(a_num, denom)
            pb = Fraction(b_num, denom)
            probability = pa + pb
            prompt = (
                f"\\text{{Events }} A \\text{{ and }} B \\text{{ are mutually exclusive, with }} "
                f"P(A) = {frac_latex(pa)} \\text{{ and }} P(B) = {frac_latex(pb)}. "
                f"\\text{{ Find }} P(A \\text{{ or }} B)."
            )
            return prompt, "P(A or B) mutually exclusive", probability
        elif d < 14.0:
            if random.choice([True, False]):
                denom = random.choice([12, 15, 16, 18, 20, 24])
                both = random.randint(1, max(2, denom // 6))
                only_a = random.randint(1, max(2, denom // 3))
                only_b = random.randint(1, max(2, denom // 3))
                while only_a + only_b + both >= denom:
                    only_a = max(1, only_a - 1)
                    only_b = max(1, only_b - 1)
                pa = Fraction(only_a + both, denom)
                pb = Fraction(only_b + both, denom)
                p_both = Fraction(both, denom)
                probability = pa + pb - p_both
                prompt = (
                    f"\\text{{Given }} P(A) = {frac_latex(pa)}, \\; P(B) = {frac_latex(pb)}, "
                    f"\\text{{ and }} P(A \\text{{ and }} B) = {frac_latex(p_both)}, "
                    f"\\text{{ find }} P(A \\text{{ or }} B)."
                )
                return prompt, "P(A or B) overlapping", probability
            else:
                n_max = random.choice([12, 15, 18, 20])
                a_div, b_div = random.choice([(2, 3), (2, 5), (3, 4), (3, 5)])
                favorable = sum(
                    1 for k in range(1, n_max + 1) if k % a_div == 0 or k % b_div == 0
                )
                prompt = (
                    f"\\text{{An integer is chosen at random from }} 1 \\text{{ to }} {n_max}. "
                    f"\\text{{ What is the probability that it is divisible by }} {a_div} "
                    f"\\text{{ or divisible by }} {b_div}?"
                )
                return prompt, f"P(div by {a_div} or {b_div})", Fraction(favorable, n_max)
        else:
            if random.choice([True, False]):
                denom = random.choice([20, 24, 30, 36, 40])
                both = random.randint(2, denom // 5)
                only_a = random.randint(3, denom // 3)
                only_b = random.randint(3, denom // 3)
                while only_a + only_b + both >= denom:
                    only_a = max(2, only_a - 1)
                    only_b = max(2, only_b - 1)
                pa = Fraction(only_a + both, denom)
                pb = Fraction(only_b + both, denom)
                p_union = Fraction(only_a + only_b + both, denom)
                if random.choice([True, False]):
                    probability = Fraction(both, denom)
                    prompt = (
                        f"\\text{{Given }} P(A) = {frac_latex(pa)}, \\; P(B) = {frac_latex(pb)}, "
                        f"\\text{{ and }} P(A \\text{{ or }} B) = {frac_latex(p_union)}, "
                        f"\\text{{ find }} P(A \\text{{ and }} B)."
                    )
                    return prompt, "P(A and B) from union", probability
                else:
                    p_both = Fraction(both, denom)
                    probability = 1 - p_union
                    prompt = (
                        f"\\text{{Given }} P(A) = {frac_latex(pa)}, \\; P(B) = {frac_latex(pb)}, "
                        f"\\text{{ and }} P(A \\text{{ and }} B) = {frac_latex(p_both)}, "
                        f"\\text{{ find }} P(\\text{{neither }} A \\text{{ nor }} B)."
                    )
                    return prompt, "P(neither A nor B)", probability
            else:
                n_max = random.choice([24, 30, 36, 40, 48])
                a_div, b_div = random.choice([(2, 3), (3, 4), (3, 5), (4, 6)])
                favorable = sum(
                    1 for k in range(1, n_max + 1) if k % a_div == 0 or k % b_div == 0
                )
                if random.choice([True, False]):
                    prompt = (
                        f"\\text{{An integer is chosen at random from }} 1 \\text{{ to }} {n_max}. "
                        f"\\text{{ What is the probability that it is a multiple of }} {a_div} "
                        f"\\text{{ or a multiple of }} {b_div}?"
                    )
                    return prompt, f"P(mult {a_div} or {b_div})", Fraction(favorable, n_max)
                else:
                    prompt = (
                        f"\\text{{An integer is chosen at random from }} 1 \\text{{ to }} {n_max}. "
                        f"\\text{{ What is the probability that it is neither a multiple of }} {a_div} "
                        f"\\text{{ nor a multiple of }} {b_div}?"
                    )
                    return prompt, f"P(neither mult {a_div} nor {b_div})", Fraction(n_max - favorable, n_max)

    def _build_word_problem_prompt(self, d: float) -> tuple[str, str, Fraction]:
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
            return prompt, f"P({color_a} or {color_b})", Fraction(favorable, total)
        elif d < 14.0:
            suit = random.choice(["heart", "diamond", "club", "spade"])
            rank_label, rank_total, overlap = random.choice([
                ("king", 4, 1),
                ("queen", 4, 1),
                ("ace", 4, 1),
                ("face card", 12, 3),
            ])
            article = "an" if rank_label == "ace" else "a"
            prompt = (
                f"\\text{{One card is drawn from a standard 52-card deck. "
                f"What is the probability of drawing a {suit} or {article} {rank_label}?}}"
            )
            return prompt, f"P({suit} or {rank_label})", Fraction(13 + rank_total - overlap, 52)
        else:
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
                return prompt, "P(neither)", Fraction(total - (count_a + count_b - both), total)
            else:
                prompt = (
                    f"\\text{{In a class of {total} students, {count_a} play soccer, "
                    f"{count_b} play basketball, and {both} play both sports. "
                    f"If one student is selected at random, what is the probability they play soccer or basketball?}}"
                )
                return prompt, "P(soccer or basketball)", Fraction(count_a + count_b - both, total)
