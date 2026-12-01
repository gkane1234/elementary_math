# Project Improver Backlog

Ordered highest-value first. Work **one** unchecked (`- [ ]`) item per branch (`agent/<short-slug>`).
Do not reorder, edit, or remove existing human items; append newly discovered gaps to the bottom.

For any item that changes question generation, include an HTML comment in the draft PR body listing the affected `type_id`s so GitHub Actions posts fresh generated samples automatically:

```markdown
<!-- sample-types: type_id_1, type_id_2 -->
```

---

- [ ] **Fix `g6_distributive_property_numeric` number lane and `allow_negative=False` preset**
  - **Problem:** `distributive_property` in `question_engine/generators/primitive_g6.py` ignores `allow_negative=False` from `GENERATOR_DIFFICULTY_PRESETS["g6_distributive_property_numeric"]` (`question_engine/settings/presets.py`), allowing negative numbers, fractions, or decimals to appear in Grade 6 numeric distributive questions.
  - **Scope:** Single topic (`g6_distributive_property_numeric`) and its primitive call path — do not change algebraic distributive or other grade levels.
  - **Acceptance criteria:**
    - Across `difficulty` values `0, 5, 10, 15, 20, 25` (multiple seeds), `g6_distributive_property_numeric` generates only non-negative whole numbers (no negative integers, fractions, or decimals) under default settings.
    - Difficulty scales smoothly from small whole factors at low `D` to larger factors / richer forms at high `D`, matching Grade 6 prerequisites.
    - Add a unit test in `question_engine/tests/` verifying non-negative whole-number prompts and valid answer keys across `D = 0, 5, 10, 15, 20, 25`.
    - Include `<!-- sample-types: g6_distributive_property_numeric -->` in the draft PR description.

- [ ] **Unblock `allow_l_shape` and coordinate span ramp in `g6_shapes_and_perimeter_on_the_coordinate_plane`**
  - **Problem:** `setting_defaults` for `g6_coordinate_perimeter` in `question_engine/settings/generator_profiles.py` hardcodes `"allow_l_shape": False` and fixed bounds (`coord_min`, `coord_max`, `max_side`), overriding `GENERATOR_DIFFICULTY_PRESETS["g6_shapes_and_perimeter_on_the_coordinate_plane"]` (`question_engine/settings/presets.py`) so medium/hard never unlock L-shapes and coordinate spans stay flat.
  - **Scope:** Single topic (`g6_shapes_and_perimeter_on_the_coordinate_plane` / `g6_coordinate_perimeter`).
  - **Acceptance criteria:**
    - Low difficulty (`D = 0–5`) keeps Quadrant I rectangles (`allow_l_shape=False`).
    - Medium/high difficulty (`D = 15–25`) allows L-shapes (`allow_l_shape=True`) and uses the wider coordinate ranges from the presets.
    - Existing geometry skeleton tests continue to pass, plus a regression test verifying rectangle-only at `D = 0` and L-shape generation + expanded coordinate span at `D = 20`.
    - Include `<!-- sample-types: g6_shapes_and_perimeter_on_the_coordinate_plane -->` in the draft PR description.

- [ ] **Fix `g6_coordinate_plane_distances_word_problems` to use axis-aligned distances and ramp with continuous `D`**
  - **Problem:** `CoordinateDistanceWordFramework` in `question_engine/frameworks/word_problem.py` ignores continuous `difficulty` and always generates diagonal distances computed with `math.sqrt(dx * dx + dy * dy)` (Pythagorean theorem — Grade 8, not Grade 6).
  - **Scope:** `g6_coordinate_plane_distances_word_problems` (`wp_coordinate_distance`). Check whether any non-G6 catalog type also uses `wp_coordinate_distance`; if so, preserve higher-grade behavior while fixing Grade 6.
  - **Acceptance criteria:**
    - Grade 6 questions place points on the same horizontal or vertical line (shared `x` or shared `y` coordinate) with integer coordinates and exact whole-number distances solvable without the Pythagorean theorem.
    - Continuous `difficulty` (`D = 0 → 25`) visibly ramps complexity (e.g., Quadrant I small distances at low `D`, crossing an axis / negative coordinates and larger spans at higher `D`).
    - Add a unit test in `question_engine/tests/` verifying axis-aligned points, exact integer answers, and a difficulty ramp across `D = 0, 5, 10, 15, 20, 25`.
    - Include `<!-- sample-types: g6_coordinate_plane_distances_word_problems -->` in the draft PR description.
