"""Fase 6 — pontes semânticas entre documentos (embeddings mockados)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from coeus.graph import build_graph
from coeus.linker import build_cross_links, embed_document

# Vetores controlados: liberdade-A e liberdade-B são quase idênticos; o resto, ortogonal.
TEXTS = {
    "a1": ("A liberdade individual funda a ordem política legítima.", [1.0, 0.0, 0.0]),
    "a2": ("Sem consentimento dos governados não há legitimidade.", [0.0, 1.0, 0.0]),
    "b1": ("A liberdade é o fundamento de toda política legítima.", [0.999, 0.04, 0.0]),
    "b2": ("O prazer é o começo e o fim de uma vida feliz.", [0.0, 0.0, 1.0]),
}


class FakeEmbedClient:
    def __init__(self):
        self.calls = 0
        self.models = SimpleNamespace(embed_content=self._embed)
        self._by_text = {text: vec for text, vec in TEXTS.values()}

    def _embed(self, *, model, contents, config):
        self.calls += 1
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=self._by_text[t]) for t in contents]
        )


def make_doc(data_dir: Path, slug: str, keys: list[str]) -> None:
    premises = [
        {
            "id": f"{slug}-p1-{i}",
            "text": TEXTS[key][0],
            "kind": "claim",
            "page": 1,
            "concepts": [],
            "related_to": [],
        }
        for i, key in enumerate(keys, start=1)
    ]
    root = data_dir / slug
    root.mkdir(parents=True)
    (root / "premises.json").write_text(
        json.dumps({"doc": slug, "premises": premises}, ensure_ascii=False),
        encoding="utf-8",
    )


def test_links_only_across_documents_above_threshold(tmp_path):
    make_doc(tmp_path, "doc-a", ["a1", "a2"])
    make_doc(tmp_path, "doc-b", ["b1", "b2"])
    links = build_cross_links(FakeEmbedClient(), data_dir=tmp_path)

    assert len(links) == 1
    (link,) = links
    assert {link["source"], link["target"]} == {"doc-a-p1-1", "doc-b-p1-1"}
    assert link["kind"] == "semantic"
    assert link["weight"] > 0.95

    stored = json.loads((tmp_path / "links.json").read_text(encoding="utf-8"))
    assert stored["links"] == links


def test_embeddings_are_cached_on_disk(tmp_path):
    make_doc(tmp_path, "doc-a", ["a1", "a2"])
    make_doc(tmp_path, "doc-b", ["b1", "b2"])
    first = FakeEmbedClient()
    build_cross_links(first, data_dir=tmp_path)
    assert first.calls > 0
    assert (tmp_path / "doc-a" / "embeddings.json").exists()

    second = FakeEmbedClient()
    build_cross_links(second, data_dir=tmp_path)
    assert second.calls == 0  # tudo veio do cache


def test_cache_reembeds_only_new_premises(tmp_path):
    make_doc(tmp_path, "doc-a", ["a1"])
    client = FakeEmbedClient()
    vectors = embed_document(client, tmp_path / "doc-a")
    assert set(vectors) == {"doc-a-p1-1"}

    # documento cresceu: só a premissa nova é embedada
    (tmp_path / "doc-a" / "premises.json").write_text(
        json.dumps(
            {
                "doc": "doc-a",
                "premises": [
                    {"id": "doc-a-p1-1", "text": TEXTS["a1"][0], "kind": "claim",
                     "page": 1, "concepts": [], "related_to": []},
                    {"id": "doc-a-p2-1", "text": TEXTS["a2"][0], "kind": "claim",
                     "page": 2, "concepts": [], "related_to": []},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    calls_before = client.calls
    vectors = embed_document(client, tmp_path / "doc-a")
    assert set(vectors) == {"doc-a-p1-1", "doc-a-p2-1"}
    assert client.calls == calls_before + 1


def test_top_k_caps_bridges_per_premise(tmp_path):
    make_doc(tmp_path, "doc-a", ["a1", "a2"])
    make_doc(tmp_path, "doc-b", ["b1", "b2"])
    links = build_cross_links(FakeEmbedClient(), data_dir=tmp_path, threshold=0.0, top_k=1)
    assert len(links) <= 4  # cada premissa contribui com no máximo 1 ponte


def test_graph_merges_semantic_links_and_drops_orphans(tmp_path):
    make_doc(tmp_path, "doc-a", ["a1", "a2"])
    make_doc(tmp_path, "doc-b", ["b1", "b2"])
    build_cross_links(FakeEmbedClient(), data_dir=tmp_path)

    # injeta uma ponte órfã (premissa que não existe mais)
    stored = json.loads((tmp_path / "links.json").read_text(encoding="utf-8"))
    stored["links"].append(
        {"source": "doc-a-p1-1", "target": "fantasma-p9-9", "kind": "semantic", "weight": 0.9}
    )
    (tmp_path / "links.json").write_text(json.dumps(stored), encoding="utf-8")

    graph = build_graph(tmp_path)
    semantic = [l for l in graph["links"] if l.get("kind") == "semantic"]
    assert len(semantic) == 1
    assert semantic[0]["target"] != "fantasma-p9-9"