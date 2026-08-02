"""Fase 7 — artigo de síntese (API mockada)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from coeus.writer import build_prompt, write_article


class FakeWriterClient:
    def __init__(self, text: str = "# Título de teste\n\nCorpo do artigo."):
        self.calls: list[dict] = []
        self._text = text
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            text=self._text,
            usage_metadata=SimpleNamespace(
                prompt_token_count=100, candidates_token_count=50
            ),
        )


def make_corpus(data_dir: Path) -> None:
    docs = {
        "doc-a": [("doc-a-p1-1", "A liberdade funda a ordem política legítima.")],
        "doc-b": [("doc-b-p1-1", "A liberdade é o fundamento de toda política.")],
    }
    for slug, items in docs.items():
        root = data_dir / slug
        root.mkdir(parents=True)
        premises = [
            {"id": pid, "text": text, "kind": "claim", "page": 1,
             "concepts": [], "related_to": []}
            for pid, text in items
        ]
        (root / "premises.json").write_text(
            json.dumps({"doc": slug, "premises": premises}, ensure_ascii=False),
            encoding="utf-8",
        )
        (root / "context.txt").write_text(f"Resumo da obra {slug}.", encoding="utf-8")
    (data_dir / "links.json").write_text(
        json.dumps({"links": [
            {"source": "doc-a-p1-1", "target": "doc-b-p1-1",
             "kind": "semantic", "weight": 0.91},
        ]}),
        encoding="utf-8",
    )


def test_prompt_contains_contexts_and_bridge_premises(tmp_path):
    make_corpus(tmp_path)
    client = FakeWriterClient()
    write_article(client, data_dir=tmp_path)

    (call,) = client.calls
    prompt = call["contents"]
    assert "Resumo da obra doc-a." in prompt
    assert "A liberdade funda a ordem política legítima." in prompt
    assert "[doc-a-p1-1]" in prompt and "(similaridade 0.91)" in prompt
    assert call["config"].system_instruction  # prompt de sistema presente


def test_article_is_written_to_disk(tmp_path):
    make_corpus(tmp_path)
    result = write_article(FakeWriterClient(), data_dir=tmp_path)
    assert result["path"] == tmp_path / "article.md"
    assert result["bridges_used"] == 1
    content = (tmp_path / "article.md").read_text(encoding="utf-8")
    assert content.startswith("# Título de teste")


def test_max_bridges_caps_prompt(tmp_path):
    make_corpus(tmp_path)
    links = [
        {"source": "doc-a-p1-1", "target": "doc-b-p1-1", "kind": "semantic",
         "weight": round(0.83 + i / 1000, 4)}
        for i in range(10)
    ]
    (tmp_path / "links.json").write_text(json.dumps({"links": links}), encoding="utf-8")
    result = write_article(FakeWriterClient(), data_dir=tmp_path, max_bridges=3)
    assert result["bridges_used"] == 3


def test_missing_links_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="coeus link"):
        write_article(FakeWriterClient(), data_dir=tmp_path)


def test_empty_article_raises(tmp_path):
    make_corpus(tmp_path)
    with pytest.raises(RuntimeError, match="vazio"):
        write_article(FakeWriterClient(text=""), data_dir=tmp_path)
