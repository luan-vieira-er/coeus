"""Inventário da biblioteca: documentos processados, status e PDFs pendentes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import DATA_DIR, PROJECT_ROOT

SAMPLES_DIR = PROJECT_ROOT / "samples"


def scan_library(
    data_dir: Path = DATA_DIR, samples_dir: Path = SAMPLES_DIR
) -> dict[str, Any]:
    """Escaneia data/ e samples/ e devolve o estado atual da biblioteca."""
    docs: list[dict[str, Any]] = []
    if data_dir.exists():
        for root in sorted(p for p in data_dir.iterdir() if p.is_dir()):
            doc = _scan_doc(root)
            if doc:
                docs.append(doc)

    known_sources = {d["source"] for d in docs if d.get("source")}
    known_slugs = {d["doc"] for d in docs}
    unprocessed = []
    if samples_dir.exists():
        from .pipeline import slugify

        for pdf in sorted(samples_dir.glob("*.pdf")):
            if pdf.name not in known_sources and slugify(pdf.stem) not in known_slugs:
                unprocessed.append(pdf.name)

    return {"docs": docs, "unprocessed": unprocessed}


def _scan_doc(root: Path) -> dict[str, Any] | None:
    pages_dir = root / "pages"
    meta_file = root / "meta.json"
    premises_file = root / "premises.json"
    if not pages_dir.exists() and not meta_file.exists() and not premises_file.exists():
        return None

    meta: dict[str, Any] = {}
    if meta_file.exists():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))

    page_files = sorted(pages_dir.glob("p*.json")) if pages_dir.exists() else []
    pages_done = len(page_files)
    total_pages = meta.get("total_pages")

    if premises_file.exists():
        premises = json.loads(premises_file.read_text(encoding="utf-8"))["premises"]
    else:
        premises = []
        for path in page_files:
            premises.extend(json.loads(path.read_text(encoding="utf-8"))["premises"])

    ids = {p["id"] for p in premises}
    links = sum(
        1
        for p in premises
        for target in p.get("related_to", [])
        if target in ids and target != p["id"]
    )

    if premises_file.exists() and (not total_pages or pages_done >= total_pages):
        status = "done"
    elif pages_done > 0:
        status = "partial"
    else:
        status = "empty"

    return {
        "doc": root.name,
        "source": meta.get("source"),
        "total_pages": total_pages,
        "pages_done": pages_done,
        "text_pages": meta.get("text_pages"),
        "image_pages": meta.get("image_pages"),
        "premises": len(premises),
        "links": links,
        "status": status,
    }
