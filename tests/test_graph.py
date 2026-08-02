"""Fase 4 — consolidação do grafo a partir dos premises.json."""

from __future__ import annotations

import json

from coeus.graph import build_graph, write_graph


def _write_doc(data_dir, doc, premises):
    root = data_dir / doc
    root.mkdir(parents=True, exist_ok=True)
    (root / "premises.json").write_text(
        json.dumps({"doc": doc, "premises": premises}, ensure_ascii=False), encoding="utf-8"
    )


def _premise(pid, page=1, related=None):
    return {
        "id": pid,
        "text": f"Premissa {pid}.",
        "kind": "claim",
        "page": page,
        "concepts": ["c"],
        "related_to": related or [],
    }


def test_graph_merges_docs_and_drops_orphans(tmp_path):
    _write_doc(
        tmp_path,
        "doc-a",
        [
            _premise("doc-a-p1-1"),
            _premise("doc-a-p2-1", page=2, related=["doc-a-p1-1", "fantasma-p9-9"]),
        ],
    )
    _write_doc(tmp_path, "doc-b", [_premise("doc-b-p1-1", related=["doc-b-p1-1"])])  # auto-loop

    graph = build_graph(tmp_path)
    assert {n["id"] for n in graph["nodes"]} == {"doc-a-p1-1", "doc-a-p2-1", "doc-b-p1-1"}
    assert graph["links"] == [{"source": "doc-a-p2-1", "target": "doc-a-p1-1"}]
    assert graph["dropped_links"] == 2  # órfã + auto-loop
    # nenhuma aresta aponta para nó inexistente
    ids = {n["id"] for n in graph["nodes"]}
    assert all(l["source"] in ids and l["target"] in ids for l in graph["links"])


def test_duplicate_ids_are_not_duplicated(tmp_path):
    _write_doc(tmp_path, "doc-a", [_premise("doc-a-p1-1"), _premise("doc-a-p1-1")])
    graph = build_graph(tmp_path)
    assert len(graph["nodes"]) == 1


def test_write_graph_is_idempotent(tmp_path):
    _write_doc(tmp_path, "doc-a", [_premise("doc-a-p1-1")])
    first = write_graph(tmp_path)
    second = write_graph(tmp_path)
    assert first == second
    saved = json.loads((tmp_path / "graph.json").read_text(encoding="utf-8"))
    assert saved == second
