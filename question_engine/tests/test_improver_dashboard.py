"""Unit and HTTP handler tests for the read-only Project Improver dashboard."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import improver_dashboard


class _InMemorySocket:
    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self.wfile = io.BytesIO()

    def makefile(self, mode: str, *_args: object, **_kwargs: object) -> io.BytesIO:
        return self._rfile if "r" in mode else self.wfile

    def sendall(self, data: bytes) -> None:
        self.wfile.write(data)

    def close(self) -> None:
        pass


def _dispatch_http(handler_cls: type, method: str, path: str) -> tuple[int, str]:
    raw_req = f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:8788\r\nConnection: close\r\n\r\n".encode("utf-8")
    sock = _InMemorySocket(raw_req)
    handler_cls(sock, ("127.0.0.1", 55000), None)
    raw_resp = sock.wfile.getvalue().decode("utf-8", errors="replace")
    header_block, _, body = raw_resp.partition("\r\n\r\n")
    status_line = header_block.splitlines()[0]
    status_code = int(status_line.split()[1])
    return status_code, body


class TestImproverDashboard(unittest.TestCase):
    def test_snapshot_aggregates_backlog_rubric_queue_and_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "BACKLOG.md").write_text(
                "# Backlog\n\n## Security\n"
                "- [x] **Done security item**\n  <!-- kind: web --> <!-- human-led -->\n\n"
                "## Generation\n"
                "- [ ] **Fix ratio item**\n  <!-- sample-types: g6_introduction_to_ratios -->\n",
                encoding="utf-8",
            )
            (repo / "PROGRESS.md").write_text(
                "# Progress\n\n## 2026-12-02 — Shipped PR #35\n- **What changed:** Fixed ratios.\n",
                encoding="utf-8",
            )
            (repo / "QUALITY_RUBRIC.md").write_text(
                "# Quality Rubric\n\n## Criteria\n\n1. **Difficulty:** Match D. *(Seed criterion)*\n",
                encoding="utf-8",
            )
            out_dir = repo / "scripts" / "output"
            out_dir.mkdir(parents=True)
            (out_dir / "improver_state.json").write_text(
                json.dumps({"active": True, "phase": "Round 1/3 — Implement", "current_round": 1, "max_rounds": 3}),
                encoding="utf-8",
            )
            (out_dir / "improver_runs.jsonl").write_text(
                json.dumps({"status": "draft_pr_opened", "rounds": [{"round": 1}]}) + "\n",
                encoding="utf-8",
            )
            (out_dir / "quality_queue.json").write_text(
                json.dumps(
                    {
                        "generated_at": "2026-12-08T00:00:00Z",
                        "seed_salt": "abc123",
                        "total_ready_types_scanned": 100,
                        "healthy_types_count": 80,
                        "flagged_types_count": 20,
                        "health_pct": 80.0,
                        "flagged_generators_count": 1,
                        "defect_counts": {"low_variety": 2},
                        "generators": [{"generator": "g1", "leverage": 6.0}],
                    }
                ),
                encoding="utf-8",
            )

            snap = improver_dashboard.collect_dashboard_snapshot(repo, include_gh=False)
            self.assertTrue(snap["read_only"])
            self.assertEqual(snap["backlog"]["done_count"], 1)
            self.assertEqual(snap["backlog"]["remaining_count"], 1)
            self.assertEqual(snap["run_metrics"]["pass_rate_pct"], 100.0)
            self.assertTrue(snap["quality_queue"]["available"])
            self.assertEqual(snap["quality_queue"]["health_pct"], 80.0)
            self.assertEqual(snap["judge"]["quality_rubric"]["count"], 1)

    def test_http_handler_serves_get_and_rejects_mutations_with_405(self) -> None:
        handler_cls = improver_dashboard.make_dashboard_handler(include_gh=False)

        code_html, html = _dispatch_http(handler_cls, "GET", "/")
        self.assertEqual(code_html, 200)
        self.assertIn("Project Improver Dashboard", html)

        code_health, health_body = _dispatch_http(handler_cls, "GET", "/healthz")
        self.assertEqual(code_health, 200)
        self.assertTrue(json.loads(health_body)["read_only"])

        code_snap, snap_body = _dispatch_http(handler_cls, "GET", "/api/snapshot")
        self.assertEqual(code_snap, 200)
        data = json.loads(snap_body)
        self.assertTrue(data["read_only"])
        self.assertTrue(data["backlog"]["exists"])

        for method in ("POST", "PUT", "PATCH", "DELETE"):
            code_mut, mut_body = _dispatch_http(handler_cls, method, "/api/snapshot")
            self.assertEqual(code_mut, 405)
            self.assertIn("read-only", json.loads(mut_body)["error"])


if __name__ == "__main__":
    unittest.main()
