"""Fase 8 — parecer crítico do artigo (API mockada)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from coeus.reviewer import review_article


class FakeReviewerClient:
    def __init__(self, text: str = "# 📝 Parecer Crítico do Professor\n\nNota: 8/10."):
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


def make_article(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "article.md").write_text(
        "# Liberdade e contrato\n\nO consentimento funda a autoridade [doc-a-p1-1].\n",
        encoding="utf-8",
    )


def test_prompt_contains_article(tmp_path):
    make_article(tmp_path)
    client = FakeReviewerClient()
    review_article(client, data_dir=tmp_path)

    (call,) = client.calls
    assert "O consentimento funda a autoridade" in call["contents"]
    assert "Parecer Crítico" in call["config"].system_instruction


def test_review_is_written_to_disk(tmp_path):
    make_article(tmp_path)
    result = review_article(FakeReviewerClient(), data_dir=tmp_path)
    assert result["path"] == tmp_path / "review.md"
    content = (tmp_path / "review.md").read_text(encoding="utf-8")
    assert content.startswith("# 📝 Parecer Crítico do Professor")


def test_missing_article_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="coeus article"):
        review_article(FakeReviewerClient(), data_dir=tmp_path)


def test_empty_review_raises(tmp_path):
    make_article(tmp_path)
    with pytest.raises(RuntimeError, match="vazio"):
        review_article(FakeReviewerClient(text=""), data_dir=tmp_path)
