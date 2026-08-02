"""Leitura de PDFs: classifica cada página como texto nativo ou escaneada.

Páginas sem texto legível — escassas em caracteres úteis OU com camada de texto
corrompida (fontes sem mapeamento Unicode viram caracteres de controle) — são
tratadas como escaneadas e renderizadas em PNG para a visão do modelo.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF

MIN_TEXT_CHARS = 50  # mínimo de caracteres alfanuméricos para valer como texto
MAX_JUNK_RATIO = 0.05  # acima disso de caracteres de controle, a camada está corrompida
MAX_IMAGE_EDGE = 2576  # máximo que a visão dos modelos atuais aproveita
RENDER_DPI = 150


@dataclass
class Page:
    number: int  # 1-indexado
    kind: str  # "text" | "image"
    text: str | None = None  # presente quando kind == "text"
    png: bytes | None = None  # presente quando kind == "image"


def read_pdf(path: str | Path) -> list[Page]:
    """Lê o PDF e devolve as páginas classificadas, na ordem do documento."""
    doc = fitz.open(path)
    try:
        pages: list[Page] = []
        for i, page in enumerate(doc, start=1):
            text = _useful_text(page.get_text("text"))
            if text is not None:
                pages.append(Page(number=i, kind="text", text=text))
            else:
                pages.append(Page(number=i, kind="image", png=_render_png(page)))
        return pages
    finally:
        doc.close()


def _useful_text(raw: str) -> str | None:
    """Devolve o texto da página se for legível; None se escasso ou corrompido."""
    text = raw.strip()
    if sum(ch.isalnum() for ch in text) < MIN_TEXT_CHARS:
        return None
    junk = sum(1 for ch in text if not ch.isprintable() and ch not in "\n\r\t")
    if junk > len(text) * MAX_JUNK_RATIO:
        return None
    return text


def page_count(path: str | Path) -> int:
    doc = fitz.open(path)
    try:
        return doc.page_count
    finally:
        doc.close()


def _render_png(page: fitz.Page) -> bytes:
    zoom = RENDER_DPI / 72
    long_edge = max(page.rect.width, page.rect.height) * zoom
    if long_edge > MAX_IMAGE_EDGE:
        zoom *= MAX_IMAGE_EDGE / long_edge
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    return pix.tobytes("png")
