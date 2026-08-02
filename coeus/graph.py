"""Consolida as premissas de todos os documentos em data/graph.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import DATA_DIR


def build_graph(data_dir: Path = DATA_DIR) -> dict[str, Any]:
    """Varre data/*/premises.json e devolve {nodes, links, dropped_links}."""
    nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    raw_links: list[tuple[str, str]] = []

    for premises_file in sorted(data_dir.glob("*/premises.json")):
        data = json.loads(premises_file.read_text(encoding="utf-8"))
        doc = data["doc"]
        for premise in data["premises"]:
            pid = premise["id"]
            if pid in seen:
                continue  # idempotência: reprocessar não duplica
            seen.add(pid)
            nodes.append(
                {
                    "id": pid,
                    "doc": doc,
                    "page": premise["page"],
                    "kind": premise["kind"],
                    "text": premise["text"],
                    "concepts": premise.get("concepts", []),
                }
            )
            for target in premise.get("related_to", []):
                raw_links.append((pid, target))

    links = [
        {"source": source, "target": target}
        for source, target in raw_links
        if target in seen and source != target
    ]
    dropped = len(raw_links) - len(links)
    links += _semantic_links(data_dir, seen)
    return {"nodes": nodes, "links": links, "dropped_links": dropped}


def _semantic_links(data_dir: Path, seen: set[str]) -> list[dict[str, Any]]:
    """Pontes entre documentos geradas pelo linker (data/links.json), se existirem."""
    links_file = data_dir / "links.json"
    if not links_file.exists():
        return []
    stored = json.loads(links_file.read_text(encoding="utf-8"))["links"]
    return [
        link
        for link in stored
        if link["source"] in seen and link["target"] in seen
    ]


def write_graph(data_dir: Path = DATA_DIR) -> dict[str, Any]:
    graph = build_graph(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    out = data_dir / "graph.json"
    out.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    return graph
