"""Fixtures compartilhadas: geradores de PDF sintético e cliente fake da API."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import fitz
import pytest

from coeus.schemas import PageExtraction, Premise


def make_text_pdf(path: Path, pages_text: list[str]) -> Path:
    doc = fitz.open()
    for text in pages_text:
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(50, 50, 545, 790), text, fontsize=11)
    doc.save(str(path))
    doc.close()
    return path


def make_image_pdf(path: Path, n_pages: int = 1, width: float = 595, height: float = 842) -> Path:
    doc = fitz.open()
    for _ in range(n_pages):
        page = doc.new_page(width=width, height=height)
        pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 200, 300))
        pix.clear_with(180)
        page.insert_image(fitz.Rect(50, 50, width - 50, height - 50), pixmap=pix)
    doc.save(str(path))
    doc.close()
    return path


class FakeResponse:
    def __init__(self, extraction: PageExtraction):
        self.parsed = extraction
        self.candidates = [SimpleNamespace(finish_reason="STOP")]
        self.usage_metadata = SimpleNamespace(
            prompt_token_count=100,
            candidates_token_count=50,
            cached_content_token_count=0,
            thoughts_token_count=0,
        )


class FakeModels:
    """Simula client.models.generate_content: 1 premissa por página, encadeada com a anterior."""

    def __init__(self, fail_on_call: int | None = None):
        self.calls: list[dict] = []
        self.fail_on_call = fail_on_call

    def generate_content(self, **kwargs) -> FakeResponse:
        self.calls.append(kwargs)
        if self.fail_on_call is not None and len(self.calls) >= self.fail_on_call:
            raise RuntimeError("falha simulada")

        last_user = kwargs["contents"][-1]["parts"]
        header = next(b["text"] for b in last_user if "text" in b)
        match = re.search(r"Documento: (\S+)\nPágina (\d+)", header)
        assert match, f"cabeçalho inesperado: {header!r}"
        slug, number = match.group(1), int(match.group(2))

        related = [f"{slug}-p{number - 1}-1"] if number > 1 else []
        premise = Premise(
            id=f"{slug}-p{number}-1",
            text=f"Premissa sintética da página {number}.",
            kind="claim",
            page=number,
            concepts=["teste"],
            related_to=related,
        )
        return FakeResponse(
            PageExtraction(
                premises=[premise],
                updated_context=f"Contexto acumulado até a página {number}.",
            )
        )


class FakeClient:
    def __init__(self, fail_on_call: int | None = None):
        self.models = FakeModels(fail_on_call)

    @property
    def calls(self) -> list[dict]:
        return self.models.calls


@pytest.fixture
def fake_client() -> FakeClient:
    return FakeClient()
