"""Small self-contained SVG figures for Grade 6 visual models."""

from __future__ import annotations

import math
import re
from xml.sax.saxutils import escape


def _svg(inner: str, width: int = 360, height: int = 220) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img"><rect width="100%" height="100%" '
        f'fill="#fff"/>{inner}</svg>'
    )


def area_model_svg(
    left: str,
    right_a: str,
    right_b: str,
    *,
    split: str = "vertical",
    orientation: str = "standard",
) -> str:
    """Rectangle split to model ``left(right_a + right_b)`` (or decimal product).

    ``split``: ``vertical`` (side-by-side cells) or ``horizontal`` (stacked).
    ``orientation``: ``flipped`` swaps the factor labels' sides.
    """
    if orientation == "flipped":
        right_a, right_b = right_b, right_a
    if split == "horizontal":
        return _svg(
            '<rect x="70" y="40" width="220" height="140" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
            '<rect x="70" y="40" width="220" height="70" fill="#bfdbfe" stroke="#1e3a8a" stroke-width="2"/>'
            '<line x1="70" y1="110" x2="290" y2="110" stroke="#1e3a8a" stroke-width="2"/>'
            f'<text x="40" y="115" text-anchor="middle" font-size="18">{escape(left)}</text>'
            f'<text x="180" y="82" text-anchor="middle" font-size="17">{escape(right_a)}</text>'
            f'<text x="180" y="152" text-anchor="middle" font-size="17">{escape(right_b)}</text>'
        )
    return _svg(
        '<rect x="50" y="55" width="250" height="110" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        '<rect x="50" y="55" width="125" height="110" fill="#bfdbfe" stroke="#1e3a8a" stroke-width="2"/>'
        '<line x1="175" y1="55" x2="175" y2="165" stroke="#1e3a8a" stroke-width="2"/>'
        f'<text x="34" y="115" text-anchor="middle" font-size="18">{escape(left)}</text>'
        f'<text x="112" y="188" text-anchor="middle" font-size="17">{escape(right_a)}</text>'
        f'<text x="238" y="188" text-anchor="middle" font-size="17">{escape(right_b)}</text>'
    )


def decimal_place_value_svg(
    a: str,
    b: str,
    *,
    op: str = "+",
    title: str | None = None,
) -> str:
    """Place-value column chart for decimal add/subtract (textbook diagram)."""

    def _split(s: str) -> tuple[str, str]:
        body = str(s).strip().lstrip("+")
        if "." in body:
            whole, frac = body.split(".", 1)
        else:
            whole, frac = body, ""
        return (whole or "0"), frac

    aw, af = _split(a)
    bw, bf = _split(b)
    max_frac = max(len(af), len(bf), 1)
    max_whole = max(len(aw), len(bw), 1)
    af = af.ljust(max_frac, "0")
    bf = bf.ljust(max_frac, "0")
    aw = aw.rjust(max_whole, "0")
    bw = bw.rjust(max_whole, "0")

    cell_w, cell_h = 28, 34
    ox, oy = 52, 72
    n_cols = max_whole + 1 + max_frac
    width = ox * 2 + n_cols * cell_w

    place_names: list[str] = []
    for i in range(max_whole - 1, -1, -1):
        place_names.append({0: "ones", 1: "tens", 2: "hundreds"}.get(i, f"10^{i}"))
    place_names.append(".")
    frac_names = ("tenths", "hundredths", "thousandths", "10^-4")
    for i in range(max_frac):
        place_names.append(frac_names[i] if i < len(frac_names) else f"10^-{i + 1}")

    header_els = []
    for i, name in enumerate(place_names):
        if name == ".":
            continue
        cx = ox + i * cell_w + cell_w / 2
        header_els.append(
            f'<text x="{cx:.1f}" y="{oy - 18}" text-anchor="middle" font-size="9" '
            f'fill="#4b5563">{escape(name)}</text>'
        )

    def _row(digits_whole: str, frac: str, y: float, op_ch: str | None = None) -> str:
        parts: list[str] = []
        if op_ch:
            parts.append(
                f'<text x="{ox - 18}" y="{y + 22}" text-anchor="middle" font-size="18" '
                f'fill="#1e3a8a">{escape(op_ch)}</text>'
            )
        for i, ch in enumerate(digits_whole):
            x = ox + i * cell_w
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell_w}" height="{cell_h}" fill="#eff6ff" '
                f'stroke="#1e3a8a" stroke-width="1"/>'
                f'<text x="{x + cell_w / 2:.1f}" y="{y + 23}" text-anchor="middle" '
                f'font-size="16" fill="#1e3a8a">{escape(ch)}</text>'
            )
        dx = ox + max_whole * cell_w
        parts.append(
            f'<text x="{dx + cell_w / 2:.1f}" y="{y + 23}" text-anchor="middle" '
            f'font-size="18" fill="#1e3a8a">.</text>'
        )
        for i, ch in enumerate(frac):
            x = ox + (max_whole + 1 + i) * cell_w
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell_w}" height="{cell_h}" fill="#dbeafe" '
                f'stroke="#1e3a8a" stroke-width="1"/>'
                f'<text x="{x + cell_w / 2:.1f}" y="{y + 23}" text-anchor="middle" '
                f'font-size="16" fill="#1e3a8a">{escape(ch)}</text>'
            )
        return "".join(parts)

    title_el = ""
    if title:
        title_el = (
            f'<text x="{width / 2:.1f}" y="28" text-anchor="middle" font-size="14" '
            f'fill="#4b5563">{escape(title)}</text>'
        )
    op_mark = "−" if op in {"-", "−"} else "+"
    body = (
        f"{title_el}{''.join(header_els)}"
        f"{_row(aw, af, oy)}"
        f"{_row(bw, bf, oy + cell_h + 6, op_mark)}"
        f'<line x1="{ox}" y1="{oy + 2 * cell_h + 14}" x2="{ox + n_cols * cell_w}" '
        f'y2="{oy + 2 * cell_h + 14}" stroke="#1e3a8a" stroke-width="2"/>'
    )
    return _svg(body, width=int(width), height=oy + 2 * cell_h + 36)


def decimal_hundredths_shade_svg(
    value: float,
    *,
    blank: bool = False,
    shade_pattern: str = "row",
    title: str | None = None,
) -> str:
    """Shade a 10×10 hundredths grid for the fractional part of ``value``."""
    whole = int(abs(value))
    frac = abs(value) - whole
    pct = max(0, min(100, int(round(frac * 100))))
    label = title or (
        f"{value:g} on hundredths" if whole == 0 else f"{value:g} ({whole} + {frac:g})"
    )
    return percent_grid_svg(
        pct,
        blank=blank,
        rows=10,
        cols=10,
        title=label,
        shade_pattern=shade_pattern,
    )


def rectangle_measure_svg(base: str, height: str) -> str:
    """Rectangle with a labeled base and height."""
    return _svg(
        '<rect x="65" y="50" width="220" height="115" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        f'<text x="175" y="190" text-anchor="middle" font-size="17">{escape(base)}</text>'
        f'<text x="308" y="112" font-size="17">{escape(height)}</text>'
    )


def triangle_measure_svg(base: str, height: str) -> str:
    """Right triangle with its base and perpendicular height labeled."""
    return _svg(
        '<polygon points="70,165 285,165 70,48" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        '<path d="M70 148 h17 v17" fill="none" stroke="#1e3a8a" stroke-width="1.5"/>'
        f'<text x="177" y="190" text-anchor="middle" font-size="17">{escape(base)}</text>'
        f'<text x="45" y="108" font-size="17">{escape(height)}</text>'
    )


def _tape_segment_widths(weights: list[float], *, min_px: float = 40.0, target_px: float = 300.0) -> list[float]:
    """Allocate horizontal space proportional to weights, with a readable minimum."""
    if not weights:
        return []
    positive = [max(0.5, float(w)) for w in weights]
    total_w = sum(positive)
    raw = [target_px * w / total_w for w in positive]
    # Enforce minima, then rescale so the bar still fits roughly on target_px.
    bumped = [max(min_px, w) for w in raw]
    bumped_sum = sum(bumped)
    if bumped_sum <= target_px * 1.35:
        return bumped
    scale = (target_px * 1.35) / bumped_sum
    return [max(min_px, w * scale) for w in bumped]


def tape_svg(
    parts: int | None = None,
    total: int | str | None = None,
    *,
    inequality: bool = False,
    labels: list[str] | None = None,
    weights: list[float] | None = None,
    title: str | None = None,
) -> str:
    """Tape / bar diagram with labels drawn *inside* each segment.

    Two common Grade 6 forms:

    - Uniform algebra: equal boxes labeled ``x`` (pass ``parts`` + ``total``, or
      ``labels=["x","x","x"]``).
    - Non-uniform missing piece: unequal segments with known sizes inside and one
      ``?`` (pass ``labels`` + proportional ``weights``).

    ``parts``/``total`` remain supported for the classic equal-parts case.
    """
    _ = inequality  # Prompt carries = / ≤; kept for call-site compatibility.

    if labels is None:
        if parts is None or total is None:
            raise ValueError("tape_svg requires labels, or both parts and total")
        labels = ["x"] * max(1, int(parts))
        if title is None:
            title = "Equal-size parts"
        weights = [1.0] * len(labels)
    else:
        labels = [str(lab) for lab in labels]
        if not labels:
            raise ValueError("tape_svg labels must be non-empty")
        if weights is None:
            weights = [1.0] * len(labels)
        elif len(weights) != len(labels):
            raise ValueError("tape_svg weights must match labels length")

    if total is None:
        raise ValueError("tape_svg requires total")

    seg_widths = _tape_segment_widths(list(weights), min_px=40.0, target_px=max(220.0, 48.0 * len(labels)))
    bar_h = 48
    bar_y = 78
    left = 28
    x = left
    parts_svg: list[str] = []
    for label, w in zip(labels, seg_widths):
        # Missing piece gets a lighter dashed cell; known / x cells are solid.
        if label.strip() == "?":
            fill = "#eff6ff"
            dash = ' stroke-dasharray="4 3"'
        else:
            fill = "#bfdbfe"
            dash = ""
        cx = x + w / 2
        cy = bar_y + bar_h / 2 + 6
        font = 20 if len(label) <= 2 else 16
        parts_svg.append(
            f'<rect x="{x:.1f}" y="{bar_y}" width="{w:.1f}" height="{bar_h}" '
            f'fill="{fill}" stroke="#1e3a8a" stroke-width="1.5"{dash}/>'
            f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" '
            f'font-size="{font}" fill="#1e3a8a">{escape(label)}</text>'
        )
        x += w

    bar_right = x
    total_x = bar_right + 18
    eq_x = bar_right + 6
    svg_w = int(max(330, total_x + 56))
    title_svg = ""
    if title:
        title_svg = (
            f'<text x="{(left + bar_right) / 2:.1f}" y="52" text-anchor="middle" '
            f'font-size="14" fill="#4b5563">{escape(title)}</text>'
        )
    # Bracket under the whole tape emphasizing the total length.
    bracket = (
        f'<path d="M{left:.1f} {bar_y + bar_h + 10} '
        f'v8 h{bar_right - left:.1f} v-8" fill="none" stroke="#6b7280" stroke-width="1.5"/>'
    )
    return _svg(
        f"{title_svg}{''.join(parts_svg)}"
        f'<text x="{eq_x:.1f}" y="{bar_y + bar_h / 2 + 7:.1f}" font-size="20" fill="#1e3a8a">=</text>'
        f'<text x="{total_x:.1f}" y="{bar_y + bar_h / 2 + 7:.1f}" font-size="18" fill="#1e3a8a">'
        f"{escape(str(total))}</text>"
        f"{bracket}",
        width=svg_w,
        height=180,
    )


def _hanger_num(value: float) -> str:
    rounded = round(float(value), 1)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(int(round(rounded)))
    return f"{rounded:.1f}"


def _hanger_label(total: int | float) -> str:
    if isinstance(total, float) and total.is_integer():
        return str(int(total))
    return str(total)


def _hanger_tilt_degrees(inequality: bool, relation: str) -> float:
    """Degrees from level. Positive lowers the right side (SVG y grows downward).

    A greater side hangs lower, matching an unbalanced mobile. ``\\ge`` / ``>``
    lower the left (the ``x`` chain). ``\\le`` / ``<`` lower the right (the
    total). Equations stay level. An inequality with no parsed relation uses
    the same tilt as ``\\le``.
    """
    rel = (relation or "").replace(" ", "")
    bare = rel.replace("\\", "").lower()
    greater_left = "≥" in rel or ">=" in rel or bare in {">", "gt"} or (
        "ge" in bare and "le" not in bare
    )
    greater_right = "≤" in rel or "<=" in rel or bare in {"<", "lt"} or (
        "le" in bare and "ge" not in bare
    )
    if greater_left and not greater_right:
        return -12.0
    if greater_right and not greater_left:
        return 12.0
    if inequality:
        return 12.0
    return 0.0


def hanger_svg(
    parts: int,
    total: int,
    *,
    inequality: bool = False,
    relation: str = "=",
) -> str:
    """Balance hanger for ``parts * x ? total``.

    Left side: a vertical chain of green squares, one per ``x``, each labeled
    ``x``. Right side: one magenta rectangle labeled with the total. A hook
    supports the middle of the beam, and strings drop straight down to the
    weights. Equations are level. Inequalities tilt so the greater side is lower.
    """
    count = max(1, int(parts))
    raw_label = _hanger_label(total)
    label = escape(raw_label)
    if count <= 4:
        side, gap = 36.0, 10.0
    elif count <= 6:
        side, gap = 32.0, 8.0
    else:
        side, gap = 28.0, 6.0
    digits = max(1, len(raw_label))
    rect_w = max(side * 1.45, 11.0 * digits + 20.0)
    # Keep the known weight a tall rectangle, including 3-digit totals.
    rect_h = max(side * 2.05, rect_w * 1.4, 54.0)
    # Clear horizontal room between the two columns, as on a classroom mobile.
    inner_gap = 64.0
    half = inner_gap / 2 + side / 4 + rect_w / 4
    tilt = _hanger_tilt_degrees(inequality, relation)
    theta = math.radians(tilt)
    cos_t, sin_t = math.cos(theta), math.sin(theta)
    string_len = 18.0
    hook_len = 20.0

    def beam_point(dx: float) -> tuple[float, float]:
        return (dx * cos_t, dx * sin_t)

    left_x, left_y = beam_point(-half)
    right_x, right_y = beam_point(half)
    beam_left = beam_point(-(half + 2.0))
    beam_right = beam_point(half + 2.0)

    squares: list[tuple[float, float]] = []
    top = left_y + string_len
    for _ in range(count):
        squares.append((left_x - side / 2, top))
        top += side + gap
    rect = (right_x - rect_w / 2, right_y + string_len, rect_w, rect_h)

    xs = [
        beam_left[0],
        beam_right[0],
        left_x - side / 2,
        left_x + side / 2,
        rect[0],
        rect[0] + rect_w,
        0.0,
    ]
    ys = [
        -hook_len,
        beam_left[1],
        beam_right[1],
        left_y,
        right_y,
        squares[-1][1] + side,
        rect[1] + rect_h,
        0.0,
    ]
    pad = 16.0
    min_x, max_x = min(xs) - pad, max(xs) + pad
    min_y, max_y = min(ys) - pad, max(ys) + pad
    width = max(1, math.ceil(max_x - min_x))
    height = max(1, math.ceil(max_y - min_y))

    def nx(x: float) -> float:
        return x - min_x

    def ny(y: float) -> float:
        return y - min_y

    def n(value: float) -> str:
        return _hanger_num(value)

    x_font = max(14, int(round(side * 0.5)))
    num_font = 20 if digits <= 2 else 16
    if tilt < 0:
        tilt_note = ", left side lower"
    elif tilt > 0:
        tilt_note = ", right side lower"
    else:
        tilt_note = ""
    title = escape(f"{count} squares labeled x on the left, {raw_label} on the right{tilt_note}")

    def weight(kind: str, x: float, y: float, w: float, h: float, text: str, fill: str, font: int) -> str:
        return (
            f'<g class="hanger-weight">'
            f'<rect data-kind="{kind}" x="{n(nx(x))}" y="{n(ny(y))}" width="{n(w)}" height="{n(h)}" '
            f'fill="{fill}" stroke="#111" stroke-width="2"/>'
            f'<text data-kind="{kind}" x="{n(nx(x + w / 2))}" y="{n(ny(y + h / 2))}" '
            f'text-anchor="middle" dominant-baseline="middle" '
            f'font-family="DejaVu Sans, Liberation Sans, sans-serif" '
            f'font-size="{font}" fill="#111">{text}</text></g>'
        )

    chunks: list[str] = [f"<title>{title}</title>"]
    chunks.append(
        f'<line class="hanger-hook" x1="{n(nx(0))}" y1="{n(ny(-hook_len))}" '
        f'x2="{n(nx(0))}" y2="{n(ny(0))}" stroke="#111" stroke-width="2.5" stroke-linecap="square"/>'
    )
    chunks.append(
        f'<line class="hanger-beam" x1="{n(nx(beam_left[0]))}" y1="{n(ny(beam_left[1]))}" '
        f'x2="{n(nx(beam_right[0]))}" y2="{n(ny(beam_right[1]))}" '
        f'stroke="#111" stroke-width="2.5" stroke-linecap="square"/>'
    )
    chunks.append(
        f'<line class="hanger-string" data-side="left" x1="{n(nx(left_x))}" y1="{n(ny(left_y))}" '
        f'x2="{n(nx(left_x))}" y2="{n(ny(squares[0][1]))}" stroke="#111" stroke-width="1.75"/>'
    )
    chunks.append(
        f'<line class="hanger-string" data-side="right" x1="{n(nx(right_x))}" y1="{n(ny(right_y))}" '
        f'x2="{n(nx(right_x))}" y2="{n(ny(rect[1]))}" stroke="#111" stroke-width="1.75"/>'
    )
    for i in range(count - 1):
        sy = squares[i][1]
        nxt = squares[i + 1][1]
        chunks.append(
            f'<line class="hanger-link" x1="{n(nx(left_x))}" y1="{n(ny(sy + side))}" '
            f'x2="{n(nx(left_x))}" y2="{n(ny(nxt))}" stroke="#111" stroke-width="1.75"/>'
        )
    for sx, sy in squares:
        chunks.append(weight("x", sx, sy, side, side, "x", "#9BE15A", x_font))
    chunks.append(weight("total", rect[0], rect[1], rect_w, rect_h, label, "#F062D8", num_font))
    return _svg("".join(chunks), width=width, height=height)


def grid_polygon_svg(points: list[tuple[int, int]], *, shaded: bool = False) -> str:
    scale, ox, oy = 28, 55, 175
    lines = "".join(
        f'<line x1="{ox + i * scale}" y1="35" x2="{ox + i * scale}" y2="{oy}" stroke="#d1d5db"/>'
        for i in range(9)
    ) + "".join(
        f'<line x1="{ox}" y1="{oy - i * scale}" x2="{ox + 8 * scale}" y2="{oy - i * scale}" stroke="#d1d5db"/>'
        for i in range(6)
    )
    coords = " ".join(f"{ox + x * scale},{oy - y * scale}" for x, y in points)
    fill = "#93c5fd" if shaded else "#dbeafe"
    return _svg(
        f'{lines}<line x1="{ox}" y1="{oy}" x2="{ox + 8 * scale}" y2="{oy}" stroke="#374151"/>'
        f'<line x1="{ox}" y1="{oy}" x2="{ox}" y2="35" stroke="#374151"/>'
        f'<polygon points="{coords}" fill="{fill}" stroke="#1e3a8a" stroke-width="2"/>'
    )


def shaded_composite_svg(
    outer: list[tuple[int, int]],
    inner: list[tuple[int, int]],
) -> str:
    """Grid figure: shaded outer polygon with an inner cutout (even-odd fill)."""
    xs = [p[0] for p in (*outer, *inner)] or [0]
    ys = [p[1] for p in (*outer, *inner)] or [0]
    cols = max(8, max(xs))
    rows = max(5, max(ys))
    scale = 28 if max(cols, rows) <= 8 else max(12, int(28 * 8 / max(cols, rows)))
    ox, oy = 55, 36 + rows * scale
    lines = "".join(
        f'<line x1="{ox + i * scale}" y1="{oy - rows * scale}" x2="{ox + i * scale}" y2="{oy}" stroke="#d1d5db"/>'
        for i in range(cols + 1)
    ) + "".join(
        f'<line x1="{ox}" y1="{oy - i * scale}" x2="{ox + cols * scale}" y2="{oy - i * scale}" stroke="#d1d5db"/>'
        for i in range(rows + 1)
    )

    def _d(points: list[tuple[int, int]]) -> str:
        if not points:
            return ""
        cmds = [f"M {ox + points[0][0] * scale} {oy - points[0][1] * scale}"]
        for x, y in points[1:]:
            cmds.append(f"L {ox + x * scale} {oy - y * scale}")
        cmds.append("Z")
        return " ".join(cmds)

    path = f"{_d(outer)} {_d(inner)}"
    inner_pts = " ".join(f"{ox + x * scale},{oy - y * scale}" for x, y in inner)
    return _svg(
        f'{lines}<line x1="{ox}" y1="{oy}" x2="{ox + cols * scale}" y2="{oy}" stroke="#374151"/>'
        f'<line x1="{ox}" y1="{oy}" x2="{ox}" y2="{oy - rows * scale}" stroke="#374151"/>'
        f'<path d="{path}" fill="#93c5fd" fill-rule="evenodd" stroke="#1e3a8a" stroke-width="2"/>'
        f'<polygon points="{inner_pts}" fill="#fff" fill-opacity="0.95" stroke="#1e3a8a" stroke-width="1.5"/>'
    )


def _coordinate_plane_viewport(
    *point_sets: list[tuple[int, int]],
    pad_cells: int = 1,
) -> tuple[int, int, int, int]:
    """Return integer (x_min, x_max, y_min, y_max) covering origin and points."""
    xs = [0]
    ys = [0]
    for points in point_sets:
        xs.extend(int(p[0]) for p in points)
        ys.extend(int(p[1]) for p in points)
    x_min = min(xs) - pad_cells
    x_max = max(xs) + pad_cells
    y_min = min(ys) - pad_cells
    y_max = max(ys) + pad_cells
    if x_min >= x_max:
        x_min, x_max = -5, 5
    if y_min >= y_max:
        y_min, y_max = -5, 5
    return x_min, x_max, y_min, y_max


def _plane_scale(x_min: int, x_max: int, y_min: int, y_max: int) -> int:
    """Cell size that keeps a wide plane near the classroom figure width."""
    span = max(x_max - x_min, y_max - y_min, 1)
    if span <= 22:
        return 26
    return max(10, int(26 * 22 / span))


def coordinate_polygon_svg(
    points: list[tuple[int, int]],
    *,
    labels: list[str] | None = None,
) -> str:
    """Polygon on a labeled coordinate plane (Grade 6 perimeter / transforms)."""
    return coordinate_transform_svg(points, labels=labels)


def coordinate_transform_svg(
    original: list[tuple[int, int]],
    *,
    image: list[tuple[int, int]] | None = None,
    labels: list[str] | None = None,
    image_labels: list[str] | None = None,
    blank: bool = False,
) -> str:
    """Coordinate-plane figure for geometric transformations.

    - Prompt (``image=None``): show the pre-image polygon.
    - Answer key (``image`` set): show original lightly and the image solid.
    - ``blank=True``: axes/grid only (student work plane).
    """
    sets = [original]
    if image:
        sets.append(image)
    x_min, x_max, y_min, y_max = _coordinate_plane_viewport(*sets)
    scale = _plane_scale(x_min, x_max, y_min, y_max)
    pad = 36
    width = pad * 2 + (x_max - x_min) * scale
    height = pad * 2 + (y_max - y_min) * scale

    def px(x: int | float) -> float:
        return pad + (float(x) - x_min) * scale

    def py(y: int | float) -> float:
        return pad + (y_max - float(y)) * scale

    grid = "".join(
        f'<line x1="{px(x)}" y1="{py(y_max)}" x2="{px(x)}" y2="{py(y_min)}" stroke="#e5e7eb"/>'
        for x in range(x_min, x_max + 1)
    ) + "".join(
        f'<line x1="{px(x_min)}" y1="{py(y)}" x2="{px(x_max)}" y2="{py(y)}" stroke="#e5e7eb"/>'
        for y in range(y_min, y_max + 1)
    )
    axes = (
        f'<line x1="{px(x_min)}" y1="{py(0)}" x2="{px(x_max)}" y2="{py(0)}" stroke="#374151" stroke-width="1.5"/>'
        f'<line x1="{px(0)}" y1="{py(y_min)}" x2="{px(0)}" y2="{py(y_max)}" stroke="#374151" stroke-width="1.5"/>'
    )
    ticks = "".join(
        f'<text x="{px(x)}" y="{py(0) + 14}" text-anchor="middle" font-size="11" fill="#4b5563">'
        f"{x}</text>"
        for x in range(x_min, x_max + 1)
        if x != 0
    ) + "".join(
        f'<text x="{px(0) - 10}" y="{py(y) + 4}" text-anchor="end" font-size="11" fill="#4b5563">'
        f"{y}</text>"
        for y in range(y_min, y_max + 1)
        if y != 0
    )
    if blank:
        return _svg(f"{grid}{axes}{ticks}", width=int(width), height=int(height))

    def _poly(
        points: list[tuple[int, int]],
        *,
        fill: str,
        stroke: str,
        opacity: str = "0.7",
        dash: str | None = None,
        labs: list[str] | None = None,
        lab_color: str = "#1e3a8a",
    ) -> str:
        poly = " ".join(f"{px(x)},{py(y)}" for x, y in points)
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        dots = "".join(
            f'<circle cx="{px(x)}" cy="{py(y)}" r="3.5" fill="{stroke}"/>' for x, y in points
        )
        label_text = ""
        if labs:
            for lab, (x, y) in zip(labs, points):
                label_text += (
                    f'<text x="{px(x) + 6}" y="{py(y) - 6}" font-size="12" fill="{lab_color}">'
                    f"{escape(lab)}</text>"
                )
        return (
            f'<polygon points="{poly}" fill="{fill}" fill-opacity="{opacity}" '
            f'stroke="{stroke}" stroke-width="2"{dash_attr}/>'
            f"{dots}{label_text}"
        )

    body = _poly(
        original,
        fill="#dbeafe",
        stroke="#1e3a8a",
        opacity="0.35" if image else "0.7",
        dash="5 4" if image else None,
        labs=labels,
        lab_color="#64748b" if image else "#1e3a8a",
    )
    if image:
        body += _poly(
            image,
            fill="#bbf7d0",
            stroke="#166534",
            opacity="0.75",
            labs=image_labels,
            lab_color="#166534",
        )
    return _svg(f"{grid}{axes}{ticks}{body}", width=int(width), height=int(height))


def coordinate_points_svg(
    points: list[tuple[int, int]],
    *,
    labels: list[str] | None = None,
    blank: bool = False,
    segment: bool = False,
) -> str:
    """Labeled points on a coordinate plane (plot / identify / axis distance)."""
    x_min, x_max, y_min, y_max = _coordinate_plane_viewport(points)
    scale = _plane_scale(x_min, x_max, y_min, y_max)
    pad = 36
    width = pad * 2 + (x_max - x_min) * scale
    height = pad * 2 + (y_max - y_min) * scale

    def px(x: int | float) -> float:
        return pad + (float(x) - x_min) * scale

    def py(y: int | float) -> float:
        return pad + (y_max - float(y)) * scale

    grid = "".join(
        f'<line x1="{px(x)}" y1="{py(y_max)}" x2="{px(x)}" y2="{py(y_min)}" stroke="#e5e7eb"/>'
        for x in range(x_min, x_max + 1)
    ) + "".join(
        f'<line x1="{px(x_min)}" y1="{py(y)}" x2="{px(x_max)}" y2="{py(y)}" stroke="#e5e7eb"/>'
        for y in range(y_min, y_max + 1)
    )
    axes = (
        f'<line x1="{px(x_min)}" y1="{py(0)}" x2="{px(x_max)}" y2="{py(0)}" stroke="#374151" stroke-width="1.5"/>'
        f'<line x1="{px(0)}" y1="{py(y_min)}" x2="{px(0)}" y2="{py(y_max)}" stroke="#374151" stroke-width="1.5"/>'
    )
    ticks = "".join(
        f'<text x="{px(x)}" y="{py(0) + 14}" text-anchor="middle" font-size="11" fill="#4b5563">'
        f"{x}</text>"
        for x in range(x_min, x_max + 1)
        if x != 0
    ) + "".join(
        f'<text x="{px(0) - 10}" y="{py(y) + 4}" text-anchor="end" font-size="11" fill="#4b5563">'
        f"{y}</text>"
        for y in range(y_min, y_max + 1)
        if y != 0
    )
    if blank:
        return _svg(f"{grid}{axes}{ticks}", width=int(width), height=int(height))

    body = ""
    if segment and len(points) >= 2:
        x1, y1 = points[0]
        x2, y2 = points[1]
        body += (
            f'<line x1="{px(x1)}" y1="{py(y1)}" x2="{px(x2)}" y2="{py(y2)}" '
            f'stroke="#2563eb" stroke-width="2"/>'
        )
    for i, (x, y) in enumerate(points):
        lab = labels[i] if labels and i < len(labels) else ""
        body += f'<circle cx="{px(x)}" cy="{py(y)}" r="4" fill="#1e3a8a"/>'
        if lab:
            body += (
                f'<text x="{px(x) + 7}" y="{py(y) - 7}" font-size="13" fill="#1e3a8a">'
                f"{escape(lab)}</text>"
            )
    return _svg(f"{grid}{axes}{ticks}{body}", width=int(width), height=int(height))


def cube_net_svg(side: int, *, invalid: bool = False) -> str:
    cell, ox, oy = 42, 112, 22
    cells = [(1, 0), (1, 1), (0, 1), (2, 1), (1, 2), (1, 3)]
    if invalid:
        cells[-1] = (3, 1)
    rects = "".join(
        f'<rect x="{ox + x * cell}" y="{oy + y * cell}" width="{cell}" height="{cell}" '
        f'fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        for x, y in cells
    )
    return _svg(rects, 310, 220)


def prism_svg(length: str, width: str, height: str) -> str:
    return _svg(
        '<polygon points="75,80 205,80 250,45 120,45" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="75,80 205,80 205,160 75,160" fill="#bfdbfe" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="205,80 250,45 250,125 205,160" fill="#93c5fd" stroke="#1e3a8a" stroke-width="2"/>'
        f'<text x="140" y="180" text-anchor="middle" font-size="16">{escape(length)}</text>'
        f'<text x="270" y="105" font-size="16">{escape(width)}</text>'
        f'<text x="55" y="125" font-size="16">{escape(height)}</text>'
    )


# Grade 6 classify/naming solids (unlabeled isometric sketches).
POLYHEDRON_KINDS: tuple[str, ...] = (
    "cube",
    "rectangular prism",
    "triangular prism",
    "square pyramid",
    "triangular pyramid",
)


def _cube_solid_svg() -> str:
    return _svg(
        '<polygon points="110,70 200,70 245,35 155,35" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="110,70 200,70 200,160 110,160" fill="#bfdbfe" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="200,70 245,35 245,125 200,160" fill="#93c5fd" stroke="#1e3a8a" stroke-width="2"/>'
    )


def _rectangular_prism_solid_svg() -> str:
    return _svg(
        '<polygon points="70,75 220,75 265,40 115,40" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="70,75 220,75 220,155 70,155" fill="#bfdbfe" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="220,75 265,40 265,120 220,155" fill="#93c5fd" stroke="#1e3a8a" stroke-width="2"/>'
    )


def _triangular_prism_solid_svg() -> str:
    # Right triangular prism: front triangle extruded back-right.
    return _svg(
        '<polygon points="80,150 200,150 140,55" fill="#bfdbfe" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="200,150 250,120 190,30 140,55" fill="#93c5fd" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="80,150 140,55 190,30 130,125" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        '<line x1="140" y1="55" x2="190" y2="30" stroke="#1e3a8a" stroke-width="2"/>'
    )


def _square_pyramid_solid_svg() -> str:
    return _svg(
        '<polygon points="90,155 230,155 255,120 115,120" fill="#bfdbfe" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="90,155 230,155 172,40" fill="#93c5fd" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="230,155 255,120 172,40" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        '<line x1="115" y1="120" x2="172" y2="40" stroke="#1e3a8a" stroke-width="1.5" stroke-dasharray="4 3"/>'
    )


def _triangular_pyramid_solid_svg() -> str:
    return _svg(
        '<polygon points="100,160 250,160 175,115" fill="#bfdbfe" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="100,160 250,160 175,40" fill="#93c5fd" stroke="#1e3a8a" stroke-width="2"/>'
        '<polygon points="250,160 175,115 175,40" fill="#dbeafe" stroke="#1e3a8a" stroke-width="2"/>'
        '<line x1="100" y1="160" x2="175" y2="115" stroke="#1e3a8a" stroke-width="1.5" stroke-dasharray="4 3"/>'
    )


def polyhedron_svg(kind: str) -> str:
    """Unlabeled isometric sketch for a Grade 6 polyhedron name."""
    builders = {
        "cube": _cube_solid_svg,
        "rectangular prism": _rectangular_prism_solid_svg,
        "triangular prism": _triangular_prism_solid_svg,
        "square pyramid": _square_pyramid_solid_svg,
        "triangular pyramid": _triangular_pyramid_solid_svg,
    }
    try:
        return builders[kind]()
    except KeyError as exc:
        raise ValueError(f"Unknown polyhedron kind: {kind}") from exc


# ---------------------------------------------------------------------------
# Intro-to-percents visual models (blank prompt + shaded answer key)
# ---------------------------------------------------------------------------

_PERCENT_SHADE_FILL = "#93c5fd"
_PERCENT_EMPTY_FILL = "#ffffff"
_PERCENT_STROKE = "#1e3a8a"


def _percent_grid_cells_to_shade(percent: int, rows: int, cols: int) -> int:
    """How many cells represent ``percent``% of an R×C grid (exact when possible)."""
    total = max(1, int(rows) * int(cols))
    pct = max(0, min(100, int(percent)))
    if (pct * total) % 100 == 0:
        return (pct * total) // 100
    return int(round(pct * total / 100.0))


def percent_grid_svg(
    percent: int,
    *,
    blank: bool = False,
    rows: int = 10,
    cols: int = 10,
    title: str | None = None,
    shade_pattern: str = "row",
) -> str:
    """R×C grid; shade ``percent``% of cells unless blank.

    ``shade_pattern``: ``row`` (row-major), ``col`` (column-major),
    ``checker`` (alternating preference then fill), or ``blocks`` (2×2 tiles).
    """
    r = max(1, int(rows))
    c = max(1, int(cols))
    total = r * c
    n_shade = 0 if blank else _percent_grid_cells_to_shade(percent, r, c)
    # Scale cells so large grids still fit a readable viewport.
    cell = 22 if total <= 100 else max(8, int(200 / max(r, c)))
    gap = 1 if cell >= 14 else 0
    ox, oy = 28, 36
    grid_w = c * cell + (c - 1) * gap
    grid_h = r * cell + (r - 1) * gap

    order = list(range(total))
    pat = str(shade_pattern or "row").lower()
    if pat == "col":
        order = [row * c + col for col in range(c) for row in range(r)]
    elif pat == "checker":
        even = [i for i in range(total) if ((i // c) + (i % c)) % 2 == 0]
        odd = [i for i in range(total) if ((i // c) + (i % c)) % 2 == 1]
        order = even + odd
    elif pat == "blocks":
        blocks: list[int] = []
        for br in range(0, r, 2):
            for bc in range(0, c, 2):
                for dr in range(2):
                    for dc in range(2):
                        rr, cc = br + dr, bc + dc
                        if rr < r and cc < c:
                            blocks.append(rr * c + cc)
        seen = set(blocks)
        order = blocks + [i for i in range(total) if i not in seen]

    shade_set = set(order[:n_shade]) if n_shade else set()
    rects: list[str] = []
    for i in range(total):
        row, col = divmod(i, c)
        x = ox + col * (cell + gap)
        y = oy + row * (cell + gap)
        fill = _PERCENT_EMPTY_FILL if blank or i not in shade_set else _PERCENT_SHADE_FILL
        rects.append(
            f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" '
            f'fill="{fill}" stroke="{_PERCENT_STROKE}" stroke-width="1"/>'
        )
    if title is None:
        if r == 10 and c == 10:
            title = "100-square grid"
        else:
            title = f"{r}×{c} grid ({total} squares)"
    title_el = (
        f'<text x="{ox + grid_w / 2:.1f}" y="24" text-anchor="middle" '
        f'font-size="14" fill="#4b5563">{escape(title)}</text>'
    )
    return _svg(
        f"{title_el}{''.join(rects)}",
        width=max(ox * 2 + grid_w, 200),
        height=oy + grid_h + 16,
    )


def percent_hundred_grid_svg(
    percent: int,
    *,
    blank: bool = False,
    shade_pattern: str = "row",
) -> str:
    """10×10 hundredths grid; shade ``percent`` cells unless blank."""
    return percent_grid_svg(
        percent, blank=blank, rows=10, cols=10, shade_pattern=shade_pattern
    )


def percent_bar_svg(
    percent: int,
    *,
    blank: bool = False,
    segments: int = 10,
    label_ticks: bool = True,
) -> str:
    """Horizontal percent bar; shade left ``percent``% unless blank."""
    pct = max(0, min(100, int(percent)))
    segs = max(2, int(segments))
    left, top = 36, 70
    bar_w, bar_h = 300, 44
    seg_w = bar_w / segs
    parts: list[str] = []
    # Continuous fill under segment outlines so awkward percents still look right.
    if not blank and pct > 0:
        fill_w = bar_w * pct / 100.0
        parts.append(
            f'<rect x="{left}" y="{top}" width="{fill_w:.2f}" height="{bar_h}" '
            f'fill="{_PERCENT_SHADE_FILL}" stroke="none"/>'
        )
    parts.append(
        f'<rect x="{left}" y="{top}" width="{bar_w}" height="{bar_h}" '
        f'fill="none" stroke="{_PERCENT_STROKE}" stroke-width="2"/>'
    )
    for i in range(segs + 1):
        x = left + i * seg_w
        parts.append(
            f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + bar_h}" '
            f'stroke="{_PERCENT_STROKE}" stroke-width="1"/>'
        )
        if label_ticks:
            label = i * (100 // segs) if 100 % segs == 0 else int(round(100 * i / segs))
            parts.append(
                f'<text x="{x:.1f}" y="{top + bar_h + 18}" text-anchor="middle" '
                f'font-size="11" fill="#4b5563">{label}</text>'
            )
    title = (
        f'<text x="{left + bar_w / 2:.1f}" y="48" text-anchor="middle" '
        f'font-size="14" fill="#4b5563">Percent bar</text>'
    )
    return _svg(f"{title}{''.join(parts)}", width=left * 2 + bar_w, height=160)


def percent_circle_svg(
    percent: int,
    *,
    blank: bool = False,
    show_ticks: bool = True,
    start_angle_deg: float = -90.0,
) -> str:
    """Circle / pie model; shade a wedge of ``percent``% unless blank.

    ``start_angle_deg`` is SVG degrees (0 = 3 o'clock). Default -90 starts at
    12 o'clock. Varying the start diversifies worksheets.
    """
    pct = max(0, min(100, int(percent)))
    cx, cy, r = 160, 120, 78
    parts: list[str] = [
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{_PERCENT_EMPTY_FILL}" '
        f'stroke="{_PERCENT_STROKE}" stroke-width="2"/>'
    ]
    if not blank and 0 < pct < 100:
        start = math.radians(float(start_angle_deg))
        sweep = 2 * math.pi * pct / 100.0
        end = start + sweep
        x1 = cx + r * math.cos(start)
        y1 = cy + r * math.sin(start)
        x2 = cx + r * math.cos(end)
        y2 = cy + r * math.sin(end)
        large = 1 if sweep > math.pi else 0
        parts.append(
            f'<path d="M {cx} {cy} L {x1:.2f} {y1:.2f} '
            f'A {r} {r} 0 {large} 1 {x2:.2f} {y2:.2f} Z" '
            f'fill="{_PERCENT_SHADE_FILL}" stroke="{_PERCENT_STROKE}" stroke-width="1.5"/>'
        )
    elif not blank and pct >= 100:
        parts = [
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{_PERCENT_SHADE_FILL}" '
            f'stroke="{_PERCENT_STROKE}" stroke-width="2"/>'
        ]
    if show_ticks:
        # Light tick marks at quarters to orient students.
        for deg in (0, 90, 180, 270):
            rad = math.radians(deg - 90)
            x_out = cx + r * math.cos(rad)
            y_out = cy + r * math.sin(rad)
            x_in = cx + (r - 8) * math.cos(rad)
            y_in = cy + (r - 8) * math.sin(rad)
            parts.append(
                f'<line x1="{x_in:.1f}" y1="{y_in:.1f}" x2="{x_out:.1f}" y2="{y_out:.1f}" '
                f'stroke="#9ca3af" stroke-width="1.5"/>'
            )
    title = (
        f'<text x="{cx}" y="28" text-anchor="middle" '
        f'font-size="14" fill="#4b5563">Percent circle</text>'
    )
    return _svg(f"{title}{''.join(parts)}", width=320, height=220)


def percent_multi_panel_svg(
    panels: list[dict[str, object]],
    *,
    blank: bool = False,
) -> str:
    """Side-by-side percent figures (each panel is a figure dict).

    Panel keys: ``figure`` (grid|bar|circle), ``percent``, optional ``rows``,
    ``cols``, ``segments``, ``show_ticks``, ``label_ticks``, ``label``.
    """
    if not panels:
        raise ValueError("percent_multi_panel_svg requires at least one panel")

    gap = 16
    ox = 12
    pieces: list[str] = []
    max_h = 0
    x = ox
    for idx, panel in enumerate(panels):
        fig = str(panel.get("figure", "circle"))
        pct = int(panel.get("percent", 50))  # type: ignore[arg-type]
        label = str(panel.get("label") or f"{pct}%")
        if fig in {"grid", "hundred_grid"}:
            rows = int(panel.get("rows", 10))  # type: ignore[arg-type]
            cols = int(panel.get("cols", 10))  # type: ignore[arg-type]
            inner = percent_grid_svg(
                pct,
                blank=blank,
                rows=rows,
                cols=cols,
                title=str(panel.get("title") or f"Figure {idx + 1}"),
            )
        elif fig == "bar":
            inner = percent_bar_svg(
                pct,
                blank=blank,
                segments=int(panel.get("segments", 10)),  # type: ignore[arg-type]
                label_ticks=bool(panel.get("label_ticks", True)),
            )
        else:
            inner = percent_circle_svg(
                pct,
                blank=blank,
                show_ticks=bool(panel.get("show_ticks", True)),
            )
        # Extract inner content + size from the wrapped svg.
        m = re.search(
            r'width="(\d+)"[^>]*height="(\d+)"[^>]*>(.*)</svg>\s*$',
            inner,
            flags=re.DOTALL,
        )
        if not m:
            continue
        w, h, body = int(m.group(1)), int(m.group(2)), m.group(3)
        # Drop the white background rect from the nested svg body.
        body = re.sub(
            r'<rect width="100%" height="100%" fill="#fff"/>',
            "",
            body,
            count=1,
        )
        label_el = (
            f'<text x="{x + w / 2:.1f}" y="18" text-anchor="middle" '
            f'font-size="13" fill="#1e3a8a" font-weight="600">{escape(label)}</text>'
        )
        pieces.append(f'{label_el}<g transform="translate({x},22)">{body}</g>')
        max_h = max(max_h, h + 22)
        x += w + gap

    return _svg("".join(pieces), width=max(x - gap + ox, 320), height=max_h + 8)


def _dnl_tick_positions(n: int, *, left: float, right: float) -> list[float]:
    if n <= 1:
        return [left]
    return [left + (right - left) * i / (n - 1) for i in range(n)]


def _one_double_number_line(
    *,
    title: str,
    top_label: str,
    bottom_label: str,
    top_values: list[int | float | str],
    bottom_values: list[int | float | str],
    origin_y: float,
    left: float = 70.0,
    right: float = 430.0,
) -> str:
    """SVG fragments for one labeled double number line (two parallel axes)."""
    if len(top_values) != len(bottom_values):
        raise ValueError("top_values and bottom_values must match in length")
    if not top_values:
        raise ValueError("double number line needs at least one tick")

    xs = _dnl_tick_positions(len(top_values), left=left, right=right)
    top_y = origin_y
    bot_y = origin_y + 48
    parts: list[str] = [
        f'<text x="{left - 8:.1f}" y="{origin_y - 22:.1f}" text-anchor="end" '
        f'font-size="14" font-weight="600" fill="#1e3a8a">{escape(title)}</text>',
        f'<text x="{left - 8:.1f}" y="{top_y + 5:.1f}" text-anchor="end" '
        f'font-size="12" fill="#4b5563">{escape(top_label)}</text>',
        f'<text x="{left - 8:.1f}" y="{bot_y + 5:.1f}" text-anchor="end" '
        f'font-size="12" fill="#4b5563">{escape(bottom_label)}</text>',
        f'<line x1="{left:.1f}" y1="{top_y:.1f}" x2="{right:.1f}" y2="{top_y:.1f}" '
        f'stroke="#1e3a8a" stroke-width="2"/>',
        f'<line x1="{left:.1f}" y1="{bot_y:.1f}" x2="{right:.1f}" y2="{bot_y:.1f}" '
        f'stroke="#1e3a8a" stroke-width="2"/>',
    ]
    for x, tv, bv in zip(xs, top_values, bottom_values):
        parts.append(
            f'<line x1="{x:.1f}" y1="{top_y - 7:.1f}" x2="{x:.1f}" y2="{top_y + 7:.1f}" '
            f'stroke="#1e3a8a" stroke-width="2"/>'
            f'<text x="{x:.1f}" y="{top_y - 12:.1f}" text-anchor="middle" '
            f'font-size="13" fill="#111827">{escape(str(tv))}</text>'
            f'<line x1="{x:.1f}" y1="{bot_y - 7:.1f}" x2="{x:.1f}" y2="{bot_y + 7:.1f}" '
            f'stroke="#1e3a8a" stroke-width="2"/>'
            f'<text x="{x:.1f}" y="{bot_y + 20:.1f}" text-anchor="middle" '
            f'font-size="13" fill="#111827">{escape(str(bv))}</text>'
            # Light vertical guide linking the paired ticks.
            f'<line x1="{x:.1f}" y1="{top_y + 7:.1f}" x2="{x:.1f}" y2="{bot_y - 7:.1f}" '
            f'stroke="#93c5fd" stroke-width="1" stroke-dasharray="3 3"/>'
        )
    return "".join(parts)


def double_number_line_svg(
    *,
    title: str,
    top_label: str,
    bottom_label: str,
    top_values: list[int | float | str],
    bottom_values: list[int | float | str],
) -> str:
    """Single double number line (paired quantity scales)."""
    body = _one_double_number_line(
        title=title,
        top_label=top_label,
        bottom_label=bottom_label,
        top_values=top_values,
        bottom_values=bottom_values,
        origin_y=55.0,
    )
    return _svg(body, width=460, height=140)


def comparing_rates_double_number_lines_svg(
    person_a: dict[str, object],
    person_b: dict[str, object],
) -> str:
    """Two stacked double number lines for comparing rates.

    Each ``person_*`` dict needs: ``title``, ``top_label``, ``bottom_label``,
    ``top_values``, ``bottom_values``.
    """
    body_a = _one_double_number_line(
        title=str(person_a["title"]),
        top_label=str(person_a["top_label"]),
        bottom_label=str(person_a["bottom_label"]),
        top_values=list(person_a["top_values"]),  # type: ignore[arg-type]
        bottom_values=list(person_a["bottom_values"]),  # type: ignore[arg-type]
        origin_y=50.0,
    )
    body_b = _one_double_number_line(
        title=str(person_b["title"]),
        top_label=str(person_b["top_label"]),
        bottom_label=str(person_b["bottom_label"]),
        top_values=list(person_b["top_values"]),  # type: ignore[arg-type]
        bottom_values=list(person_b["bottom_values"]),  # type: ignore[arg-type]
        origin_y=175.0,
    )
    return _svg(body_a + body_b, width=460, height=280)


def number_line_points_svg(
    min_val: float,
    max_val: float,
    points: list[tuple[float, str]] | tuple[tuple[float, str], ...],
    *,
    tick_step: float = 1.0,
    sub_ticks: int = 1,
    hops: list[tuple[float, float, str]] | tuple[tuple[float, float, str], ...] | None = None,
    title: str | None = None,
) -> str:
    """Horizontal signed number line with major/minor ticks, labeled dots, and optional hop arcs."""
    width = 480
    has_hops = bool(hops)
    height = 148 if has_hops else 112
    x_left, x_right = 36.0, width - 36.0
    axis_y = 92.0 if has_hops else 60.0
    span = max(1e-9, float(max_val) - float(min_val))

    def _x(val: float) -> float:
        return x_left + ((float(val) - float(min_val)) / span) * (x_right - x_left)

    def _fmt_tick(val: float) -> str:
        rounded = round(val)
        if abs(val - rounded) < 1e-6:
            return str(int(rounded))
        s = f"{val:.2f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s

    parts: list[str] = []
    if title:
        parts.append(
            f'<text x="{width / 2:.1f}" y="20" text-anchor="middle" font-size="13" '
            f'font-weight="600" fill="#1e293b">{escape(title)}</text>'
        )

    # Main axis with left & right arrowheads.
    parts.append(
        f'<line x1="{x_left - 12:.1f}" y1="{axis_y:.1f}" x2="{x_right + 12:.1f}" y2="{axis_y:.1f}" '
        f'stroke="#1f2937" stroke-width="2"/>'
        f'<polygon points="{x_left - 18:.1f},{axis_y:.1f} {x_left - 9:.1f},{axis_y - 4.5:.1f} {x_left - 9:.1f},{axis_y + 4.5:.1f}" fill="#1f2937"/>'
        f'<polygon points="{x_right + 18:.1f},{axis_y:.1f} {x_right + 9:.1f},{axis_y - 4.5:.1f} {x_right + 9:.1f},{axis_y + 4.5:.1f}" fill="#1f2937"/>'
    )

    step = max(1e-6, float(tick_step))
    n_major = int(round(span / step))
    sub = max(1, int(sub_ticks))
    label_stride = 1 if n_major <= 14 else (2 if n_major <= 24 else 4)

    for i in range(n_major + 1):
        val = float(min_val) + i * step
        tx = _x(val)
        is_zero = abs(val) < 1e-6
        t_half = 8.0 if is_zero else 6.0
        t_w = 2.2 if is_zero else 1.4
        parts.append(
            f'<line x1="{tx:.1f}" y1="{axis_y - t_half:.1f}" x2="{tx:.1f}" y2="{axis_y + t_half:.1f}" '
            f'stroke="#1f2937" stroke-width="{t_w}"/>'
        )
        if is_zero or i % label_stride == 0 or i == n_major:
            fw = "700" if is_zero else "500"
            parts.append(
                f'<text x="{tx:.1f}" y="{axis_y + 23:.1f}" text-anchor="middle" '
                f'font-size="11" font-weight="{fw}" fill="#334155">{escape(_fmt_tick(val))}</text>'
            )
        if i < n_major and sub > 1:
            for j in range(1, sub):
                sv = val + (step * j) / sub
                sx = _x(sv)
                parts.append(
                    f'<line x1="{sx:.1f}" y1="{axis_y - 3.5:.1f}" x2="{sx:.1f}" y2="{axis_y + 3.5:.1f}" '
                    f'stroke="#64748b" stroke-width="1"/>'
                )

    if hops:
        for h_idx, (start_v, end_v, caption) in enumerate(hops):
            x1, x2 = _x(start_v), _x(end_v)
            mid_x = 0.5 * (x1 + x2)
            arc_h = min(46.0, max(22.0, abs(x2 - x1) * 0.28)) + (h_idx % 2) * 8.0
            ctrl_y = axis_y - arc_h - 14.0
            color = "#0d9488" if end_v >= start_v else "#dc2626"
            parts.append(
                f'<path d="M {x1:.1f} {axis_y - 5:.1f} Q {mid_x:.1f} {ctrl_y:.1f} {x2:.1f} {axis_y - 6:.1f}" '
                f'fill="none" stroke="{color}" stroke-width="2"/>'
            )
            # Small arrowhead near (x2, axis_y - 6)
            dx = x2 - mid_x
            dir_s = 1.0 if dx >= 0 else -1.0
            parts.append(
                f'<circle cx="{x2:.1f}" cy="{axis_y - 6:.1f}" r="2.2" fill="{color}"/>'
                f'<polygon points="{x2:.1f},{axis_y - 5:.1f} {x2 - dir_s * 6:.1f},{axis_y - 12:.1f} {x2 + dir_s * 2:.1f},{axis_y - 13:.1f}" fill="{color}"/>'
            )
            if caption:
                parts.append(
                    f'<text x="{mid_x:.1f}" y="{axis_y - arc_h * 0.62 - 12:.1f}" text-anchor="middle" '
                    f'font-size="11" font-weight="600" fill="{color}">{escape(caption)}</text>'
                )

    palette = ("#2563eb", "#dc2626", "#059669", "#7c3aed", "#d97706")
    for p_idx, (coord, label) in enumerate(points):
        px = _x(coord)
        col = palette[p_idx % len(palette)]
        parts.append(
            f'<circle cx="{px:.1f}" cy="{axis_y:.1f}" r="5" fill="{col}" stroke="#fff" stroke-width="1.5"/>'
        )
        if label:
            ly = axis_y - 12.0 if not has_hops else axis_y + 39.0
            parts.append(
                f'<text x="{px:.1f}" y="{ly:.1f}" text-anchor="middle" '
                f'font-size="12" font-weight="700" fill="{col}">{escape(label)}</text>'
            )

    return _svg("".join(parts), width=width, height=height)

