"""Check local guide links and v1 exchange records. Requires jsonschema 4.18+."""

from __future__ import annotations

import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
CONTRACTS = DOCS / "contracts"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_links() -> None:
    pages = list(ROOT.glob("*.md"))
    pages.extend(DOCS.rglob("*.md"))
    pages.extend((ROOT / "question_engine").rglob("*.md"))
    pages.extend((ROOT / ".agents/skills").rglob("*.md"))
    pages.extend([ROOT / "packages/polynomial_core/README.md", ROOT / "textbooks/README.md"])
    for page in pages:
        for link in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
            parsed = urlsplit(link)
            if parsed.scheme or parsed.netloc:
                continue
            target = (page.parent / unquote(parsed.path)).resolve() if parsed.path else page
            if not target.is_relative_to(ROOT) or not target.exists():
                raise ValueError(f"{page}: missing local target {link}")
    print(f"Checked local link paths in {len(pages)} guides")


def check_records() -> None:
    handoff = read_json(DOCS / "work/next.json")
    examples = {name: read_json(CONTRACTS / "examples" / f"{name}.json")
                for name in ("topic", "case", "verdict")}
    records = {"handoff": handoff, **examples}
    invalid_changes = {
        "handoff": {"state": "blocked", "open_questions": []},
        "topic": {"disposition": "split", "destination_ids": ["one"]},
        "case": {"samples": []},
        "verdict": {"verdict": "UNVERIFIED_PASS"},
    }
    for name, record in records.items():
        schema = read_json(CONTRACTS / f"{name}.schema.json")
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        validator.validate(record)
        if validator.is_valid({**record, **invalid_changes[name]}):
            raise ValueError(f"{name} accepted an invalid example")
    for path in [handoff["guide"], *handoff["evidence"]]:
        target = (ROOT / path).resolve()
        if Path(path).is_absolute() or not target.is_relative_to(ROOT) or not target.is_file():
            raise ValueError(f"Invalid handoff path: {path}")
    case, verdict = examples["case"], examples["verdict"]
    if any(case[k] != verdict[k] for k in ("case_id", "rubric_version")):
        raise ValueError("Verdict and evaluation case do not match")
    for finding in verdict["findings"]:
        if max(finding["sample_indices"]) > len(case["samples"]):
            raise ValueError("Unknown sample index")
    print("Validated handoff, topic decision, evaluation case and verdict (+ negative checks)")


if __name__ == "__main__":
    check_links()
    check_records()
