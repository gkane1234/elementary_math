"""Tests for the read-only /api/archetypes/catalog and /api/archetypes/generate dev API."""

from __future__ import annotations

import asyncio
import json
import time

from backend.main import app, archetypes_catalog, archetypes_generate
from question_engine.api.archetypes_handler import (
    adjust_graph_for_branching,
    handle_archetype_catalog,
    handle_archetype_generate,
)
from question_engine.archetypes import GLOBAL_ARCHETYPE_REGISTRY, score_challenge_graph


def test_catalog_endpoint_is_fast_and_complete():
    t0 = time.perf_counter()
    status, headers, body = handle_archetype_catalog()
    elapsed = time.perf_counter() - t0

    assert status == 200
    assert headers["Content-Type"] == "application/json"
    assert elapsed < 2.0, f"Catalog should stay probe-free and fast, took {elapsed:.2f}s"

    data = json.loads(body)
    assert data["totals"]["archetypes"] == 131
    assert data["totals"]["live_archetypes"] == 131
    assert data["totals"]["spec_archetypes"] == 0
    assert data["totals"]["domains"] == 6
    assert data["totals"]["topics"] == 145
    assert data["totals"]["source_exemplars"] == 370
    assert len(data["archetypes"]) == 131
    assert len(data["stages"]) == 7
    assert len(data["roadmap"]) == 17
    assert "dag" in data
    assert data["dag"]["summary"]["archetypes"] == 131
    assert data["dag"]["summary"]["archetype_prereq_edges"] >= 180

    for tid, topic in data["topics"].items():
        assert topic["course"], f"{tid} missing course"
        c1, c2, c3, c4 = topic["cutoffs"]
        assert c1 < c2 < c3 < c4, f"{tid} cutoffs not strictly increasing"


def test_generate_across_domains_sweep_modifiers_and_branching():
    # number_theory with modifier + single intensity
    s1, _, b1 = handle_archetype_generate({
        "archetype_id": "num_gcf_integers",
        "intensity": 0.5,
        "intensity_mode": "single",
        "modifiers": ["mod_three_operands"],
        "count": 3,
        "seed": 1234,
        "include_profile": False,
    })
    assert s1 == 200
    d1 = json.loads(b1)
    assert len(d1["questions"]) == 3
    assert all("mod_three_operands" in q["modifiers"] for q in d1["questions"])
    assert all(q["intensity"] == 0.5 for q in d1["questions"])

    # factoring with sweep + only_x + B=6 cue stripping
    s2, _, b2 = handle_archetype_generate({
        "archetype_id": "poly_factor_trinomial_nonmonic",
        "intensity_mode": "sweep",
        "count": 5,
        "seed": 2026,
        "only_x": True,
        "prompt_branching_factor": 6,
        "include_profile": True,
    })
    assert s2 == 200
    d2 = json.loads(b2)
    assert [q["intensity"] for q in d2["questions"]] == [0.0, 0.25, 0.5, 0.75, 1.0]
    assert d2["profile"] is not None
    assert len(d2["profile"]["topic_placements"]) >= 2
    for q in d2["questions"]:
        assert any(n["node_id"] == "recog:strategy_selection" for n in q["graph"]["nodes"])

    # Check cue stripping vs B=1 on a cued factoring archetype
    _, _, b2_low = handle_archetype_generate({
        "archetype_id": "poly_factor_diff_squares",
        "intensity": 0.2,
        "count": 1,
        "seed": 505,
        "prompt_branching_factor": 1,
        "include_profile": False,
    })
    _, _, b2_high = handle_archetype_generate({
        "archetype_id": "poly_factor_diff_squares",
        "intensity": 0.2,
        "count": 1,
        "seed": 505,
        "prompt_branching_factor": 6,
        "include_profile": False,
    })
    q_low = json.loads(b2_low)["questions"][0]
    q_high = json.loads(b2_high)["questions"][0]
    assert not any(n["node_id"] == "recog:strategy_selection" for n in q_low["graph"]["nodes"])
    assert any(n["node_id"] == "recog:strategy_selection" for n in q_high["graph"]["nodes"])
    assert q_high["stage_scores"]["4"]["s_total"] > q_low["stage_scores"]["4"]["s_total"]

    # exponents_and_radicals graphing archetype emits graph_spec & answer_graph_spec
    s3, _, b3 = handle_archetype_generate({
        "archetype_id": "fn_graph_radical_function",
        "intensity": 0.7,
        "modifiers": ["mod_higher_index_radical"],
        "count": 2,
        "seed": 99,
        "include_profile": False,
    })
    assert s3 == 200
    d3 = json.loads(b3)
    for q in d3["questions"]:
        assert "graph_spec" in q["extra_metadata"]
        assert "answer_graph_spec" in q["extra_metadata"]

    # Custom scoring constants affect stage_scores
    _, _, b4 = handle_archetype_generate({
        "archetype_id": "rad_simplify_nth_root",
        "intensity": 0.5,
        "count": 1,
        "seed": 77,
        "scoring_constants": {"decay_lambda": 0.9, "gamma": 0.12},
        "include_profile": False,
    })
    d4 = json.loads(b4)
    assert d4["scoring_constants"]["decay_lambda"] == 0.9
    assert d4["scoring_constants"]["gamma"] == 0.12


def test_generate_errors_and_branching_adjustment():
    s_missing, _, _ = handle_archetype_generate({})
    assert s_missing == 400

    s_unknown, _, _ = handle_archetype_generate({"archetype_id": "does_not_exist"})
    assert s_unknown == 404

    arch = GLOBAL_ARCHETYPE_REGISTRY.get_archetype("rad_simplify_nth_root")
    assert arch.generator_fn is not None
    import random

    inst = arch.generator_fn(0.5, frozenset(), random.Random(101), {"_prompt_branching_factor": 1})
    adj = adjust_graph_for_branching(inst.graph, 5, 4, 2.5)
    assert any(n.node_id == "recog:strategy_selection" for n in adj.nodes)
    assert score_challenge_graph(adj, learner_stage=4).s_total > score_challenge_graph(inst.graph, learner_stage=4).s_total


def test_fastapi_routes_wire_archetypes_endpoints():
    route_methods = {
        getattr(r, "path", ""): set(getattr(r, "methods", set()) or set())
        for r in app.routes
    }
    assert "GET" in route_methods.get("/api/archetypes/catalog", set())
    assert "POST" in route_methods.get("/api/archetypes/generate", set())

    class _FakeRequest:
        def __init__(self, payload):
            self._payload = payload

        async def json(self):
            return self._payload

    r_cat = asyncio.run(archetypes_catalog())
    assert r_cat.status_code == 200
    assert json.loads(r_cat.body)["totals"]["archetypes"] == 131

    r_gen = asyncio.run(
        archetypes_generate(
            _FakeRequest(
                {
                    "archetype_id": "rad_simplify_nth_root",
                    "count": 2,
                    "seed": 42,
                    "include_profile": False,
                }
            )
        )
    )
    assert r_gen.status_code == 200
    assert len(json.loads(r_gen.body)["questions"]) == 2

    for diag_arch in ("dec_add_visual_model", "prop_similar_figures_missing_side", "numline_read_and_locate_points"):
        r_diag = asyncio.run(
            archetypes_generate(
                _FakeRequest(
                    {
                        "archetype_id": diag_arch,
                        "count": 2,
                        "seed": 17,
                        "include_profile": False,
                    }
                )
            )
        )
        assert r_diag.status_code == 200
        diag_qs = json.loads(r_diag.body)["questions"]
        assert len(diag_qs) == 2
        for q in diag_qs:
            assert "<svg" in str(q["extra_metadata"].get("diagram_svg") or "")
