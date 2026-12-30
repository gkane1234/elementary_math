"""Parse local OpenStax CNXML repos into Stage-1 ``SectionInventory`` records.

Reads ``collections/<book>.collection.xml`` and ``modules/<id>/index.cnxml`` from
cloned OpenStax GitHub bundles under ``textbooks/openstax/repos/``, producing
the exact same ``SectionInventory`` / ``ExtractedItem`` schema as
``openstax_html_parse.py``.
"""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from scripts.example_mining.mathml_to_latex import mathml_to_latex
from scripts.example_mining.openstax_html_parse import (
    ExtractedItem,
    SectionInventory,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPOS_ROOT = ROOT / "textbooks" / "openstax" / "repos"

COLL_NS = {"col": "http://cnx.rice.edu/collxml", "md": "http://cnx.rice.edu/mdml"}

CURRICULUM_BOOKS: tuple[str, ...] = (
    "prealgebra-2e",
    "elementary-algebra-2e",
    "intermediate-algebra-2e",
    "precalculus-2e",
    "calculus-volume-1",
    "calculus-volume-2",
    "calculus-volume-3",
)

_CHECKPOINT_CLASSES = frozenset({"checkpoint", "try", "your-turn"})
_SKIP_HEADINGS = re.compile(
    r"^(learning objectives|solution|media|try it|hint|answer|"
    r"section\s+\d+(\.\d+)?\s+exercises|exercises|key concepts|key equations|"
    r"key terms|review exercises|practice test|practice makes perfect|"
    r"everyday math|writing exercises|self check|"
    r"example\s+\d+(\.\d+)?|checkpoint\s+\d+(\.\d+)?)$",
    re.I,
)


@dataclass(frozen=True)
class BookSection:
    book: str
    chapter: int
    chapter_title: str
    section: int  # 0 for chapter intro, 1..N for numbered sections
    document_id: str
    title: str
    slug: str
    cnxml_path: Path


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def slugify_title(title: str) -> str:
    s = (title or "").lower()
    s = s.replace("’", "").replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-") or "section"


def find_collection_path(book: str, repos_root: Path = DEFAULT_REPOS_ROOT) -> tuple[Path, Path]:
    """Return ``(repo_dir, collection_xml_path)`` for a book slug."""
    for repo_dir in sorted(repos_root.iterdir()):
        if not repo_dir.is_dir():
            continue
        col_path = repo_dir / "collections" / f"{book}.collection.xml"
        if col_path.exists():
            return repo_dir, col_path
    raise FileNotFoundError(
        f"Collection '{book}.collection.xml' not found under {repos_root}"
    )


def _module_title(cnxml_path: Path) -> str:
    root = ET.parse(cnxml_path).getroot()
    for child in root:
        if _local(child.tag) == "title":
            t = _norm_ws("".join(child.itertext()))
            if t:
                return t
    for el in root.iter():
        if _local(el.tag) == "title":
            t = _norm_ws("".join(el.itertext()))
            if t:
                return t
    return cnxml_path.parent.name


def list_book_sections(
    book: str,
    *,
    repos_root: Path = DEFAULT_REPOS_ROOT,
    include_intros: bool = False,
) -> list[BookSection]:
    """Walk ``<book>.collection.xml`` and return ordered chapters/sections."""
    repo_dir, col_path = find_collection_path(book, repos_root=repos_root)
    col_root = ET.parse(col_path).getroot()
    content = col_root.find("col:content", COLL_NS)
    if content is None:
        return []

    sections: list[BookSection] = []
    subcollections = [el for el in content if _local(el.tag) == "subcollection"]
    for ch_idx, sub in enumerate(subcollections, start=1):
        ch_title = _norm_ws(sub.findtext("md:title", default="", namespaces=COLL_NS))
        sub_content = sub.find("col:content", COLL_NS)
        if sub_content is None:
            continue
        mods = [el for el in sub_content if _local(el.tag) == "module"]
        for mod_idx, mod_el in enumerate(mods):
            doc_id = mod_el.attrib.get("document", "").strip()
            if not doc_id:
                continue
            cnxml_path = repo_dir / "modules" / doc_id / "index.cnxml"
            if not cnxml_path.exists():
                continue
            title = _module_title(cnxml_path)
            if mod_idx == 0:
                if not include_intros:
                    continue
                slug = f"{ch_idx}-{slugify_title(title)}"
                sec_num = 0
            else:
                sec_num = mod_idx
                slug = f"{ch_idx}-{sec_num}-{slugify_title(title)}"
            sections.append(
                BookSection(
                    book=book,
                    chapter=ch_idx,
                    chapter_title=ch_title,
                    section=sec_num,
                    document_id=doc_id,
                    title=title,
                    slug=slug,
                    cnxml_path=cnxml_path,
                )
            )
    return sections


def _serialize_mathml(elem: ET.Element) -> str:
    """Serialize a MathML ElementTree subtree without namespace prefixes."""
    tag = _local(elem.tag)
    attrs = []
    for k, v in elem.attrib.items():
        ak = _local(k)
        escaped = (
            v.replace("&", "&amp;")
            .replace('"', "&quot;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        attrs.append(f'{ak}="{escaped}"')
    attr_str = (" " + " ".join(attrs)) if attrs else ""
    parts = [f"<{tag}{attr_str}>"]
    if elem.text:
        parts.append(
            elem.text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        )
    for child in elem:
        if _local(child.tag) in {"annotation", "annotation-xml"}:
            continue
        parts.append(_serialize_mathml(child))
        if child.tail:
            parts.append(
                child.tail.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            )
    parts.append(f"</{tag}>")
    return "".join(parts)


def _extract_prompt_and_latex(
    root: ET.Element,
    *,
    drop_tags: frozenset[str] = frozenset({"solution", "commentary", "footnote"}),
) -> tuple[str, list[str]]:
    """Render a CNXML subtree to plain text with inline ``$latex$`` and LaTeX list."""
    text_parts: list[str] = []
    latex_bits: list[str] = []

    def walk(node: ET.Element) -> None:
        tag = _local(node.tag)
        if tag in drop_tags:
            return
        if tag == "math":
            raw_mml = _serialize_mathml(node)
            latex = mathml_to_latex(raw_mml)
            if latex:
                safe_latex = latex.replace(r"\$", "\uff04").replace("$", "\uff04")
                latex_bits.append(latex)
                text_parts.append(f" ${safe_latex}$ ")
            else:
                fallback = _norm_ws("".join(node.itertext())).replace("$", "\uff04")
                text_parts.append(f" {fallback or '[math]'} ")
            return
        if tag == "newline":
            text_parts.append(" ")
            return
        if tag == "media":
            alt = node.attrib.get("alt", "").strip()
            if alt:
                text_parts.append(f" [figure: {alt}] ")
            return

        if node.text:
            text_parts.append(node.text.replace("$", "\uff04"))
        for child in node:
            walk(child)
            if child.tail:
                text_parts.append(child.tail.replace("$", "\uff04"))
        if tag in {"para", "item", "row", "entry", "title", "caption"}:
            text_parts.append(" ")

    walk(root)
    return _norm_ws("".join(text_parts)), latex_bits


def _has_descendant(elem: ET.Element, tag_name: str) -> bool:
    return any(_local(el.tag) == tag_name for el in elem.iter())


def _direct_child(elem: ET.Element, tag_name: str) -> ET.Element | None:
    for child in elem:
        if _local(child.tag) == tag_name:
            return child
    return None


def _first_descendant(elem: ET.Element, tag_name: str) -> ET.Element | None:
    for el in elem.iter():
        if el is not elem and _local(el.tag) == tag_name:
            return el
    return None


def _class_tokens(elem: ET.Element) -> set[str]:
    return {c.strip().lower() for c in elem.attrib.get("class", "").split() if c.strip()}


def _extract_objectives(root: ET.Element) -> list[str]:
    objectives: list[str] = []
    seen: set[str] = set()

    # 1. <metadata><md:abstract><list><item>
    for el in root.iter():
        if _local(el.tag) == "abstract":
            for item in el.iter():
                if _local(item.tag) == "item":
                    text, _ = _extract_prompt_and_latex(item)
                    if text and text not in seen:
                        seen.add(text)
                        objectives.append(text)
            if not objectives:
                text, _ = _extract_prompt_and_latex(el)
                if text and text not in seen:
                    seen.add(text)
                    objectives.append(text)

    # 2. <section class="learning-objectives"> (used in Precalc/College Algebra)
    if not objectives:
        for el in root.iter():
            if _local(el.tag) == "section" and "learning-objectives" in _class_tokens(el):
                for item in el.iter():
                    if _local(item.tag) == "item":
                        text, _ = _extract_prompt_and_latex(item)
                        if text and text not in seen:
                            seen.add(text)
                            objectives.append(text)
    return objectives


def _extract_title_text(elem: ET.Element) -> str | None:
    t_el = _direct_child(elem, "title")
    if t_el is None:
        return None
    text, _ = _extract_prompt_and_latex(t_el)
    return text or None


def parse_section_cnxml(
    cnxml_path: Path,
    *,
    book: str,
    slug: str,
    title_override: str | None = None,
) -> SectionInventory:
    """Parse a single module ``index.cnxml`` into a ``SectionInventory``."""
    tree = ET.parse(cnxml_path)
    root = tree.getroot()

    title = title_override or _extract_title_text(root) or slug
    objectives = _extract_objectives(root)
    content = _direct_child(root, "content") or root

    headings: list[str] = []
    items: list[ExtractedItem] = []
    current_heading: str | None = None
    position = 0

    def record_heading(sec: ET.Element) -> str | None:
        nonlocal current_heading
        t = _extract_title_text(sec)
        if t:
            headings.append(t)
            if not _SKIP_HEADINGS.match(t):
                current_heading = t
        return t

    def walk_content(node: ET.Element, *, in_note: bool = False) -> None:
        nonlocal position, current_heading
        for child in node:
            tag = _local(child.tag)

            if tag == "section":
                prev_heading = current_heading
                record_heading(child)
                walk_content(child, in_note=in_note)
                # Keep top-level heading context for subsequent sections until overwritten.
                if current_heading is None:
                    current_heading = prev_heading
                continue

            if tag == "example":
                position += 1
                ex_title = _extract_title_text(child) or f"Example@{position}"
                inner_ex = _first_descendant(child, "exercise")
                problem_node = (
                    _first_descendant(inner_ex, "problem")
                    if inner_ex is not None
                    else _first_descendant(child, "problem")
                )
                target = problem_node if problem_node is not None else (inner_ex if inner_ex is not None else child)
                prompt_text, latex_bits = _extract_prompt_and_latex(
                    target,
                    drop_tags=frozenset({"solution", "commentary", "footnote", "title"}),
                )
                has_sol = _has_descendant(child, "solution")
                eid = child.attrib.get("id") or f"example-{position}"
                if prompt_text:
                    items.append(
                        ExtractedItem(
                            item_id=eid,
                            kind="example",
                            title=ex_title,
                            position=position,
                            nearest_heading=current_heading,
                            prompt_text=prompt_text,
                            prompt_latex_bits=latex_bits,
                            has_solution=has_sol,
                            source_anchor=child.attrib.get("id"),
                        )
                    )
                continue

            if tag == "note":
                classes = _class_tokens(child)
                if classes & _CHECKPOINT_CLASSES:
                    position += 1
                    cp_title = _extract_title_text(child) or f"Checkpoint@{position}"
                    inner_ex = _first_descendant(child, "exercise")
                    problem_node = (
                        _first_descendant(inner_ex, "problem")
                        if inner_ex is not None
                        else _first_descendant(child, "problem")
                    )
                    target = problem_node if problem_node is not None else (inner_ex if inner_ex is not None else child)
                    prompt_text, latex_bits = _extract_prompt_and_latex(
                        target,
                        drop_tags=frozenset({"solution", "commentary", "footnote", "title"}),
                    )
                    has_sol = _has_descendant(child, "solution")
                    eid = (
                        child.attrib.get("id")
                        or (inner_ex.attrib.get("id") if inner_ex is not None else None)
                        or f"checkpoint-{position}"
                    )
                    if prompt_text:
                        items.append(
                            ExtractedItem(
                                item_id=eid,
                                kind="checkpoint",
                                title=cp_title,
                                position=position,
                                nearest_heading=current_heading,
                                prompt_text=prompt_text,
                                prompt_latex_bits=latex_bits,
                                has_solution=has_sol,
                                source_anchor=child.attrib.get("id") or (inner_ex.attrib.get("id") if inner_ex is not None else None),
                            )
                        )
                    continue
                # Non-checkpoint note (e.g. be-prepared, project): still collect inner exercises.
                walk_content(child, in_note=True)
                continue

            if tag == "exercise":
                problem_node = _direct_child(child, "problem") or _first_descendant(child, "problem") or child
                prompt_text, latex_bits = _extract_prompt_and_latex(
                    problem_node,
                    drop_tags=frozenset({"solution", "commentary", "footnote"}),
                )
                if not prompt_text:
                    continue
                position += 1
                kind = "other_exercise" if in_note else "section_exercise"
                eid = child.attrib.get("id") or f"exercise-{position}"
                items.append(
                    ExtractedItem(
                        item_id=eid,
                        kind=kind,
                        title=_extract_title_text(child),
                        position=position,
                        nearest_heading=current_heading,
                        prompt_text=prompt_text,
                        prompt_latex_bits=latex_bits,
                        has_solution=_has_descendant(child, "solution"),
                        source_anchor=child.attrib.get("id"),
                    )
                )
                continue

            # Recurse into generic wrapper elements if they contain exercises/examples.
            if len(child):
                walk_content(child, in_note=in_note)

    walk_content(content)

    # Renumber positions contiguously in case any empty items were skipped.
    for idx, it in enumerate(items, start=1):
        it.position = idx

    try:
        local_rel = str(cnxml_path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        local_rel = str(cnxml_path).replace("\\", "/")

    return SectionInventory(
        book=book,
        slug=slug,
        title=title,
        source_url=f"https://openstax.org/books/{book}/pages/{slug}",
        local_path=local_rel,
        objectives=objectives,
        headings=headings[:40],
        items=items,
        extracted_at=datetime.now(timezone.utc).isoformat(),
    )
