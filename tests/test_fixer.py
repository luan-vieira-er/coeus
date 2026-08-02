"""Fase 8 — reescrita do artigo a partir do parecer (API mockada)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from coeus.fixer import fix_article


class FakeFixerClient:
    def __init__(self, text: str = "# Liberdade e contrato (revisado)\n\nCorpo corrigido."):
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


def make_inputs(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "article.md").write_text(
        "# Liberdade e contrato\n\nO consentimento funda a autoridade.\n",
        encoding="utf-8",
    )
    (data_dir / "review.md").write_text(
        "# 📝 Parecer Crítico do Professor\n\nMatize a aproximação entre os autores.\n",
        encoding="utf-8",
    )


def test_prompt_contains_article_and_review(tmp_path):
    make_inputs(tmp_path)
    client = FakeFixerClient()
    fix_article(client, data_dir=tmp_path)

    (call,) = client.calls
    assert "O consentimento funda a autoridade." in call["contents"]
    assert "Matize a aproximação entre os autores." in call["contents"]
    assert "reescrever e aprimorar" in call["config"].system_instruction


def test_fixed_article_overwrites_original(tmp_path):
    make_inputs(tmp_path)
    result = fix_article(FakeFixerClient(), data_dir=tmp_path)
    assert result["path"] == tmp_path / "article.md"
    content = (tmp_path / "article.md").read_text(encoding="utf-8")
    assert content.startswith("# Liberdade e contrato (revisado)")


def test_missing_article_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="coeus article"):
        fix_article(FakeFixerClient(), data_dir=tmp_path)


def test_missing_review_raises(tmp_path):
    tmp_path.joinpath("article.md").write_text("# Artigo\n", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="coeus review"):
        fix_article(FakeFixerClient(), data_dir=tmp_path)


def test_empty_fix_keeps_original(tmp_path):
    make_inputs(tmp_path)
    with pytest.raises(RuntimeError, match="vazio"):
        fix_article(FakeFixerClient(text=""), data_dir=tmp_path)
    content = (tmp_path / "article.md").read_text(encoding="utf-8")
    assert content.startswith("# Liberdade e contrato")  # original intacto
